"""Incremental extract of Odoo CRM data to JSON Lines files, optionally uploaded to a
Unity Catalog volume for the Lakeflow pipeline.

Each run asks Odoo (JSON-2 API) only for records changed since the last run (write_date
watermark kept in extract_state.json), including archived ones (lost opportunities are archived).
Records are flattened for the lakehouse:
  - many2one  [id, "name"]  ->  <field> = id  and  <field>_name = "name"
  - many2many / one2many    ->  list of ids
  - Odoo's false for an empty non-boolean field -> null

Output: <out>/odoo/<model_with_underscores>/<model>_<UTC timestamp>.jsonl

Usage:
    python odoo_extract.py --out ./extract                       # local files only
    python odoo_extract.py --out ./extract \
        --volume /Volumes/workspace/retail_demo/raw              # also upload (needs databricks-sdk + auth)
    python odoo_extract.py --full                                 # ignore the watermark, re-extract everything

Reliability: a model's watermark only moves after its file was delivered to the volume (deliver, then commit),
the state file is replaced atomically, temporary Odoo errors are retried with backoff, and every event is a JSON
line on stderr. Exit codes: 0 all models finished, 1 at least one model failed, 2 credentials rejected or missing.

Hard deletes are detected by a separate weekly mode, ``--reconcile``: it lists every existing id (archived included)
of crm.lead and res.partner and writes one snapshot file per model to <out>/odoo/ids_<model>/. The pipeline drops
records missing from the latest snapshot. Reconcile never reads or writes the watermark state file.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from jsonlog import emit, setup_logging
from odoo_client import OdooAuthError, OdooClient, OdooError, OdooRetriesExhausted, RetryPolicy

logger = logging.getLogger("odoo.extract")

# model -> (domain, fields). Only the columns the lakehouse needs; no images or attachments, no HTML except the one
# free-text field of OPTIONAL_FIELDS below (the opportunity description, F16), and no personal
# data nobody reads (no res.users logins). The company email is the one contact field: dim_crm_customer masks it for users
# outside retail-hq. Every model here has a bronze or dim table in
# src/pipeline/crm_pipeline.sql; stage, team, lost reason and salesperson names travel as <field>_name columns of crm.lead.
MODELS = {
    "crm.lead": ([["active", "in", [True, False]]], [
        "name", "type", "partner_id", "team_id", "user_id", "stage_id", "tag_ids", "expected_revenue",
        "probability", "won_status", "active", "lost_reason_id", "date_open", "date_deadline", "date_closed",
        "city", "create_date", "write_date",
    ]),
    "res.partner": ([["is_company", "=", True], ["active", "in", [True, False]]], [
        "name", "email", "city", "country_id", "category_id", "active", "create_date", "write_date",
    ]),
    "crm.tag": ([], ["name", "write_date"]),
    "res.partner.category": ([], ["name", "write_date"]),
}
# Custom fields requested only when the Odoo database has them (fields_get lists them), so an Odoo without the field still
# extracts. crm.lead.x_contract_start is the first day of a B2B contract; the pipeline falls back to the close date without it.
# crm.lead.description is the HTML note of the opportunity (F16); the pipeline turns it into plain text in silver.
OPTIONAL_FIELDS = {"crm.lead": ["x_contract_start", "description"]}
PAGE = 500
RECONCILE_MODELS = ("crm.lead", "res.partner")
ID_PAGE = 1000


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


def _after_cursor(write_date: str, record_id: int) -> list:
    """Domain terms for rows strictly after (write_date, id) in the order "write_date asc, id asc"."""
    return ["|", ["write_date", ">", write_date], "&", ["write_date", "=", write_date], ["id", ">", record_id]]


def extract_model(odoo: OdooClient, model: str, since: Optional[str]):
    """Yield normalized records changed since the watermark, in (write_date, id) order.

    Paging is keyset-based: each page asks for rows after the last (write_date, id) already read. Offset paging
    would skip rows when records are written between two pages (they move later in the write_date order and shift
    everything after them), and the watermark would then hide the skipped rows forever.
    """
    domain, fields = MODELS[model]
    types = {f: meta["type"] for f, meta in odoo.fields_get(model).items()}
    fields = fields + [f for f in OPTIONAL_FIELDS.get(model, []) if f in types]
    # >= so records written in the same second as the last run are not missed; the pipeline dedupes
    page_domain = domain + [["write_date", ">=", since]] if since else domain
    while True:
        batch = odoo.search_read(model, page_domain, fields, order="write_date asc, id asc", limit=PAGE)
        for r in batch:
            yield normalize(r, types)
        if len(batch) < PAGE:
            break
        last = batch[-1]
        page_domain = domain + _after_cursor(last["write_date"], last["id"])


def load_state(path: Path):
    """Return (state, reason). reason is None, "missing", or "corrupt" (unreadable, empty or not a JSON object)."""
    path = Path(path)
    if not path.exists():
        return {}, "missing"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, "corrupt"
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        return {}, "corrupt"
    return data, None


def save_state(path: Path, state: dict) -> None:
    """Atomic write: temp file in the same folder, fsync, then os.replace."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps(state, indent=2))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def databricks_uploader():
    """Default uploader: (local_path, remote_path) through the Databricks SDK, created on first use."""
    holder = {}

    def upload(local_path, remote_path):
        if "w" not in holder:
            from databricks.sdk import WorkspaceClient  # pip install databricks-sdk; auth via `databricks auth login`

            holder["w"] = WorkspaceClient()
        with open(local_path, "rb") as fh:
            holder["w"].files.upload(remote_path, fh, overwrite=True)

    return upload


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a positive integer") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a positive integer (>= 1)")
    return value


