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

Hard deletes in Odoo are not captured (only archived records are); see the design doc.
"""
from __future__ import annotations

import argparse
import sys
import time
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_client import OdooClient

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="./extract", help="local output folder")
    ap.add_argument("--volume", help="Unity Catalog volume path to upload to, e.g. /Volumes/workspace/retail_demo/raw")
    ap.add_argument("--state", default=str(Path(__file__).with_name("extract_state.json")))
    ap.add_argument("--full", action="store_true", help="ignore watermarks and extract everything")
    ap.add_argument("--reconcile", action="store_true", help="weekly ID snapshots only")
    args = ap.parse_args()

    odoo = OdooClient()
    state_path = Path(args.state)
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    upload = None
    if args.volume:
        from databricks.sdk import WorkspaceClient
        upload = WorkspaceClient().files.upload
    run(odoo, args, state, upload)


def run(odoo, args, state, upload):
    started = datetime.now(timezone.utc)
    stamp = started.strftime("%Y%m%dT%H%M%S%fZ")
    if getattr(args, "reconcile", False):
        for model, (domain, _) in MODELS.items():
            ids = odoo.call(model, "search", domain=domain, context={"active_test": False})
            if not isinstance(ids, list) or any(type(i) is not int for i in ids):
                raise ValueError("Invalid ID snapshot")
            rel = f"odoo/ids/{model}_{stamp}.jsonl"
            path = Path(args.out) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(dict(model=model, ids=ids, captured=started.isoformat())) + "\n")
            if upload:
                with path.open("rb") as fh:
                    upload(f"{args.volume.rstrip('/')}/{rel}", fh, overwrite=False)
            print(json.dumps(dict(model=model, snapshot_count=len(ids), file=rel)), file=sys.stderr)
        return
    for model in MODELS:
        start = time.monotonic()
        log = dict(model=model, records=0, file=None, upload="skipped")
        try:
            rows = list(extract_model(odoo, model, None if args.full else state.get(model)))
            log["records"] = len(rows)
            if not rows:
                continue
            folder = model.replace(".", "_")
            rel = f"odoo/{folder}/{folder}_{stamp}.jsonl"
            path = Path(args.out) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8") as fh:
                for row in rows:
                    print(json.dumps(dict(row, _extracted_at=started.isoformat())), file=fh)
            log["file"] = rel
            if upload:
                log["upload"] = "failed"
                with path.open("rb") as fh:
                    upload(f"{args.volume.rstrip('/')}/{rel}", fh, overwrite=False)
                log["upload"] = "ok"
                updated = {**state, model: max(r["write_date"] for r in rows)}
                target = Path(args.state)
                tmp = target.with_suffix(".tmp")
                tmp.write_text(json.dumps(updated))
                tmp.replace(target)
                state.update(updated)
        finally:
            log["duration_s"] = time.monotonic() - start
            print(json.dumps(log), file=sys.stderr)


if __name__ == "__main__":
    main()
