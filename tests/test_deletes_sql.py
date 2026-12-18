"""Deleted-record handling in crm_pipeline.sql, run in DuckDB through tests/sql_harness.py.

Base scenario (tests/fixtures/sql/README.md): snapshots on 2026-12-11 and 2026-12-18; opportunity 2 and company 11 were
deleted between them, 3 and 12 are archived, opportunity 4 was created after the latest snapshot.
"""
import json
import shutil
from datetime import datetime

import pytest
from sql_harness import FIXTURES, build_database

S1 = "2026-12-11T06:00:00+00:00"
S2 = "2026-12-18T06:00:00+00:00"
S3 = "2026-12-25T06:00:00+00:00"
FOLDER = {"crm.lead": "ids_crm_lead", "res.partner": "ids_res_partner"}


@pytest.fixture
def scenario(tmp_path):
    root = tmp_path / "fx"
    shutil.copytree(FIXTURES, root)
    return root


def write_snapshot(root, model, stamp, snapshot_at, ids):
    rows = [{"id": i, "model": model, "snapshot_at": snapshot_at} for i in ids] or [
        {"id": None, "model": model, "snapshot_at": snapshot_at}]
    path = root / "odoo" / FOLDER[model] / f"{model.replace('.', '_')}_ids_{stamp}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def drop_snapshots(root, model, keep=()):
    for f in (root / "odoo" / FOLDER[model]).glob("*.jsonl"):
        if not any(k in f.name for k in keep):
            f.unlink()


def ids(con, sql):
    return [r[0] for r in con.execute(sql).fetchall()]


def audit(con):
    return {(r[0], r[1]): r[2:] for r in con.execute(
        "SELECT model, record_id, first_detected_at, first_detected_date, status, last_seen_present_at "
        "FROM gold_crm_deleted_records").fetchall()}


def opportunities(con):
    return ids(con, "SELECT opportunity_id FROM silver_crm_opportunities ORDER BY 1")


def customers(con):
    return ids(con, "SELECT customer_id FROM dim_crm_customer ORDER BY 1")


# ---- US1: deleted records leave the pipeline ----

def test_deleted_opportunity_is_excluded_from_silver_and_gold():
    con = build_database()
    assert 2 not in opportunities(con)
    assert 2 not in ids(con, "SELECT opportunity_id FROM gold_crm_opportunities")


def test_deleted_customer_is_excluded_from_dim():
    assert 11 not in customers(build_database())


def test_pipeline_total_drops_by_the_deleted_revenue():
    con = build_database()
    total = con.execute("SELECT SUM(expected_revenue) FROM gold_crm_opportunities").fetchone()[0]
    assert total == 1200.0 + 300.0 + 700.0 + 2000.0  # opportunity 2 (500) is gone


def test_several_deleted_opportunities_are_removed_together(scenario):
    write_snapshot(scenario, "crm.lead", "20261225", S3, [5])
    # 1, 2, 3 and 4 all existed before the new snapshot and are missing from it
    assert opportunities(build_database(scenario)) == [5]


def test_the_latest_snapshot_decides_even_if_an_older_one_lists_the_id(scenario):
    # the 2026-12-11 snapshot lists opportunity 2, the 2026-12-18 one does not
    con = build_database(scenario)
    assert 2 not in opportunities(con)
    drop_snapshots(scenario, "crm.lead", keep=("20261211",))
    assert 2 in opportunities(build_database(scenario))


# ---- US2: archived and young records stay ----

def test_archived_opportunity_and_company_stay():
    con = build_database()
    assert 3 in opportunities(con)
    assert 12 in customers(con)
    assert con.execute("SELECT active FROM silver_crm_opportunities WHERE opportunity_id = 3").fetchone()[0] is False


def test_record_created_after_the_snapshot_stays():
    assert 4 in opportunities(build_database())


def test_no_snapshot_yet_removes_nothing(scenario):
    drop_snapshots(scenario, "crm.lead")
    drop_snapshots(scenario, "res.partner")
    con = build_database(scenario)
    assert opportunities(con) == [1, 2, 3, 4, 5]
    assert customers(con) == [10, 11, 12]
    assert audit(con) == {}


