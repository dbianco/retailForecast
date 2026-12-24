"""Incremental extract of Odoo CRM data to JSON Lines files, optionally uploaded to a
Unity Catalog volume for the Lakeflow pipeline.

Each run asks Odoo (JSON-2 API) only for records changed since the last run (write_date
watermark kept in extract_state.json), including archived ones (lost opportunities are archived).
Records are flattened for the lakehouse:
  - many2one  [id, "name"]  ->  <field> = id  and  <field>_name = "name"
  - many2many / one2many    ->  list of ids
  - Odoo's false for an empty non-boolean field -> null

Output: <out>/odoo/<model_with_underscores>/<model>_<UTC timestamp>.jsonl

Watermarks (no CRM change is lost):
  - a model's watermark moves only after that model's file has been uploaded to --volume, and is
    saved before the next model is processed;
  - without --volume the state file is never written (nor created): local runs do not move watermarks;
  - the state file is written atomically (temporary file, fsync, rename), so a crash cannot corrupt it;
  - the run stops at the first failing model and exits with status 1.

Progress is written as JSON lines to standard error (one object per line: run_start, model_result,
odoo_retry, state_unreadable, run_summary); nothing is written to standard output.

Temporary Odoo errors (timeouts, connection errors, 429, 5xx) on reads are retried with exponential
backoff; a rejected API key (401/403) fails at once. Tune with environment variables (or odoo/.env):
    ODOO_RETRY_ATTEMPTS=5  ODOO_RETRY_BASE_SECONDS=1  ODOO_RETRY_MAX_SECONDS=30  ODOO_TIMEOUT_SECONDS=120

Usage:
    python odoo_extract.py --out ./extract                       # local files only, watermarks untouched
    python odoo_extract.py --out ./extract \
        --volume /Volumes/workspace/retail_demo/raw              # also upload (needs databricks-sdk + auth)
    python odoo_extract.py --full                                 # ignore the watermark, re-extract everything

Hard deletes in Odoo are not captured (only archived records are); see the design doc.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from odoo_client import OdooClient, redact

log = logging.getLogger("odoo.extract")


def _mask_fields(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: _mask_fields(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_mask_fields(item) for item in value]
    return value


class JsonLinesFormatter(logging.Formatter):
    """One JSON object per line: ts, level, logger, event, then the event's fields (contracts/log-events.md).

    String values pass through odoo_client.redact before JSON encoding as a second masking layer (research R7).
    """

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, timezone.utc)
        payload = {
            "ts": ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        safe = _mask_fields(payload)
        return json.dumps(safe, ensure_ascii=False, default=redact)


class _StderrHandler(logging.StreamHandler):
    """Writes to whatever sys.stderr is at emit time."""

    def __init__(self):
        super().__init__(sys.stderr)

    @property
    def stream(self):
        return sys.stderr

    @stream.setter
    def stream(self, _value):
        pass


def configure_logging() -> None:
    """Attach one JSON-lines stderr handler to the "odoo" logger (idempotent; propagate off)."""
    logger = logging.getLogger("odoo")
    if not any(isinstance(h, _StderrHandler) for h in logger.handlers):
        handler = _StderrHandler()
        handler.setFormatter(JsonLinesFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

# model -> (domain, fields). Only the columns the lakehouse needs; no HTML, images or attachments.
MODELS = {
    "crm.lead": ([["active", "in", [True, False]]], [
        "name", "type", "partner_id", "team_id", "user_id", "stage_id", "tag_ids", "expected_revenue",
        "probability", "won_status", "active", "lost_reason_id", "date_open", "date_deadline", "date_closed",
        "city", "create_date", "write_date",
    ]),
    "res.partner": ([["is_company", "=", True], ["active", "in", [True, False]]], [
        "name", "city", "country_id", "category_id", "email", "active", "create_date", "write_date",
    ]),
    "crm.stage": ([], ["name", "sequence", "is_won", "write_date"]),
    "crm.team": ([["active", "in", [True, False]]], ["name", "user_id", "active", "write_date"]),
    "crm.tag": ([], ["name", "write_date"]),
    "crm.lost.reason": ([["active", "in", [True, False]]], ["name", "active", "write_date"]),
    "res.partner.category": ([], ["name", "write_date"]),
    "res.users": ([["share", "=", False]], ["name", "login", "write_date"]),
}
PAGE = 500


class StateError(Exception):
    """The watermark state file cannot be read or saved."""


def make_uploader(volume: str) -> Callable[[Path, str], None]:
    """Return upload(local_path, relative_path), which copies a file into the Unity Catalog volume."""
    from databricks.sdk import WorkspaceClient  # pip install databricks-sdk; auth via `databricks auth login`

    w = WorkspaceClient()
    base = volume.rstrip("/")

    def upload(local: Path, rel: str) -> None:
        with Path(local).open("rb") as fh:
            w.files.upload(f"{base}/{rel}", fh, overwrite=True)

    return upload


def normalize(record: dict, types: dict[str, str]) -> dict:
    out = {}
    for field, value in record.items():
        ftype = types.get(field)
        if ftype == "many2one":
            out[field] = value[0] if value else None
            out[f"{field}_name"] = value[1] if value else None
        elif ftype in ("many2many", "one2many"):
            out[field] = value or []
        elif value is False and ftype != "boolean":
            out[field] = None
        else:
            out[field] = value
    return out


def extract_model(odoo: OdooClient, model: str, since: str | None):
    domain, fields = MODELS[model]
    types = {f: meta["type"] for f, meta in odoo.fields_get(model).items()}
    if since:
        # >= so records written in the same second as the last run are not missed; the pipeline dedupes
        domain = domain + [["write_date", ">=", since]]
    offset = 0
    while True:
        batch = odoo.search_read(model, domain, fields, order="write_date asc, id asc", limit=PAGE, offset=offset)
        for r in batch:
            yield normalize(r, types)
        if len(batch) < PAGE:
            break
        offset += PAGE


def load_state(path: Path, full: bool) -> dict:
    """Read the watermark state (data-model.md §1). Missing file -> {}.

    An unreadable file, invalid JSON or anything but an object of strings raises StateError,
    unless full=True, in which case a state_unreadable warning is logged and {} is returned.
    """
    path = Path(path)
    if not path.exists():
        return {}
    try:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise StateError(f"cannot read state file {path}: {exc}") from None
        if not isinstance(data, dict):
            raise StateError(f"cannot read state file {path}: expected a JSON object, got {type(data).__name__}")
        bad = [k for k, v in data.items() if not isinstance(v, str)]
        if bad:
            raise StateError(f"cannot read state file {path}: watermark values must be strings (bad keys: {bad})")
        return data
    except StateError as exc:
        if not full:
            raise
        log.warning("state_unreadable", extra={"fields": {"state_path": str(path), "error": str(exc)}})
        return {}


def save_state(path: Path, state: dict) -> None:
    """Write the whole state atomically: temp file in the same folder, fsync, os.replace (FR-004)."""
    path = Path(path)
    tmp_name = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.",
                                         suffix=".tmp", delete=False) as fh:
            tmp_name = fh.name
            fh.write(json.dumps(state, indent=2))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except OSError as exc:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise StateError(f"cannot save state file {path}: {exc}") from None


def write_extract(rows: list[dict], out: Path, model: str, stamp: str, extracted_at: str) -> tuple[Path, str]:
    """Write one model's rows as JSON Lines; return (local path, relative upload path)."""
    folder = model.replace(".", "_")
    path = Path(out) / "odoo" / folder / f"{folder}_{stamp}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            r["_extracted_at"] = extracted_at
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path, f"odoo/{folder}/{path.name}"