def parse_args(argv=None):
    defaults = RetryPolicy()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="./extract", help="local output folder")
    ap.add_argument("--volume", help="Unity Catalog volume path to upload to, e.g. /Volumes/workspace/retail_demo/raw")
    ap.add_argument("--state", default=None,
                    help="watermark state file (default: extract_state.json next to this script)")
    ap.add_argument("--full", action="store_true", help="ignore watermarks and extract everything")
    ap.add_argument("--reconcile", action="store_true",
                    help="write id snapshots (crm.lead, res.partner) so the pipeline can drop deleted records")
    ap.add_argument("--max-attempts", type=_positive_int, default=defaults.max_attempts,
                    help="attempts per Odoo call before giving up (default %(default)s)")
    ap.add_argument("--max-wait", type=_positive_int, default=int(defaults.max_delay),
                    help="longest wait between retries, in seconds (default %(default)s)")
    args = ap.parse_args(argv)
    if args.reconcile and (args.full or args.state is not None):
        ap.error("--reconcile cannot be combined with --full or --state")
    if args.state is None:
        args.state = str(Path(__file__).with_name("extract_state.json"))
    return args


def _model_done(model, records_read, t0, file, delivery, marker):
    emit(logger, "model_done", model=model, records_read=records_read, file=file, delivery=delivery, marker=marker,
         duration_s=round(time.monotonic() - t0, 3))


