"""F16: ``silver_crm_opportunities.description_text``, the plain text of the HTML description from Odoo."""
import json
import shutil

import pytest
from sql_harness import FIXTURES, build_database

CASES = {
    "plain": ("Keen to start", "Keen to start"),
    "tags": ("<p>Keen<br/>to <b>start</b></p>", "Keen to start"),
    "entities": ("<p>Bread&nbsp;&amp;&nbsp;butter &lt;now&gt; &quot;yes&quot; it&#39;s on</p>",
                 "Bread & butter <now> \"yes\" it's on"),
    "escaped_entity": ("&amp;lt;", "&lt;"),
    "spanish": ("<p>El cliente está   muy\ncontento, señor</p>", "El cliente está muy contento, señor"),
    "empty": ("", None),
    "spaces": ("   ", None),
    "markup_only": ("<p><br></p>&nbsp;", None),
    "null": (None, None),
}


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    root = tmp_path_factory.mktemp("description") / "fx"
    shutil.copytree(FIXTURES, root)
    rows = []
    for number, (name, (raw, _)) in enumerate(CASES.items(), start=500):
        rows.append({"id": number, "name": name, "type": "opportunity", "partner_id": 10, "expected_revenue": 1.0,
                     "tag_ids": [1], "active": True, "create_date": "2026-12-20 00:00:00", "write_date": "2026-12-20 00:00:00",
                     "partner_id_name": "Customer 10", "team_id_name": "B2B", "user_id_name": "Ana", "stage_id_name": "New",
                     "probability": 10.0, "won_status": "pending", "lost_reason_id_name": None, "x_contract_start": None,
                     "date_open": "2026-12-20 00:00:00", "date_deadline": None, "date_closed": None, "description": raw})
    (root / "odoo" / "crm_lead" / "crm_lead_20261220T000000Z.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return build_database(root)


def test_description_text(con):
    found = dict(con.execute(
        "SELECT opportunity_name, description_text FROM silver_crm_opportunities WHERE opportunity_id >= 500").fetchall())
    assert found == {name: expected for name, (_, expected) in CASES.items()}


def test_fixtures_without_the_key_still_load():
    con = build_database()
    assert con.execute("SELECT count(description_text), count(*) FROM silver_crm_opportunities").fetchone()[0] == 0


def test_no_gold_table_holds_the_description(con):
    columns = con.execute("SELECT table_name, column_name FROM information_schema.columns "
                          "WHERE column_name LIKE '%description%'").fetchall()
    assert not [table for table, _ in columns if table.startswith(("gold_", "dim_"))]