def new_watermark(rows: list[dict], previous: str | None) -> str | None:
    """Largest write_date (compared as a string) over rows that have one; otherwise the previous value."""
    dates = [r["write_date"] for r in rows if isinstance(r.get("write_date"), str) and r["write_date"]]
    return max(dates) if dates else previous


def run(args, odoo: OdooClient, results: list[dict]) -> None:
    """The per-model loop (data-model.md §1 "State transitions"; research R8). Raises on the first failure."""
    state_path = Path(args.state)
    state = load_state(state_path, args.full)
    upload = make_uploader(args.volume) if args.volume else None
    run_ts = datetime.now(timezone.utc)
    stamp = run_ts.strftime("%Y%m%dT%H%M%SZ")

    for model in MODELS:
        started = time.monotonic()
        result = {"model": model, "records": 0, "file": None, "upload": "not_attempted",
                  "watermark_saved": False, "watermark": state.get(model), "duration_s": 0.0, "status": "ok"}
        results.append(result)
        try:
            since = None if args.full else state.get(model)
            rows = []
            for row in extract_model(odoo, model, since):
                rows.append(row)
                result["records"] += 1
            if not rows:
                result["upload"] = "not_needed"
                continue
            path, rel = write_extract(rows, args.out, model, stamp, run_ts.isoformat())
            result["file"] = str(path)
            if upload is None:
                result["upload"] = "skipped_no_volume"
                continue
            result["upload"] = "failed"
            upload(path, rel)
            result["upload"] = "uploaded"
            watermark = new_watermark(rows, state.get(model))
            if watermark is not None and watermark != state.get(model):
                save_state(state_path, {**state, model: watermark})
                state[model] = watermark
                result["watermark_saved"] = True
            result["watermark"] = state.get(model)
        except BaseException as exc:
            result["status"] = "failed"
            result["error"] = redact(f"{type(exc).__name__}: {exc}")
            raise
        finally:
            result["duration_s"] = round(time.monotonic() - started, 3)
            level = logging.INFO if result["status"] == "ok" else logging.ERROR
            log.log(level, "model_result", extra={"fields": dict(result)})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Incremental extract of Odoo CRM data to JSON Lines files, optionally uploaded to a "
                    "Unity Catalog volume. Progress is written as JSON lines to standard error.",
        epilog="Retries of temporary Odoo errors are tuned with ODOO_RETRY_ATTEMPTS (5), ODOO_RETRY_BASE_SECONDS (1), "
               "ODOO_RETRY_MAX_SECONDS (30) and ODOO_TIMEOUT_SECONDS (120). Exit status: 0 success, 1 failure, "
               "2 invalid arguments.")
    ap.add_argument("--out", default="./extract", help="local output folder")
    ap.add_argument("--volume", help="Unity Catalog volume path to upload to, e.g. /Volumes/workspace/retail_demo/raw. "
                                     "Watermarks move only after a model's file has been uploaded here; without "
                                     "--volume the state file is never written")
    ap.add_argument("--state", default=str(Path(__file__).with_name("extract_state.json")),
                    help="watermark state file (default: %(default)s); written atomically, one model at a time "
                         "after its upload, and only with --volume")
    ap.add_argument("--full", action="store_true",
                    help="ignore watermarks in requests and extract everything; models with no rows keep their "
                         "previous watermark, and an unreadable state file is tolerated")
    args = ap.parse_args(argv)

    configure_logging()
    started = time.monotonic()
    results: list[dict] = []
    outcome, error = "failed", None
    try:
        odoo = OdooClient()
        log.info("run_start", extra={"fields": {
            "mode": "full" if args.full else "incremental", "volume": args.volume, "state_path": str(args.state),
            "models": len(MODELS), "retry": odoo.retry_policy,
        }})
        run(args, odoo, results)
        outcome = "succeeded"
    except KeyboardInterrupt as exc:
        outcome, error = "interrupted", exc
        raise
    except SystemExit as exc:  # the client's "Set ODOO_API_KEY" exit
        error = exc
    except Exception as exc:  # OdooError, StateError, upload errors
        error = exc
    finally:
        summary = {
            "result": outcome,
            "models_processed": len(results),
            "models_total": len(MODELS),
            "records_total": sum(r["records"] for r in results),
            "files_uploaded": sum(r["upload"] == "uploaded" for r in results),
            "duration_s": round(time.monotonic() - started, 3),
        }
        if outcome != "succeeded":
            summary["error"] = redact(f"{type(error).__name__}: {error}")
        log.log(logging.INFO if outcome == "succeeded" else logging.ERROR, "run_summary", extra={"fields": summary})
    return 0 if outcome == "succeeded" else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