def run(client, out, volume, state_path, full=False, uploader=None, now=None) -> int:
    """Extract every model; returns the exit code (0 ok, 1 a model failed, 2 credentials rejected)."""
    started = time.monotonic()
    state_path = Path(state_path)
    loaded, reset_reason = load_state(state_path)
    emit(logger, "run_started", full=bool(full), delivery=bool(volume), models=len(MODELS))
    if reset_reason:
        emit(logger, "state_reset", level=logging.WARNING, reason=reset_reason)
    elif full:
        emit(logger, "state_reset", level=logging.WARNING, reason="full_flag")
    since = {} if full else loaded  # --full only changes what is read; saved state keeps prior entries
    state = dict(loaded)

    run_ts = now or datetime.now(timezone.utc)
    stamp = run_ts.strftime("%Y%m%dT%H%M%SZ")
    if volume and uploader is None:
        uploader = databricks_uploader()
    ok = failed = 0

    def finish(code):
        emit(logger, "run_finished", models_ok=ok, models_failed=failed, exit_code=code,
             duration_s=round(time.monotonic() - started, 3))
        return code

    for model in MODELS:
        t0 = time.monotonic()
        try:
            rows = list(extract_model(client, model, since.get(model)))
        except OdooAuthError as err:
            emit(logger, "auth_failed", level=logging.ERROR, error=str(err))
            return finish(2)
        except OdooError as err:
            failed += 1
            emit(logger, "model_failed", level=logging.ERROR, model=model, error=str(err),
                 attempts=err.attempts if isinstance(err, OdooRetriesExhausted) else 1)
            continue

        if not rows:
            ok += 1
            _model_done(model, len(rows), t0, None, "none", None)
            continue

        folder = model.replace(".", "_")
        path = Path(out) / "odoo" / folder / f"{folder}_{stamp}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            for r in rows:
                r["_extracted_at"] = run_ts.isoformat()
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

        if not volume:
            ok += 1
            _model_done(model, len(rows), t0, str(path), "skipped", None)  # nothing delivered, so no marker moves
            continue
        try:
            uploader(path, f"{volume.rstrip('/')}/odoo/{folder}/{path.name}")
        except Exception as err:  # any uploader failure fails this model only
            failed += 1
            _model_done(model, len(rows), t0, str(path), "failed", None)
            logger.debug("upload failed: %s", type(err).__name__)
            continue
        marker = max((r["write_date"] for r in rows if r.get("write_date")), default=None)
        if marker:
            state[model] = marker
            save_state(state_path, state)
        ok += 1
        _model_done(model, len(rows), t0, str(path), "delivered", marker)

    return finish(1 if failed else 0)


def list_ids(client: OdooClient, model: str) -> list[int]:
    """Every existing id of a model, archived included, read page by page (all pages or an exception)."""
    domain = [["active", "in", [True, False]]]
    ids: list[int] = []
    offset = 0
    while True:
        page = client.search_ids(model, domain, limit=ID_PAGE, offset=offset)
        ids.extend(page)
        if len(page) < ID_PAGE:
            return ids
        offset += ID_PAGE


def reconcile(client, out, volume, uploader=None, now=None) -> int:
    """Write one id snapshot per model (all-or-nothing per model). Exit code: 0 ok, 1 a model failed, 2 credentials."""
    started = time.monotonic()
    emit(logger, "reconcile_started", delivery=bool(volume), models=len(RECONCILE_MODELS))
    if volume and uploader is None:
        uploader = databricks_uploader()
    ok = failed = 0
    for model in RECONCILE_MODELS:
        run_ts = now or datetime.now(timezone.utc)  # taken before the first request of this model
        folder = model.replace(".", "_")
        try:
            ids = list_ids(client, model)
            rows = [{"id": i, "model": model, "snapshot_at": run_ts.isoformat()} for i in ids]
            if not rows:  # a marker row tells an empty CRM apart from a failed run
                rows = [{"id": None, "model": model, "snapshot_at": run_ts.isoformat()}]
            path = Path(out) / "odoo" / f"ids_{folder}" / f"{folder}_ids_{run_ts.strftime('%Y%m%dT%H%M%SZ')}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
            os.replace(tmp, path)  # the final name only ever holds a complete file
            if volume:
                try:
                    uploader(path, f"{volume.rstrip('/')}/odoo/ids_{folder}/{path.name}")
                except Exception as err:
                    path.unlink(missing_ok=True)
                    raise OdooError(f"upload failed: {type(err).__name__}") from None
        except OdooAuthError as err:
            emit(logger, "auth_failed", level=logging.ERROR, error=str(err))
            return 2
        except OdooError as err:
            failed += 1
            emit(logger, "reconcile_model_failed", level=logging.ERROR, model=model,
                 error_class=type(err).__name__, error=str(err))
            continue
        ok += 1
        emit(logger, "reconcile_model_ok", model=model, ids=len(ids), file=str(path))
    emit(logger, "reconcile_done", models_ok=ok, models_failed=failed, duration_s=round(time.monotonic() - started, 3))
    return 1 if failed else 0


def main(argv=None) -> int:
    args = parse_args(argv)
    policy = RetryPolicy(max_attempts=args.max_attempts, max_delay=float(args.max_wait))
    client = OdooClient(policy=policy)
    setup_logging(client.api_key)
    if args.reconcile:
        return reconcile(client, args.out, args.volume)
    return run(client, args.out, args.volume, args.state, full=args.full)


if __name__ == "__main__":
    sys.exit(main())
