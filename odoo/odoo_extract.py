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
import os
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path

from odoo_client import OdooClient, OdooError

# model -> (domain, fields). Only the columns the lakehouse needs; no HTML, images or attachments, and no personal
# data nobody reads (no res.users logins, no partner emails). Every model here has a bronze or dim table in
# src/pipeline/crm_pipeline.sql; stage, team, lost reason and salesperson names travel as <field>_name columns of crm.lead.
MODELS = {
    "crm.lead": ([["active", "in", [True, False]]], [
        "name", "type", "partner_id", "team_id", "user_id", "stage_id", "tag_ids", "expected_revenue",
        "probability", "won_status", "active", "lost_reason_id", "date_open", "date_deadline", "date_closed",
        "city", "create_date", "write_date",
    ]),
    "res.partner": ([["is_company", "=", True], ["active", "in", [True, False]]], [
        "name", "city", "country_id", "category_id", "active", "create_date", "write_date",
    ]),
    "crm.tag": ([], ["name", "write_date"]),
    "res.partner.category": ([], ["name", "write_date"]),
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


def _after_cursor(write_date: str, record_id: int) -> list:
    """Domain for rows strictly after (write_date, id) in the order "write_date asc, id asc"."""
    return ["|", ["write_date", ">", write_date], "&", ["write_date", "=", write_date], ["id", ">", record_id]]


def read_state(entry) -> tuple[str | None, set[int]]:
    """Watermark entry -> (write_date, ids already extracted at exactly that write_date).
    Older state files stored just the write_date string."""
    if not entry:
        return None, set()
    if isinstance(entry, str):
        return entry, set()
    return entry.get("write_date"), set(entry.get("ids", []))


def extract_model(odoo: OdooClient, model: str, since: str | None, seen_ids: Iterable[int] = (), page: int = PAGE):
    """Yield normalized records changed since the watermark, in (write_date, id) order.

    Paging is keyset-based: each page asks for rows after the last (write_date, id) already read.
    Offset paging would skip rows when records are written between two pages (they move up in the
    write_date order and shift everything after them), and the watermark would then hide them forever.
    Records already extracted at exactly the watermark (seen_ids) are not yielded again.
    """
    domain, fields = MODELS[model]
    types = {f: meta["type"] for f, meta in odoo.fields_get(model).items()}
    seen = set(seen_ids)
    # >= so records written in the same second as the last run are not missed; seen_ids filters the repeats
    page_domain = domain + [["write_date", ">=", since]] if since else domain
    while True:
        batch = odoo.search_read(model, page_domain, fields, order="write_date asc, id asc", limit=page)
        for r in batch:
            if since and r.get("write_date") == since and r["id"] in seen:
                continue
            yield normalize(r, types)
        if len(batch) < page:
            break
        last = batch[-1]
        page_domain = domain + _after_cursor(last["write_date"], last["id"])


class Watermark:
    """Tracks the highest write_date seen in a run and every id written at exactly that instant."""

    def __init__(self, since: str | None = None, seen_ids: Iterable[int] = ()):
        self.top = since
        self.ids = set(seen_ids)

    def update(self, record: dict) -> None:
        wd = record.get("write_date")
        if not wd:
            return
        if self.top is None or wd > self.top:
            self.top, self.ids = wd, {record["id"]}
        elif wd == self.top:
            self.ids.add(record["id"])

    def entry(self) -> dict | None:
        """State entry to store, or None if no record has been seen (the state must not move)."""
        return None if self.top is None else {"write_date": self.top, "ids": sorted(self.ids)}


def write_json_atomic(path: Path, data) -> None:
    """Write via a temp file in the same folder and os.replace, so a crash never leaves a truncated state file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="./extract", help="local output folder")
    ap.add_argument("--volume", help="Unity Catalog volume path to upload to, e.g. /Volumes/workspace/retail_demo/raw")
    ap.add_argument("--state", default=str(Path(__file__).with_name("extract_state.json")))
    ap.add_argument("--full", action="store_true", help="ignore watermarks and extract everything")
    args = ap.parse_args()

    odoo = OdooClient()
    state_path = Path(args.state)
    state = {} if args.full or not state_path.exists() else json.loads(state_path.read_text(encoding="utf-8"))
    run_ts = datetime.now(timezone.utc)
    stamp = run_ts.strftime("%Y%m%dT%H%M%SZ")
    written = []

    new_state = dict(state)
    for model in MODELS:
        since, seen_ids = read_state(state.get(model))
        folder = model.replace(".", "_")
        path = Path(args.out) / "odoo" / folder / f"{folder}_{stamp}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        mark = Watermark(since, seen_ids)
        count = 0
        # Stream to disk page by page: memory stays flat however many records changed
        part = path.with_name(path.name + ".part")  # renamed only when complete: no half-written file under the final name
        with part.open("w", encoding="utf-8") as fh:
            for r in extract_model(odoo, model, since, seen_ids):
                mark.update(r)
                r["_extracted_at"] = run_ts.isoformat()
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                count += 1
        if not count:
            part.unlink()
            print(f"{model:22s} no changes")
            continue
        part.replace(path)
        new_state[model] = mark.entry()
        written.append((path, f"odoo/{folder}/{path.name}"))
        print(f"{model:22s} {count:5d} records -> {path}")

    if args.volume and written:
        from databricks.sdk import WorkspaceClient  # pip install databricks-sdk; auth via `databricks auth login`

        w = WorkspaceClient()
        for local, rel in written:
            with local.open("rb") as fh:
                w.files.upload(f"{args.volume.rstrip('/')}/{rel}", fh, overwrite=True)
        print(f"Uploaded {len(written)} files to {args.volume}/odoo/")

    write_json_atomic(state_path, new_state)


def main():
    try:
        run()
    except OdooError as exc:
        raise SystemExit(f"error: {exc}") from exc


if __name__ == "__main__":
    main()
