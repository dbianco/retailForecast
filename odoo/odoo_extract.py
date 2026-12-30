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
odoo_retry, state_unreadable, run_summary; reconcile and approve runs write snapshot_result and
approval_result instead of model_result); nothing is written to standard output.

Temporary Odoo errors (timeouts, connection errors, 429, 5xx) on reads are retried with exponential
backoff; a rejected API key (401/403) fails at once. Tune with environment variables (or odoo/.env):
    ODOO_RETRY_ATTEMPTS=5  ODOO_RETRY_BASE_SECONDS=1  ODOO_RETRY_MAX_SECONDS=30  ODOO_TIMEOUT_SECONDS=120

Usage:
    python odoo_extract.py --out ./extract                       # local files only, watermarks untouched
    python odoo_extract.py --out ./extract \
        --volume /Volumes/workspace/retail_demo/raw              # also upload (needs databricks-sdk + auth)
    python odoo_extract.py --full                                 # ignore the watermark, re-extract everything
    python odoo_extract.py --reconcile --volume /Volumes/workspace/retail_demo/raw    # weekly id snapshots
    python odoo_extract.py --approve-snapshot crm_lead_ids_20261224T060000Z \
        --volume /Volumes/workspace/retail_demo/raw --reason "deleted on purpose"     # release a held-back snapshot

Records deleted in Odoo are detected by --reconcile: it reads only the ids of crm.lead and of the companies in
res.partner (archived included) and writes one id snapshot per model to
<out>/odoo_reconcile/snapshots/<model>/<model>_ids_<UTC stamp>.jsonl, published only when every id was read
and the count equals Odoo's. The pipeline removes the records the deciding snapshot no longer lists (see the
README, "Records deleted in Odoo"). Reconcile and approve runs never read or write the watermark state file.
"""
from __future__ import annotations

import argparse
import errno
import getpass
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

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

# F3 reconciliation (specs/003-detect-odoo-deletes/contracts/cli.md "Module constants").
RECONCILE_MODELS = ("crm.lead", "res.partner")  # domains come from MODELS (FR-003)
ID_PAGE = 5000  # page size of `search`
SNAPSHOT_ID_RE = re.compile(r"^(crm_lead|res_partner)_ids_\d{8}T\d{6}Z$")


class StateError(Exception):
    """The watermark state file cannot be read or saved."""


class SnapshotIncomplete(Exception):
    """The ids read for a model do not match Odoo's count, or repeat; the snapshot is not published."""


def make_uploader(volume: str, overwrite: bool = True) -> Callable[[Path, str], None]:
    """Return upload(local_path, relative_path), which copies a file into the Unity Catalog volume.

    overwrite=False (id snapshots) makes the upload fail instead of replacing a file already in the volume.
    """
    from databricks.sdk import WorkspaceClient  # pip install databricks-sdk; auth via `databricks auth login`

    w = WorkspaceClient()
    base = volume.rstrip("/")

    def upload(local: Path, rel: str) -> None:
        with Path(local).open("rb") as fh:
            w.files.upload(f"{base}/{rel}", fh, overwrite=overwrite)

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


# ---------------------------------------------------------------------------------------------------
# F3: --reconcile (id snapshots) and --approve-snapshot
# ---------------------------------------------------------------------------------------------------


def _utc_seconds(ts: datetime) -> str:
    """Odoo's own UTC format, YYYY-MM-DD HH:MM:SS (research R4)."""
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def read_ids(odoo: OdooClient, model: str, progress: dict | None = None) -> tuple[str, int, list[int]]:
    """Read every id of `model` in the extract's scope, archived included (research R1, R2).

    started_at is taken just before one search_count call; then `search` is paged by id. Raises
    SnapshotIncomplete when the ids read differ from the count or repeat. `progress` (optional) is updated
    with started_at, expected_count and ids as they become known, for the run log.
    """
    progress = progress if progress is not None else {}
    domain = MODELS[model][0]
    context = {"active_test": False}
    started_at = _utc_seconds(datetime.now(timezone.utc))
    progress["started_at"] = started_at
    expected = odoo.call(model, "search_count", domain=domain, context=context)
    if not isinstance(expected, int) or isinstance(expected, bool) or expected < 0:
        raise SnapshotIncomplete(f"{model} search_count returned {expected!r}")
    progress["expected_count"] = expected
    ids: list[int] = []
    offset = 0
    while True:
        page = odoo.call(model, "search", domain=domain, context=context, order="id asc", limit=ID_PAGE,
                         offset=offset)
        if not isinstance(page, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in page):
            raise SnapshotIncomplete(f"{model} search returned something other than a list of ids")
        ids.extend(page)
        progress["ids"] = len(ids)
        if len(page) < ID_PAGE or len(ids) > expected:
            break
        offset += ID_PAGE
    duplicates = len(ids) - len(set(ids))
    if len(ids) != expected or duplicates:
        detail = f", {duplicates} duplicate" if duplicates else ""
        raise SnapshotIncomplete(f"{model} read {len(ids)} of {expected} ids{detail}")
    return started_at, expected, ids


