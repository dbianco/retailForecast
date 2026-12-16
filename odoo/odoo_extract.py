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
    args = ap.parse_args()

    odoo = OdooClient()
    state_path = Path(args.state)
    state = {} if args.full or not state_path.exists() else json.loads(state_path.read_text())
    run_ts = datetime.now(timezone.utc)
    stamp = run_ts.strftime("%Y%m%dT%H%M%SZ")
    written = []

    for model in MODELS:
        rows = list(extract_model(odoo, model, state.get(model)))
        if not rows:
            print(f"{model:22s} no changes")
            continue
        folder = model.replace(".", "_")
        path = Path(args.out) / "odoo" / folder / f"{folder}_{stamp}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w") as fh:
            for r in rows:
                r["_extracted_at"] = run_ts.isoformat()
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        state[model] = max(r["write_date"] for r in rows if r.get("write_date"))
        written.append((path, f"odoo/{folder}/{path.name}"))
        print(f"{model:22s} {len(rows):5d} records -> {path}")

    if args.volume and written:
        from databricks.sdk import WorkspaceClient  # pip install databricks-sdk; auth via `databricks auth login`

        w = WorkspaceClient()
        for local, rel in written:
            with local.open("rb") as fh:
                w.files.upload(f"{args.volume.rstrip('/')}/{rel}", fh, overwrite=True)
        print(f"Uploaded {len(written)} files to {args.volume}/odoo/")

    state_path.write_text(json.dumps(state, indent=2))


if __name__ == "__main__":
    main()
