"""F16 offline demo: two fills on the test fixtures with a stand-in for the model, then what the two widgets would show.

    pip install -r requirements-dev.txt
    python scripts/f16_local_demo.py

No network, no account. The answers are canned by the stand-in of ``tests/crm_ai/stubs.py``: they are **not** AI output.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tests" / "crm_ai")]

from sql_harness import FIXTURES
from stubs import SCHEMA_PREFIX, StandInModel, build_crm_ai_db, duckdb_query, setup_sql

from crm_ai_lib import run_fill

QUERY_FILE = ROOT / "src" / "03_dashboard_queries.sql"
DATASETS = ("crm_opportunity_sentiment", "crm_at_risk_digest")
NOTES = ["<p>The team is excited to start next month.</p>", "<p>They are frustrated with late answers.</p>",
         "<p>Asked for a price list.</p>", None]


def describe_fixtures(root: Path) -> None:
    """Give the fixture opportunities a description each, so that the pipeline derives the plain text."""
    for path in sorted((root / "odoo" / "crm_lead").glob("*.jsonl")):
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for record in records:
            record["description"] = NOTES[record["id"] % len(NOTES)]
        path.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")


def dataset_query(name: str) -> str:
    """The query of dataset ``name`` in the dashboard query file."""
    pattern = rf"^-- Dataset \d+: {name}\n(?:--[^\n]*\n)+(.*?);$"
    match = re.search(pattern, QUERY_FILE.read_text(), flags=re.M | re.S)
    return match.group(1).replace(SCHEMA_PREFIX, "")


def build(root: Path):
    shutil.copytree(FIXTURES, root)
    shutil.copytree(FIXTURES / "access", root, dirs_exist_ok=True)
    describe_fixtures(root)
    con = build_crm_ai_db(root)
    # The fixtures hold too little history for a low health score, so one customer of each region is marked at risk
    con.execute("UPDATE gold_customer_health SET health_level = 'low' WHERE customer_id IN (10, 14)")
    return con


def main() -> None:
    print("OFFLINE DEMO: the answers below are canned stand-ins, not real AI output.")
    with tempfile.TemporaryDirectory() as folder:
        con = build(Path(folder) / "fixtures")
        query, model, sql = duckdb_query(con), StandInModel(), setup_sql()
        for number in (1, 2):
            counts = run_fill(query, model, sql, emit=lambda message: None)
            print(f"run {number}: " + " ".join(f"{name}={counts[name]}" for name in
                                            ("sentiment_calls", "digest_calls", "reused", "removed", "failed")))
        for name in DATASETS:
            cursor = con.execute(dataset_query(name))
            columns, rows = [c[0] for c in cursor.description], cursor.fetchall()
            print(f"\ndataset {name}: {len(rows)} rows")
            print(" | ".join(columns))
            for row in rows:
                print(" | ".join("-" if value is None else str(value) for value in row))


if __name__ == "__main__":
    main()