def snapshot_name(model: str, stamp: str) -> str:
    return f"{model.replace('.', '_')}_ids_{stamp}"


def snapshot_rel_path(model: str, stamp: str) -> str:
    """Relative path, the same under --out and --volume (contracts/snapshot-files.md "Locations")."""
    return f"odoo_reconcile/snapshots/{model.replace('.', '_')}/{snapshot_name(model, stamp)}.jsonl"


# os.link errors meaning "this file system has no hard links" (POSIX errno; Windows ERROR_INVALID_FUNCTION and
# ERROR_NOT_SUPPORTED, as on FAT/exFAT volumes and some SMB shares). Any other error is a real failure.
_NO_HARD_LINK_ERRNOS = frozenset({errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS})
_NO_HARD_LINK_WINERRORS = frozenset({1, 50})


def _no_hard_links(exc: OSError) -> bool:
    return exc.errno in _NO_HARD_LINK_ERRNOS or getattr(exc, "winerror", None) in _NO_HARD_LINK_WINERRORS


def publish_new(path: Path, lines: Iterable[str], exists_error: str) -> None:
    """Write `lines` to `path` only if no file of that name exists; never replaces a published file.

    The lines go to a temporary file unique to this writer (fsynced), which is then hard-linked to the final name:
    the link is atomic and fails if the name exists, so a concurrent writer's file is never replaced and no other
    writer can truncate or remove this one's temporary file. The temporary name is always removed.

    Where the file system has no hard links (FAT/exFAT, many SMB and FUSE mounts such as /dbfs or /Volumes on a
    Databricks driver: `os.link` fails with one of the errors _no_hard_links recognises), the final name is created with
    exclusive create (O_CREAT|O_EXCL, which also fails if the name exists) and the temporary file is copied into it
    and fsynced. The final name is then visible while it is written; if the copy fails, this writer's own partial
    file is removed (contracts/snapshot-files.md "Guarantees from the extractor"). Raises FileExistsError(exists_error)
    whenever the name already exists.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(exists_error)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with open(fd, "w", encoding="utf-8", newline="\n") as fh:
            for line in lines:
                fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.link(tmp, path)
            return
        except FileExistsError:
            raise FileExistsError(exists_error) from None
        except OSError as exc:
            if not _no_hard_links(exc):  # e.g. disk full: fail, never fall back
                raise
        try:
            dst = open(path, "xb")
        except FileExistsError:
            raise FileExistsError(exists_error) from None
        try:
            with dst, open(tmp, "rb") as src:
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())
        except BaseException:
            path.unlink(missing_ok=True)  # created by this writer (exclusive create), so never another's file
            raise
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def write_snapshot(ids: list[int], out: Path, model: str, stamp: str, started_at: str, expected_count: int,
                   extracted_at: str) -> Path:
    """Publish one id snapshot (data-model.md §1) with publish_new. Never overwrites a published file."""
    path = Path(out) / snapshot_rel_path(model, stamp)
    meta = {"snapshot_id": path.stem, "model": model, "started_at": started_at, "expected_count": expected_count,
            "actual_count": len(ids)}

    def lines():
        for i in sorted(ids):
            yield json.dumps({"row_type": "id", **meta, "id": i, "_extracted_at": extracted_at}) + "\n"
        yield json.dumps({"row_type": "end", **meta, "id": None, "_extracted_at": extracted_at}) + "\n"

    publish_new(path, lines(), f"snapshot file already exists and is never overwritten: {path}")
    return path


def run_reconcile(args, odoo: OdooClient, results: list[dict]) -> None:
    """Write (and upload) one id snapshot per model in RECONCILE_MODELS; stop at the first failure.

    Never reads or writes the watermark state (FR-006). Appends one snapshot_result dict per model attempted
    (data-model.md §7) and logs it. Raises on the first failure; earlier models stay published.
    """
    upload = make_uploader(args.volume, overwrite=False) if args.volume else None
    run_ts = datetime.now(timezone.utc)
    stamp = run_ts.strftime("%Y%m%dT%H%M%SZ")
    for model in RECONCILE_MODELS:
        started = time.monotonic()
        result = {"model": model, "snapshot_id": snapshot_name(model, stamp), "started_at": None,
                  "expected_count": None, "ids": 0, "file": None, "upload": "not_attempted",
                  "duration_s": 0.0, "status": "ok"}
        results.append(result)
        try:
            started_at, expected, ids = read_ids(odoo, model, result)
            path = write_snapshot(ids, args.out, model, stamp, started_at, expected, run_ts.isoformat())
            result["file"] = str(path)
            if upload is None:
                result["upload"] = "skipped_no_volume"
                continue
            result["upload"] = "failed"
            upload(path, snapshot_rel_path(model, stamp))
            result["upload"] = "uploaded"
        except BaseException as exc:
            result["status"] = "failed"
            result["error"] = redact(f"{type(exc).__name__}: {exc}")
            raise
        finally:
            result["duration_s"] = round(time.monotonic() - started, 3)
            level = logging.INFO if result["status"] == "ok" else logging.ERROR
            log.log(level, "snapshot_result", extra={"fields": dict(result)})


def run_approve(args, results: list[dict] | None = None) -> int:
    """Write approve_<snapshot_id>.jsonl and upload it (research R8). No Odoo client, no ODOO_* setting.

    An approval file is never overwritten, locally or in the volume: the pipeline orders approvals by their
    earliest approved_at (FR-020), so replacing a file with a later time could reorder them on a full refresh.
    If this --out already holds an approval of the snapshot (an earlier run, for example one whose upload failed),
    that file is uploaded unchanged with its original approved_at. The upload uses overwrite=False, so a snapshot
    already approved in the volume makes the run fail and the first approval stays in force.

    Returns 0 when the approval file was uploaded, 1 otherwise. Logs one approval_result.
    """
    sid = args.approve_snapshot
    model = "crm.lead" if sid.startswith("crm_lead_") else "res.partner"
    name = f"approve_{sid}.jsonl"
    rel = f"odoo_reconcile/approvals/{name}"
    result = {"snapshot_id": sid, "model": model, "file": None, "approved_at": None, "existing": False,
              "upload": "failed", "status": "ok"}
    if results is not None:
        results.append(result)
    try:
        try:
            user = getpass.getuser()
        except Exception:  # no login name available (e.g. some service accounts)
            user = "unknown"
        row = {"snapshot_id": sid, "model": model, "approved_at": _utc_seconds(datetime.now(timezone.utc)),
               "approved_by": user, "reason": args.reason}
        path = Path(args.out) / rel
        try:
            publish_new(path, [json.dumps(row, ensure_ascii=False) + "\n"],
                        f"approval file already exists and is never overwritten: {path}")
        except FileExistsError:  # approved before from this --out: keep and re-upload that file unchanged
            result["existing"] = True
            row = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        result["file"] = str(path)
        result["approved_at"] = row.get("approved_at")
        make_uploader(args.volume, overwrite=False)(path, rel)
        result["upload"] = "uploaded"
    except BaseException as exc:
        result["status"] = "failed"
        result["error"] = redact(f"{type(exc).__name__}: {exc}")
        if not isinstance(exc, Exception):  # KeyboardInterrupt, SystemExit: logged, then re-raised
            raise
    finally:
        level = logging.INFO if result["status"] == "ok" else logging.ERROR
        log.log(level, "approval_result", extra={"fields": dict(result)})
    return 0 if result["status"] == "ok" else 1


def _main_reconcile(args, started: float) -> int:
    results: list[dict] = []
    outcome, error = "failed", None
    odoo = None
    try:
        try:
            odoo = OdooClient()
        finally:  # once per run, also when the Odoo configuration is missing or invalid (retry is then null)
            log.info("run_start", extra={"fields": {
                "mode": "reconcile", "volume": args.volume, "models": len(RECONCILE_MODELS),
                "retry": odoo.retry_policy if odoo is not None else None,
            }})
        run_reconcile(args, odoo, results)
        outcome = "succeeded"
    except KeyboardInterrupt as exc:
        outcome, error = "interrupted", exc
        raise
    except SystemExit as exc:  # the client's "Set ODOO_API_KEY" exit
        error = exc
    except Exception as exc:  # OdooError, SnapshotIncomplete, FileExistsError, upload errors
        error = exc
    finally:
        summary = {
            "mode": "reconcile",
            "result": outcome,
            "models_processed": len(results),
            "models_total": len(RECONCILE_MODELS),
            "records_total": sum(r["ids"] for r in results),
            "files_uploaded": sum(r["upload"] == "uploaded" for r in results),
            "snapshots_published": sum(r["file"] is not None and r["upload"] in ("uploaded", "skipped_no_volume")
                                       for r in results),
            "duration_s": round(time.monotonic() - started, 3),
        }
        if outcome != "succeeded":
            summary["error"] = redact(f"{type(error).__name__}: {error}")
        log.log(logging.INFO if outcome == "succeeded" else logging.ERROR, "run_summary", extra={"fields": summary})
    return 0 if outcome == "succeeded" else 1


def _main_approve(args, started: float) -> int:
    results: list[dict] = []
    outcome, error, code = "failed", "approval failed", 1
    try:
        log.info("run_start", extra={"fields": {
            "mode": "approve", "volume": args.volume, "snapshot_id": args.approve_snapshot,
        }})
        code = run_approve(args, results)
        outcome = "succeeded" if code == 0 else "failed"
        if code:
            error = results[-1]["error"]  # already "<Type>: <message>", redacted
    except KeyboardInterrupt as exc:
        outcome, error = "interrupted", f"{type(exc).__name__}: {exc}"
        raise
    finally:
        summary = {
            "mode": "approve",
            "result": outcome,
            "models_processed": 0,
            "models_total": 0,
            "records_total": 0,
            "files_uploaded": sum(r["upload"] == "uploaded" for r in results),
            "duration_s": round(time.monotonic() - started, 3),
        }
        if outcome != "succeeded":
            summary["error"] = redact(error)
        log.log(logging.INFO if outcome == "succeeded" else logging.ERROR, "run_summary", extra={"fields": summary})
    return code


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Incremental extract of Odoo CRM data to JSON Lines files, optionally uploaded to a "
                    "Unity Catalog volume. Progress is written as JSON lines to standard error.",
        epilog="Retries of temporary Odoo errors are tuned with ODOO_RETRY_ATTEMPTS (5), ODOO_RETRY_BASE_SECONDS (1), "
               "ODOO_RETRY_MAX_SECONDS (30) and ODOO_TIMEOUT_SECONDS (120). Exit status: 0 success, 1 failure, "
               "2 invalid arguments. --reconcile and --approve-snapshot never read or write the state file.")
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
    ap.add_argument("--reconcile", action="store_true",
                    help="read only the ids of crm.lead and of the companies in res.partner (archived included) "
                         "and write one id snapshot per model under <out>/odoo_reconcile/snapshots/; with "
                         "--volume, upload each right after it is written. Used by the pipeline to remove "
                         "records deleted in Odoo. Run weekly")
    ap.add_argument("--approve-snapshot", metavar="SNAPSHOT_ID",
                    help="approve a held-back id snapshot, e.g. crm_lead_ids_20261224T060000Z: writes "
                         "approve_<SNAPSHOT_ID>.jsonl and uploads it to <volume>/odoo_reconcile/approvals/. "
                         "Needs --volume; makes no Odoo call")
    ap.add_argument("--reason", metavar="TEXT", help="free text stored in the approval (only with --approve-snapshot)")
    args = ap.parse_args(argv)
    if args.reconcile and args.full:
        ap.error("--reconcile cannot be combined with --full")
    if args.reconcile and args.approve_snapshot is not None:
        ap.error("--reconcile cannot be combined with --approve-snapshot")
    if args.reason is not None and args.approve_snapshot is None:
        ap.error("--reason is only valid with --approve-snapshot")
    if args.approve_snapshot is not None:
        if not args.volume:
            ap.error("--approve-snapshot requires --volume (an approval that is never uploaded has no effect)")
        if not SNAPSHOT_ID_RE.match(args.approve_snapshot):
            ap.error(f"invalid snapshot id {args.approve_snapshot!r}: expected e.g. crm_lead_ids_20261224T060000Z "
                     f"(pattern {SNAPSHOT_ID_RE.pattern})")

    configure_logging()
    started = time.monotonic()
    if args.approve_snapshot is not None:
        return _main_approve(args, started)
    if args.reconcile:
        return _main_reconcile(args, started)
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
