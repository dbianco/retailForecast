"""gold_b2b_contracts and the category and start-date columns of crm_pipeline.sql, run in DuckDB (tests/sql_harness.py).

Each test copies the base fixtures (tests/fixtures/sql/README.md) and adds opportunities 100+ created after the latest
snapshot, so the deleted-record filter keeps them. Tags: 1 = S04 store, 2 = Cat: Dairy, 3 = Cat: Snacks, 4 = S05 store,
5 = a tag that is neither a store nor a category.
"""
import json
import shutil
from datetime import date

import pytest
from sql_harness import FIXTURES, build_database

DAIRY, SNACKS, STORE_S04, STORE_S05, OTHER = 2, 3, 1, 4, 5


@pytest.fixture
def root(tmp_path):
    target = tmp_path / "fx"
    shutil.copytree(FIXTURES, target)
    return target


def lead(opportunity_id, tags, start="2026-12-10", value=3000.0, status="won", active=True, closed="2026-12-05 10:00:00",
         name="Opportunity"):
    return {
        "id": opportunity_id, "name": name, "type": "opportunity", "partner_id": 10, "partner_id_name": "Customer 10",
        "team_id_name": "B2B", "user_id_name": "Ana", "stage_id_name": "Won", "tag_ids": tags, "expected_revenue": value,
        "probability": 100.0 if status == "won" else 0.0, "won_status": status, "active": active, "lost_reason_id_name": None,
        "date_open": "2026-12-01 09:00:00", "date_deadline": "2026-12-31", "date_closed": closed,
        "create_date": "2026-12-20 09:00:00", "write_date": "2026-12-20 09:00:00", "x_contract_start": start,
        "_extracted_at": "2026-12-21T00:00:00+00:00",
    }


def contracts(root, *leads):
    path = root / "odoo" / "crm_lead" / "crm_lead_20261221T000000Z.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in leads))
    con = build_database(root)
    rows = con.execute(
        "SELECT opportunity_id, store_id, category, monthly_value, closed_date, start_date, start_date_source, usable, "
        "unusable_reason FROM gold_b2b_contracts ORDER BY 1").fetchall()
    return {r[0]: r[1:] for r in rows}


def test_usable_contract_has_store_category_value_and_field_start(root):
    got = contracts(root, lead(100, [STORE_S04, DAIRY]))[100]
    assert got == ("S04", "Dairy", 3000.0, date(2026, 12, 5), date(2026, 12, 10), "field", True, None)


def test_only_won_active_opportunities_are_listed(root):
    got = contracts(
        root,
        lead(100, [STORE_S04, DAIRY]),
        lead(101, [STORE_S04, DAIRY], status="lost", active=False),
        lead(102, [STORE_S04, DAIRY], active=False),                      # a won contract archived afterwards
        lead(103, [STORE_S04, DAIRY], status="pending", closed=None))
    assert 100 in got and not {101, 102, 103} & set(got)


def test_contract_deleted_in_odoo_is_excluded(root):
    # opportunity 2 of the base fixtures is won and active but missing from the latest snapshot
    assert 2 not in contracts(root, lead(100, [STORE_S04, DAIRY]))


@pytest.mark.parametrize("tags, reason", [
    ([DAIRY], "no_store"),
    ([OTHER, DAIRY], "no_store"),
    ([STORE_S04], "no_category"),
    ([STORE_S04, OTHER], "no_category"),
    ([STORE_S04, STORE_S05, DAIRY], "multiple_store_tags"),
    ([STORE_S04, DAIRY, SNACKS], "multiple_category_tags"),
])
def test_tag_problems_make_the_contract_unusable_with_a_reason(root, tags, reason):
    got = contracts(root, lead(100, tags))[100]
    assert got[-2:] == (False, reason)


@pytest.mark.parametrize("value", [0.0, -50.0, None])
def test_non_positive_value_is_unusable(root, value):
    assert contracts(root, lead(100, [STORE_S04, DAIRY], value=value))[100][-2:] == (False, "non_positive_value")


def test_no_start_date_and_no_close_date_is_unusable(root):
    got = contracts(root, lead(100, [STORE_S04, DAIRY], start=None, closed=None))[100]
    assert got[-2:] == (False, "no_start_date_and_no_close_date")


def test_missing_start_date_falls_back_to_the_close_date_and_stays_usable(root):
    got = contracts(root, lead(100, [STORE_S04, DAIRY], start=None))[100]
    assert got[3:6] == (date(2026, 12, 5), date(2026, 12, 5), "close_date")
    assert got[-2:] == (True, None)


def test_category_comes_from_the_tag_not_from_the_name(root):
    got = contracts(root, lead(100, [STORE_S04, SNACKS], name="Cafe Norte: Dairy monthly supply"))[100]
    assert got[1] == "Snacks"


def test_gold_opportunities_keep_a_row_without_category_and_expose_the_new_columns(root):
    path = root / "odoo" / "crm_lead" / "crm_lead_20261221T000000Z.jsonl"
    path.write_text(json.dumps(lead(100, [STORE_S04])) + "\n")
    con = build_database(root)
    row = con.execute(
        "SELECT category, category_tag_count, contract_start_date FROM gold_crm_opportunities WHERE opportunity_id = 100"
    ).fetchone()
    assert row == (None, 0, date(2026, 12, 10))
    existing = con.execute(
        "SELECT category, category_tag_count, contract_start_date FROM gold_crm_opportunities WHERE opportunity_id = 1"
    ).fetchone()
    assert existing == ("Dairy", 1, date(2026, 12, 10))


def test_tag_dimension_parses_the_category(root):
    con = build_database(root)
    got = dict(con.execute("SELECT tag_name, category FROM dim_crm_tag").fetchall())
    assert got["Cat: Dairy"] == "Dairy" and got["S04 Nueva Cordoba"] is None and got["Priority customer"] is None