def test_a_model_without_snapshot_is_not_filtered_by_another_models_snapshot(scenario):
    drop_snapshots(scenario, "res.partner")
    con = build_database(scenario)
    assert customers(con) == [10, 11, 12]
    assert 2 not in opportunities(con)


# ---- US3: audit trail ----

def test_audit_has_one_row_per_deleted_record_and_never_archived_ones():
    con = build_database()
    rows = audit(con)
    assert set(rows) == {("crm.lead", 2), ("res.partner", 11)}


def test_first_detection_is_the_snapshot_lacking_the_record():
    detected_at, detected_date, status, last_seen = audit(build_database())[("crm.lead", 2)]
    assert detected_at == datetime(2026, 12, 18, 6, 0)
    assert str(detected_date) == "2026-12-18"
    assert status == "deleted"
    assert last_seen == datetime(2026, 12, 11, 6, 0)


def test_a_later_snapshot_without_the_record_keeps_the_original_date_and_adds_no_row(scenario):
    write_snapshot(scenario, "crm.lead", "20261225", S3, [1, 3, 5])
    rows = audit(build_database(scenario))
    assert list(rows).count(("crm.lead", 2)) == 1
    assert rows[("crm.lead", 2)][0] == datetime(2026, 12, 18, 6, 0)


def test_record_created_and_deleted_between_snapshots_is_caught(scenario):
    # opportunity 6 exists only in bronze: created after S2, absent from S3
    extract = scenario / "odoo" / "crm_lead" / "crm_lead_20261224T000000Z.jsonl"
    row = json.loads((scenario / "odoo" / "crm_lead" / "crm_lead_20261206T000000Z.jsonl").read_text().splitlines()[0])
    row.update(id=6, name="Short lived", create_date="2026-12-20 08:00:00", write_date="2026-12-20 08:00:00")
    extract.write_text(json.dumps(row) + "\n")
    write_snapshot(scenario, "crm.lead", "20261225", S3, [1, 3, 5])
    con = build_database(scenario)
    assert audit(con)[("crm.lead", 6)][0] == datetime(2026, 12, 25, 6, 0)
    assert 6 not in opportunities(con)


def test_ids_only_in_a_later_snapshot_are_not_reported_missing_in_earlier_ones(scenario):
    write_snapshot(scenario, "crm.lead", "20261225", S3, [1, 3, 5, 99])  # 99 never appears in bronze
    assert ("crm.lead", 99) not in audit(build_database(scenario))


# ---- restore ----

def test_restored_record_returns_to_silver_with_the_original_detection(scenario):
    write_snapshot(scenario, "crm.lead", "20261225", S3, [1, 2, 3, 5])
    con = build_database(scenario)
    assert 2 in opportunities(con)
    detected_at, _, status, last_seen = audit(con)[("crm.lead", 2)]
    assert status == "restored"
    assert detected_at == datetime(2026, 12, 18, 6, 0)
    assert last_seen == datetime(2026, 12, 25, 6, 0)


def test_missing_again_after_a_restore_is_deleted_with_the_original_date(scenario):
    write_snapshot(scenario, "crm.lead", "20261225", S3, [1, 2, 3, 5])
    write_snapshot(scenario, "crm.lead", "20270101", "2027-01-01T06:00:00+00:00", [1, 3, 5])
    con = build_database(scenario)
    assert 2 not in opportunities(con)
    detected_at, _, status, _ = audit(con)[("crm.lead", 2)]
    assert status == "deleted" and detected_at == datetime(2026, 12, 18, 6, 0)


# ---- empty-kind marker ----

def test_empty_snapshot_marker_deletes_every_known_record_of_that_kind(scenario):
    write_snapshot(scenario, "res.partner", "20261225", S3, [])
    con = build_database(scenario)
    assert customers(con) == []
    rows = audit(con)
    assert {k for k in rows if k[0] == "res.partner"} == {("res.partner", 10), ("res.partner", 11), ("res.partner", 12)}
    assert all(k[1] is not None for k in rows)
