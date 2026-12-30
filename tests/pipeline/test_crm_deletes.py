"""F3 pipeline tests: the real src/pipeline/crm_pipeline.sql run in DuckDB on fixture data.

Test names carry the quickstart.md §3 scenario ids, so `pytest -k <id>` finds them.
"""
from __future__ import annotations

import functools
import json
from argparse import Namespace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from pipeline_harness import BASELINE_COMPANIES, BASELINE_LEADS, PRE_F3_SQL, Pipeline, load_baseline, shift

OUTPUT_TABLES = ("silver_crm_opportunities", "dim_crm_customer", "gold_crm_opportunities", "gold_store_b2b_monthly")


def outputs(p: Pipeline) -> dict[str, list[tuple]]:
    return {t: p.rows(t) for t in OUTPUT_TABLES}


@functools.lru_cache(maxsize=None)
def pre_f3_outputs(setup=load_baseline) -> dict[str, list[tuple]]:
    """Silver, dimension and gold rows of the frozen pre-F3 SQL on the fixtures `setup` loads (cached; read-only)."""
    golden = Pipeline(PRE_F3_SQL)
    setup(golden)
    golden.run()
    result = outputs(golden)
    golden.close()
    return result


# --- Foundational (T005, T009) ---------------------------------------------------------------------


def test_pre_f3_golden_matches_current_sql(baseline):
    baseline.run()
    current = outputs(baseline)
    assert current == pre_f3_outputs()
    assert all(current[t] for t in OUTPUT_TABLES), "baseline must populate every output table"


def test_fr023_bronze_unchanged(baseline):
    baseline.add_snapshot("crm.lead", "2026-12-10 06:00:00", [41, 43, 44, 45])
    baseline.add_approval("crm_lead_ids_20261210T060000Z")
    before = baseline.bronze_snapshot()
    baseline.run()
    for st in baseline.statements:
        baseline.con.execute(f"SELECT * FROM {st.name}").fetchall()
    assert 42 not in baseline.ids("silver_crm_opportunities", "opportunity_id")
    assert baseline.bronze_snapshot() == before


def test_r16_settings_rows_valid(pipeline):
    """data-model.md §3.3: the first row is the default; rows are appended in effective_from order."""
    pipeline.run()
    rows = pipeline.con.execute("SELECT effective_from, max_removal_share, clock_margin_minutes "
                                "FROM crm_reconcile_settings").fetchall()
    assert rows[0] == (datetime(1970, 1, 1), Decimal("0.1"), 10)
    starts = [r[0] for r in rows]
    assert all(a < b for a, b in zip(starts, starts[1:])), "effective_from must strictly increase in VALUES order"
    for _, share, margin in rows:
        assert 0 < share <= 1
        assert margin >= 0
    assert pipeline.statement("crm_reconcile_settings").comment


# --- shared fixtures and helpers for the F3 scenarios ------------------------------------------------

LEAD, PARTNER = "crm.lead", "res.partner"
S1_T, S2_T, S3_T, S4_T = "2026-12-10 06:00:00", "2026-12-17 06:00:00", "2026-12-24 06:00:00", "2026-12-31 06:00:00"
FILLER_LEADS = range(1000, 1100)
FILLER_COMPANIES = range(2000, 2100)
LEADS = set(BASELINE_LEADS) | set(FILLER_LEADS)
COMPANIES = set(BASELINE_COMPANIES) | set(FILLER_COMPANIES)
LATE = "2026-12-28T00:00:00+00:00"  # _extracted_at of record versions that arrive late
TWENTY_PERCENT = set(range(1000, 1021))  # 21 of 105 leads


def ts(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")


def load_population(p: Pipeline):
    """The quickstart baseline plus 100 filler opportunities and companies, so one record is under 10%."""
    load_baseline(p)
    p.add_leads(FILLER_LEADS)
    p.add_companies(FILLER_COMPANIES)


@pytest.fixture
def population(pipeline):
    load_population(pipeline)
    return pipeline


def snapshot_both(p, started_at, lacking_leads=(), lacking_companies=(), **kw):
    """One complete snapshot per model listing the population minus the given ids; returns (lead_sid, partner_sid)."""
    lead = p.add_snapshot(LEAD, started_at, LEADS - set(lacking_leads), **kw)
    partner = p.add_snapshot(PARTNER, started_at, COMPANIES - set(lacking_companies), **kw)
    return lead, partner


def silver_ids(p):
    return p.ids("silver_crm_opportunities", "opportunity_id")


def dim_ids(p):
    return p.ids("dim_crm_customer", "customer_id")


def audit(p) -> dict[tuple, dict]:
    return {(r["model"], r["record_id"]): r for r in p.dicts("deleted_crm_records")}


def lead_audit(p) -> dict[int, tuple]:
    """crm.lead audit rows as record_id -> (detected_by_snapshot_id, is_deleted)."""
    return {k[1]: (r["detected_by_snapshot_id"], r["is_deleted"]) for k, r in audit(p).items() if k[0] == LEAD}


def full_state(p):
    return {"status": p.status(), "outputs": outputs(p), "audit": audit(p)}


def assert_run_state(p, expected_status, expected_silver_ids=None, expected_dim_ids=None, expected_audit=None,
                     rerun=True):
    """Run the pipeline, run it a second time on the same inputs and assert identical output (rerun stability),
    then check statuses, silver, dimension and audit.

    expected_audit: crm.lead record_id -> (detected_by_snapshot_id, is_deleted), as returned by lead_audit().
    Returns the status rows keyed by snapshot id. Multi-step scenarios check rerun stability at their last step
    (quickstart §3: every scenario runs the views twice on the same inputs) and use check_state() before it.
    """
    p.run()
    if rerun:
        first = full_state(p)
        p.run()
        assert full_state(p) == first, "a second run on the same inputs changed the output"
    assert p.statuses() == expected_status
    if expected_silver_ids is not None:
        assert silver_ids(p) == set(expected_silver_ids)
    if expected_dim_ids is not None:
        assert dim_ids(p) == set(expected_dim_ids)
    if expected_audit is not None:
        assert lead_audit(p) == expected_audit
    return p.status()


def check_state(p, expected_status, expected_silver_ids=None, expected_dim_ids=None, expected_audit=None):
    """assert_run_state without the second run, for the intermediate steps of a scenario."""
    return assert_run_state(p, expected_status, expected_silver_ids, expected_dim_ids, expected_audit, rerun=False)


def threshold(row):
    return {k: row[k] for k in ("threshold_basis", "threshold_count", "threshold_base", "threshold_share",
                                "predecessor_snapshot_id", "max_removal_share", "exceeds_threshold")}


DECISION_FIELDS = ("status", "seq", "predecessor_snapshot_id", "threshold_basis", "threshold_count", "threshold_base",
                   "exceeds_threshold", "is_approved", "held_by_snapshot_id")


def decisions(st):
    """Status rows reduced to the decision fields, for complete intermediate-state assertions."""
    return {sid: tuple(row[k] for k in DECISION_FIELDS) for sid, row in st.items()}


def held_back_rows(p):
    return [v["snapshot_id"] for v in p.violations("crm_reconcile_snapshot_status", "snapshot_not_held_back")]


# --- User Story 1 (T013) -----------------------------------------------------------------------------


def test_us1_4_no_snapshot_equals_pre_f3(population):
    population.run()
    assert outputs(population) == pre_f3_outputs(load_population)
    assert population.rows("deleted_crm_records") == []
    assert population.rows("crm_reconcile_snapshot_status") == []


def test_us1_3_full_snapshot_removes_nothing(population):
    lead, partner = snapshot_both(population, S1_T)
    assert_run_state(population, {lead: "applied", partner: "applied"}, LEADS, COMPANIES, {})
    assert outputs(population) == pre_f3_outputs(load_population)
    assert all(r["missing_count"] == 0 for r in population.status().values())


def test_us1_1_deleted_opportunity_removed(population):
    lead, partner = snapshot_both(population, S1_T, lacking_leads=[42])
    assert_run_state(population, {lead: "applied", partner: "applied"}, LEADS - {42}, COMPANIES)
    golden, current = pre_f3_outputs(load_population), outputs(population)
    for table in ("silver_crm_opportunities", "gold_crm_opportunities"):  # first column: opportunity_id
        assert current[table] == [r for r in golden[table] if r[0] != 42], table
    assert current["dim_crm_customer"] == golden["dim_crm_customer"]
    assert 42 not in population.ids("gold_crm_opportunities", "opportunity_id")
    # its store's month loses one won deal and its contract value; every other row is unchanged
    before = {(r[0], r[3]): r for r in golden["gold_store_b2b_monthly"]}
    after = {(r[0], r[3]): r for r in current["gold_store_b2b_monthly"]}
    assert before.keys() == after.keys()
    nov = ("S01", date(2026, 11, 1))
    assert {k for k in before if before[k] != after[k]} == {nov}
    assert after[nov][5] == before[nov][5] - 1  # b2b_deals_won
    assert after[nov][7] == before[nov][7] - 5000.0  # b2b_new_monthly_contract_value


def test_us1_2_deleted_company_removed(population):
    lead, partner = snapshot_both(population, S1_T, lacking_companies=[7])
    assert_run_state(population, {lead: "applied", partner: "applied"}, LEADS, COMPANIES - {7})
    (opp,) = population.dicts("silver_crm_opportunities", where="opportunity_id = 41")
    assert (opp["customer_id"], opp["customer_name"]) == (7, "Acme Foods")
    (gold,) = population.dicts("gold_crm_opportunities", where="opportunity_id = 41")
    assert gold["customer_id"] == 7 and gold["industry"] is None


# --- User Story 1: pipeline safety rules built with the deciding snapshot (T014) ---------------------


def _incomplete(p, variant):
    ids = sorted(LEADS - {42})
    n = len(ids)
    sid = "crm_lead_ids_20261210T060000Z"
    counts = {"expected_count": n, "actual_count": n}
    if variant == "count_mismatch":
        p.add_snapshot(LEAD, S1_T, ids, override={"expected_count": n + 1})
        return f"count mismatch {n}/{n + 1}"
    if variant == "actual_mismatch":
        p.add_snapshot(LEAD, S1_T, ids, override={"actual_count": n - 1})
        return f"count mismatch {n}/{n}"
    if variant == "no_end_row":
        p.add_snapshot(LEAD, S1_T, ids, drop_end_row=True)
        return "no end row"
    if variant == "inconsistent_metadata":
        p.add_snapshot(LEAD, S1_T, ids[:-1], drop_end_row=True, override=counts)
        p.add_snapshot(LEAD, shift(S1_T, 1), ids[-1:], snapshot_id=sid, override=counts)
        return "inconsistent metadata"
    if variant == "unknown_model":
        p.add_snapshot("crm.stage", S1_T, ids, snapshot_id="crm_stage_ids_20261210T060000Z")
        return "unknown model crm.stage"
    if variant == "prefix_mismatch":
        p.add_snapshot(PARTNER, S1_T, ids, snapshot_id=sid)
        return "snapshot id does not match model res.partner"
    if variant == "two_end_rows":  # a second, different end row in the same file
        p.add_snapshot(LEAD, S1_T, ids)
        p.con.execute("INSERT INTO bronze_odoo_ids SELECT * REPLACE (123 AS id) FROM bronze_odoo_ids "
                      "WHERE row_type = 'end'")
        return "more than one end row"
    if variant == "two_end_rows_across_files":  # each file complete on its own, but their end rows differ
        p.add_snapshot(LEAD, S1_T, ids)
        p.add_snapshot(LEAD, S1_T, ids, source_file="/v/copy.jsonl", end_override={"id": 123})
        return "more than one end row"
    if variant == "date_only_started_at":
        p.add_snapshot(LEAD, S1_T, ids, override={"started_at": "2026-12-10"})
        return "invalid started_at"
    if variant == "iso_started_at":
        p.add_snapshot(LEAD, S1_T, ids, override={"started_at": "2026-12-10T06:00:00"})
        return "invalid started_at"
    if variant == "split_across_files":
        p.add_snapshot(LEAD, S1_T, ids[:50], drop_end_row=True, source_file="/v/part1.jsonl", override=counts)
        p.add_snapshot(LEAD, S1_T, ids[50:], source_file="/v/part2.jsonl", override=counts)
        return "no file is complete on its own"
    raise AssertionError(variant)


@pytest.mark.parametrize("variant", ["count_mismatch", "actual_mismatch", "no_end_row", "inconsistent_metadata",
                                     "unknown_model", "prefix_mismatch", "split_across_files", "two_end_rows",
                                     "two_end_rows_across_files", "date_only_started_at", "iso_started_at"])
def test_us2_2_incomplete_snapshot_ignored(population, variant):
    reason = _incomplete(population, variant)
    population.run()
    (row,) = population.status().values()
    assert row["status"] == "incomplete_ignored" and row["is_complete"] is False
    assert row["reason"] == reason
    assert row["seq"] is None and row["missing_count"] is None
    assert silver_ids(population) == LEADS and dim_ids(population) == COMPANIES
    assert outputs(population) == pre_f3_outputs(load_population)
    assert population.rows("deleted_crm_records") == []


def test_us2_3_archived_lost_kept(population):
    lead, partner = snapshot_both(population, S1_T)
    assert_run_state(population, {lead: "applied", partner: "applied"}, LEADS, COMPANIES)
    (row,) = population.dicts("silver_crm_opportunities", where="opportunity_id = 43")
    assert row["status"] == "lost" and row["active"] is False
    (company,) = population.dicts("dim_crm_customer", where="customer_id = 9")
    assert company["active"] is False


def test_us2_4_recent_write_protected(population):
    population.add_lead(46, write_date=shift(S1_T, -5))  # created 5 min before the snapshot started
    population.add_lead(42, write_date=shift(S1_T, -5), extracted_at=LATE, won_status="won")  # changed 5 min before
    lead, partner = snapshot_both(population, S1_T, lacking_leads=[42, 46, 1000])
    st = assert_run_state(population, {lead: "applied", partner: "applied"}, (LEADS | {46}) - {1000})
    assert st[lead]["missing_count"] == 1  # only 1000, written long before


def test_superseded_older_snapshot(population):
    s1, p1 = snapshot_both(population, S1_T)
    s2, p2 = snapshot_both(population, S2_T, lacking_leads=[42])
    assert_run_state(population, {s1: "superseded", p1: "superseded", s2: "applied", p2: "applied"},
                     LEADS - {42}, COMPANIES, {42: (s2, True)})


def test_fr014_later_snapshot_protects(population):
    s1 = population.add_snapshot(LEAD, S1_T, LEADS - {42})
    check_state(population, {s1: "applied"}, LEADS - {42})
    # a later complete snapshot that lists 42 protects it, even though that snapshot is held back
    s2 = population.add_snapshot(LEAD, S2_T, LEADS - TWENTY_PERCENT)
    assert_run_state(population, {s1: "applied", s2: "held_back"}, LEADS)


def test_edge_duplicate_upload_identical(population):
    once = Pipeline()
    load_population(once)
    once.add_snapshot(LEAD, S1_T, LEADS - {42})
    once.run()
    population.add_snapshot(LEAD, S1_T, LEADS - {42})
    population.add_snapshot(LEAD, S1_T, LEADS - {42}, uploaded_at=shift(S1_T, 600), source_file="/v/again.jsonl")
    population.run()
    assert full_state(population) == full_state(once)
    once.close()


def test_edge_identical_duplicate_rows_in_one_file(population):
    """Identical copies of rows (the end row included) in one file are one distinct row: still complete."""
    sid = population.add_snapshot(LEAD, S1_T, LEADS - {42})
    population.con.execute("INSERT INTO bronze_odoo_ids SELECT * FROM bronze_odoo_ids "
                           "WHERE row_type = 'end' OR id IN (41, 43)")
    check_state(population, {sid: "applied"}, LEADS - {42}, None, {42: (sid, True)})


# --- User Story 2: threshold, sticky hold, approval (T023) ----------------------------------------------


def test_us2_5_over_threshold_held_back(population):
    s1, p1 = snapshot_both(population, S1_T)
    s2, p2 = snapshot_both(population, S2_T, lacking_leads=TWENTY_PERCENT)
    st = assert_run_state(population, {s1: "applied", p1: "superseded", s2: "held_back", p2: "applied"},
                          LEADS, COMPANIES, {})
    row = st[s2]
    assert row["threshold_basis"] == "previous_snapshot" and row["predecessor_snapshot_id"] == s1
    assert (row["threshold_count"], row["threshold_base"]) == (21, 105)
    assert row["exceeds_threshold"] is True and row["held_by_snapshot_id"] == s2
    assert row["reason"] == f"dropped 21 of 105 ids listed by {s1} (20.0%) > 10%"
    assert held_back_rows(population) == [s2]


def test_us2_5_empty_snapshot_held_back(population):
    s1 = population.add_snapshot(LEAD, S1_T, [])
    st = check_state(population, {s1: "held_back"}, LEADS)
    assert st[s1]["reason"] == "empty snapshot"
    assert decisions(st) == {s1: ("held_back", 1, None, "lakehouse_first", 105, 0, True, False, s1)}
    population.add_approval(s1)  # release it, then check the k >= 2 case
    s2 = population.add_snapshot(LEAD, S2_T, LEADS)
    s3 = population.add_snapshot(LEAD, S3_T, [])
    st = assert_run_state(population, {s1: "superseded", s2: "applied", s3: "held_back"}, LEADS)
    assert st[s3]["reason"] == "empty snapshot" and st[s3]["threshold_count"] == 105
    assert decisions(st) == {
        s1: ("superseded", 1, None, "lakehouse_first", 105, 0, True, True, None),
        s2: ("applied", 2, s1, "previous_snapshot", 0, 0, False, False, None),
        s3: ("held_back", 3, s2, "previous_snapshot", 105, 105, True, False, s3),
    }


def test_us2_5_empty_snapshot_without_records_applied():
    """No evidence that the model has records (plan interpretation I5): an empty snapshot is applied."""
    p = Pipeline()
    s1 = p.add_snapshot(PARTNER, S1_T, [])
    p.run()
    assert p.statuses() == {s1: "applied"}
    p.close()


def test_sticky_hold_two_bad_snapshots(population):
    s1 = population.add_snapshot(LEAD, S1_T, LEADS)
    s2 = population.add_snapshot(LEAD, S2_T, LEADS - TWENTY_PERCENT)
    s3 = population.add_snapshot(LEAD, S3_T, LEADS - TWENTY_PERCENT)
    st = assert_run_state(population, {s1: "applied", s2: "held_back", s3: "held_back"}, LEADS, None, {})
    assert st[s3]["exceeds_threshold"] is False and st[s3]["threshold_count"] == 0
    assert st[s3]["held_by_snapshot_id"] == s2 and st[s3]["reason"] == f"follows held-back {s2}"
    assert sorted(held_back_rows(population)) == sorted([s2, s3])
    assert decisions(st) == {
        s1: ("applied", 1, None, "lakehouse_first", 0, 105, False, False, None),
        s2: ("held_back", 2, s1, "previous_snapshot", 21, 105, True, False, s2),
        s3: ("held_back", 3, s2, "previous_snapshot", 0, 84, False, False, s2),
    }


def test_us2_6_approval_applies(population):
    s1 = population.add_snapshot(LEAD, S1_T, LEADS)
    s2 = population.add_snapshot(LEAD, S2_T, LEADS - TWENTY_PERCENT)
    incomplete = population.add_snapshot(LEAD, S3_T, LEADS, drop_end_row=True)
    late = population.add_snapshot(LEAD, "2026-12-14 06:00:00", LEADS, uploaded_at=shift(S2_T, 60))
    for sid, model in ((s1, LEAD), ("crm_lead_ids_20260101T000000Z", LEAD), (incomplete, LEAD), (late, LEAD),
                       (s2, PARTNER)):
        population.add_approval(sid, model=model)
    expected = {s1: "applied", s2: "held_back", incomplete: "incomplete_ignored", late: "out_of_order_ignored"}
    st = check_state(population, expected, LEADS, None, {})
    assert not st[incomplete]["is_approved"] and not st[late]["is_approved"] and not st[s2]["is_approved"]
    assert decisions({k: st[k] for k in (s1, s2)}) == {
        s1: ("applied", 1, None, "lakehouse_first", 0, 105, False, True, None),
        s2: ("held_back", 2, s1, "previous_snapshot", 21, 105, True, False, s2),
    }
    population.add_approval(s2)
    expected.update({s1: "superseded", s2: "applied"})
    st = assert_run_state(population, expected, LEADS - TWENTY_PERCENT, None, {i: (s2, True) for i in TWENTY_PERCENT})
    assert st[s2]["is_approved"] and st[s2]["reason"].startswith("approved: dropped 21 of 105")
    assert decisions({k: st[k] for k in (s1, s2)}) == {
        s1: ("superseded", 1, None, "lakehouse_first", 0, 105, False, True, None),
        s2: ("applied", 2, s1, "previous_snapshot", 21, 105, True, True, None),
    }


def test_edge_one_of_n_applied(pipeline):
    pipeline.add_leads(range(1, 701))
    s1 = pipeline.add_snapshot(LEAD, S1_T, range(2, 701))  # first snapshot lacks 1 of the 700 fixture ids
    st = check_state(pipeline, {s1: "applied"}, range(2, 701))
    assert (st[s1]["threshold_basis"], st[s1]["threshold_count"], st[s1]["threshold_base"]) == (
        "lakehouse_first", 1, 699)
    s2 = pipeline.add_snapshot(LEAD, S2_T, range(3, 701))  # drops 1 of the 699 S1 listed
    assert_run_state(pipeline, {s1: "superseded", s2: "applied"}, range(3, 701))


# --- Frozen threshold verdict F-1 to F-4 (T024) ----------------------------------------------------------

ALL_700 = range(1, 701)


def f1_setup(p):
    """S1 lists 700 leads (applied); S2 lists 628: drops 72 of S1's 700 (10.3%)."""
    p.add_leads(ALL_700)
    s1 = p.add_snapshot(LEAD, S1_T, ALL_700)
    s2 = p.add_snapshot(LEAD, S2_T, range(73, 701))
    return s1, s2


def f2_setup(p):
    """No earlier snapshot; 772 old leads; S1 lists 700 of them (72 absent: 10.3% of 700)."""
    p.add_leads(range(1, 773))
    return p.add_snapshot(LEAD, S1_T, range(73, 773))


def test_f1_frozen_previous_snapshot_basis(pipeline):
    s1, s2 = f1_setup(pipeline)
    frozen = None
    for step, silver in ((0, ALL_700), (1, range(1, 726)), (2, range(1, 751))):
        if step == 1:  # lakehouse 725: 25 new leads written after S2 started
            pipeline.add_leads(range(701, 726), write_date=shift(S2_T, 60))
        if step == 2:  # 25 more written more than 10 min before S2 started
            pipeline.add_leads(range(726, 751), write_date=shift(S2_T, -60))
        st = assert_run_state(pipeline, {s1: "applied", s2: "held_back"}, silver, None, {}, rerun=step == 2)
        assert (st[s2]["threshold_count"], st[s2]["threshold_base"], st[s2]["threshold_basis"]) == (
            72, 700, "previous_snapshot")
        frozen = frozen or threshold(st[s2])
        assert threshold(st[s2]) == frozen


def test_f2_frozen_first_snapshot_basis(pipeline):
    s1 = f2_setup(pipeline)
    counts = []
    for step, silver in ((0, range(1, 773)), (1, range(1, 798)), (2, range(1, 823))):
        if step == 1:  # written after S1 started
            pipeline.add_leads(range(773, 798), write_date=shift(S1_T, 60))
        if step == 2:  # late arrivals written long before S1 started, absent from S1
            pipeline.add_leads(range(798, 823), extracted_at=LATE)
        st = assert_run_state(pipeline, {s1: "held_back"}, silver, None, {}, rerun=step == 2)
        assert st[s1]["threshold_base"] == 700 and st[s1]["threshold_basis"] == "lakehouse_first"
        counts.append(st[s1]["threshold_count"])
        assert decisions(st) == {s1: ("held_back", 1, None, "lakehouse_first", counts[-1], 700, True, False, s1)}
    assert counts == [72, 72, 97]


def _held_setup(p, setup):
    if setup == "f1":
        s1, held = f1_setup(p)
        return held, {s1: "applied", held: "held_back"}, S2_T
    held = f2_setup(p)
    return held, {held: "held_back"}, S1_T


@pytest.mark.parametrize("setup", ["f1", "f2"])
def test_f3_edits_after_hold(pipeline, setup):
    held, expected, started = _held_setup(pipeline, setup)
    before = check_state(pipeline, expected)[held]
    assert before["missing_count"] == 72
    # 40 of the 72 missing records and 100 unrelated leads are edited in Odoo after the snapshot started
    pipeline.add_leads(list(range(1, 41)) + list(range(101, 201)), write_date=shift(started, 120), extracted_at=LATE)
    after = assert_run_state(pipeline, expected, pipeline.ids("crm_lead_latest", "id"), None, {})[held]
    assert threshold(after) == threshold(before)
    assert after["missing_count"] == 32  # FR-014 protection, informational only


@pytest.mark.parametrize("setup", ["f1", "f2"])
def test_f4_late_record_versions(pipeline, setup):
    held, expected, _ = _held_setup(pipeline, setup)
    before = check_state(pipeline, expected)[held]
    # older versions of 30 of the 72 records, as if from a late-uploaded extract file
    pipeline.add_leads(range(1, 31), write_date="2026-11-01 00:00:00", extracted_at=LATE)
    after = assert_run_state(pipeline, expected, pipeline.ids("crm_lead_latest", "id"), None, {})[held]
    assert threshold(after) == threshold(before)
    assert after["threshold_count"] == 72


# --- Frozen threshold verdict F-5 to F-10 (T025, with the audit assertions of T036) -----------------------


def test_f5_first_snapshot_fail_safe(pipeline):
    pipeline.add_leads(range(1, 751))
    s1 = pipeline.add_snapshot(LEAD, S1_T, range(51, 751))  # lacks 50 of the 700 it lists: 7.1%
    st = check_state(pipeline, {s1: "applied"}, range(51, 751), None, {i: (s1, True) for i in range(1, 51)})
    assert st[s1]["threshold_count"] == 50
    assert decisions(st) == {s1: ("applied", 1, None, "lakehouse_first", 50, 700, False, False, None)}
    detected = {k: r["detected_at"] for k, r in audit(pipeline).items()}
    assert set(detected.values()) == {ts(S1_T)}
    # 30 leads written long before S1 started, that S1 lacks, arrive late
    pipeline.add_leads(range(751, 781), extracted_at=LATE)
    st = check_state(pipeline, {s1: "held_back"}, range(1, 781), None, {})
    assert (st[s1]["threshold_count"], st[s1]["threshold_base"], st[s1]["threshold_basis"]) == (
        80, 700, "lakehouse_first")
    assert st[s1]["reason"] == "first snapshot: lacks 80 judged lakehouse records, 700 listed (11.4%) > 10%"
    assert held_back_rows(pipeline) == [s1]
    assert decisions(st) == {s1: ("held_back", 1, None, "lakehouse_first", 80, 700, True, False, s1)}
    pipeline.add_approval(s1)
    removed = list(range(1, 51)) + list(range(751, 781))
    st = assert_run_state(pipeline, {s1: "applied"}, range(51, 751), None, {i: (s1, True) for i in removed})
    assert decisions(st) == {s1: ("applied", 1, None, "lakehouse_first", 80, 700, True, True, None)}
    after = {k: r["detected_at"] for k, r in audit(pipeline).items()}
    assert all(after[k] == v for k, v in detected.items())  # the 50 earlier rows are back with their detected_at


def test_f6_late_snapshot_file_out_of_order(pipeline):
    s1, s2 = f1_setup(pipeline)
    s1b_t = "2026-12-14 06:00:00"
    # S1b: complete, started between S1 and S2, lacks 70 of the 72, uploaded after S2
    s1b = pipeline.add_snapshot(LEAD, s1b_t, range(71, 701), uploaded_at=shift(S2_T, 60))
    st = assert_run_state(pipeline, {s1: "applied", s1b: "out_of_order_ignored", s2: "held_back"}, ALL_700, None, {})
    assert st[s2]["predecessor_snapshot_id"] == s1 and st[s2]["threshold_count"] == 72
    assert st[s1b]["is_out_of_order"] and st[s1b]["reason"] == f"uploaded after newer {s2}"
    assert st[s1b]["seq"] is None

    # control: the same S1b uploaded before S2 is part of the ordered history, and would release S2
    control = Pipeline()
    c1, c2 = f1_setup(control)
    c1b = control.add_snapshot(LEAD, s1b_t, range(71, 701), uploaded_at=shift(s1b_t, 1))
    st = assert_run_state(control, {c1: "superseded", c1b: "superseded", c2: "applied"}, range(73, 701))
    assert (st[c1b]["threshold_count"], st[c1b]["threshold_base"], st[c1b]["exceeds_threshold"]) == (70, 700, False)
    assert (st[c2]["threshold_count"], st[c2]["threshold_base"], st[c2]["predecessor_snapshot_id"]) == (2, 630, c1b)
    control.close()


def test_f7_duplicate_snapshot_file(pipeline):
    s1, s2 = f1_setup(pipeline)
    before = check_state(pipeline, {s1: "applied", s2: "held_back"})
    pipeline.add_snapshot(LEAD, S2_T, range(73, 701), uploaded_at=shift(S2_T, 300), source_file="/v/copy.jsonl")
    after = assert_run_state(pipeline, {s1: "applied", s2: "held_back"}, ALL_700, None, {})
    assert after == before
    assert after[s2]["uploaded_at"] == ts(shift(S2_T, 1))


def test_f8_settings_change(pipeline):
    s1, s2 = f1_setup(pipeline)
    pipeline.add_settings_row("2026-12-17 12:00:00", 0.20, 10)  # after S2 started
    st = check_state(pipeline, {s1: "applied", s2: "held_back"}, ALL_700)
    assert st[s2]["max_removal_share"] == Decimal("0.1")
    s3 = pipeline.add_snapshot(LEAD, S3_T, range(167, 701))  # drops 94 of S2's 628: 15%
    st = assert_run_state(pipeline, {s1: "applied", s2: "held_back", s3: "held_back"}, ALL_700, None, {})
    assert st[s3]["max_removal_share"] == Decimal("0.2")
    assert st[s3]["settings_effective_from"] == ts("2026-12-17 12:00:00")
    assert (st[s3]["threshold_count"], st[s3]["exceeds_threshold"], st[s3]["held_by_snapshot_id"]) == (94, False, s2)


def test_f9_explicit_approval(pipeline):
    s1, s2 = f1_setup(pipeline)
    pipeline.add_leads([71, 72], write_date=shift(S2_T, 30), extracted_at=LATE)  # edited after S2 started
    s1_row = ("applied", 1, None, "lakehouse_first", 0, 700, False, False, None)
    st = check_state(pipeline, {s1: "applied", s2: "held_back"}, ALL_700, None, {})
    assert decisions(st) == {s1: s1_row, s2: ("held_back", 2, s1, "previous_snapshot", 72, 700, True, False, s2)}
    pipeline.add_approval(s2)
    audit_rows = {i: (s2, True) for i in range(1, 71)}  # 71 and 72 are protected by FR-014
    st = check_state(pipeline, {s1: "superseded", s2: "applied"}, range(71, 701), None, audit_rows)
    s1_row = ("superseded", *s1_row[1:])
    s2_row = ("applied", 2, s1, "previous_snapshot", 72, 700, True, True, None)
    assert decisions(st) == {s1: s1_row, s2: s2_row}
    assert {r["detected_at"] for r in audit(pipeline).values()} == {ts(S2_T)}

    s3 = pipeline.add_snapshot(LEAD, S3_T, range(104, 701))  # drops 31 of S2's 628: 4.9%
    audit_rows.update({i: (s3, True) for i in range(71, 104)})
    st = check_state(pipeline, {s1: "superseded", s2: "superseded", s3: "applied"}, range(104, 701), None,
                     audit_rows)
    s2_row = ("superseded", *s2_row[1:])
    s3_row = ("applied", 3, s2, "previous_snapshot", 31, 628, False, False, None)
    assert decisions(st) == {s1: s1_row, s2: s2_row, s3: s3_row}

    s4 = pipeline.add_snapshot(LEAD, S4_T, range(176, 701))  # drops 72 of S3's 597: 12.1%
    expected = {s1: "superseded", s2: "superseded", s3: "applied", s4: "held_back"}
    st = check_state(pipeline, expected, range(104, 701), None, audit_rows)
    s4_row = ("held_back", 4, s3, "previous_snapshot", 72, 597, True, False, s4)
    assert decisions(st) == {s1: s1_row, s2: s2_row, s3: s3_row, s4: s4_row}
    frozen = threshold(st[s4])
    # approvals naming S1 (never held), an unknown id, an incomplete or an out-of-order snapshot change nothing
    incomplete = pipeline.add_snapshot(LEAD, "2027-01-02 06:00:00", range(176, 701), drop_end_row=True)
    late = pipeline.add_snapshot(LEAD, "2026-12-20 06:00:00", range(104, 701), uploaded_at=shift(S4_T, 60))
    for sid in (s1, "crm_lead_ids_20260101T000000Z", incomplete, late):
        pipeline.add_approval(sid)
    expected.update({incomplete: "incomplete_ignored", late: "out_of_order_ignored"})
    st = check_state(pipeline, expected, range(104, 701), None, audit_rows)
    assert threshold(st[s4]) == frozen
    ignored = (None, None, None, None, None, None, False, None)
    s1_row = ("superseded", 1, None, "lakehouse_first", 0, 700, False, False, None)  # its approval came after S2's
    assert decisions(st) == {s1: s1_row, s2: s2_row, s3: s3_row, s4: s4_row,
                             incomplete: ("incomplete_ignored", *ignored), late: ("out_of_order_ignored", *ignored)}
    pipeline.add_approval(s4)
    expected.update({s3: "superseded", s4: "applied"})
    audit_rows.update({i: (s4, True) for i in range(104, 176)})
    st = assert_run_state(pipeline, expected, range(176, 701), None, audit_rows)
    assert decisions(st) == {s1: s1_row, s2: s2_row, s3: ("superseded", *s3_row[1:]),
                             s4: ("applied", 4, s3, "previous_snapshot", 72, 597, True, True, None),
                             incomplete: ("incomplete_ignored", *ignored), late: ("out_of_order_ignored", *ignored)}
    assert audit(pipeline)[(LEAD, 1)]["detected_at"] == ts(S2_T)
    assert audit(pipeline)[(LEAD, 1)]["detection_date"] == date(2026, 12, 17)


def test_f10_approval_bypasses_earlier_hold(pipeline):
    s1, s2 = f1_setup(pipeline)
    s3 = pipeline.add_snapshot(LEAD, S3_T, range(78, 701))  # drops 5 of S2's 628: held only by the sticky hold
    st = check_state(pipeline, {s1: "applied", s2: "held_back", s3: "held_back"}, ALL_700, None, {})
    assert decisions(st) == {
        s1: ("applied", 1, None, "lakehouse_first", 0, 700, False, False, None),
        s2: ("held_back", 2, s1, "previous_snapshot", 72, 700, True, False, s2),
        s3: ("held_back", 3, s2, "previous_snapshot", 5, 628, False, False, s2),
    }
    pipeline.add_approval(s3, approved_at="2026-12-24 09:15:00")
    bypassed = {
        s1: ("superseded", 1, None, "lakehouse_first", 0, 700, False, False, None),
        s2: ("bypassed", 2, s1, "previous_snapshot", 72, 700, True, False, s2),
        s3: ("applied", 3, s2, "previous_snapshot", 5, 628, False, True, None),
    }
    audit_rows = {i: (s3, True) for i in range(1, 78)}
    st = check_state(pipeline, {s1: "superseded", s2: "bypassed", s3: "applied"}, range(78, 701), None, audit_rows)
    assert decisions(st) == bypassed
    assert st[s2]["reason"] == f"dropped 72 of 700 ids listed by {s1} (10.3%) > 10%; bypassed by a later approval"
    assert not any(r["detected_by_snapshot_id"] == s2 for r in audit(pipeline).values())
    assert held_back_rows(pipeline) == []
    dates = {k: (r["detected_at"], r["detection_date"]) for k, r in audit(pipeline).items()}
    assert set(dates.values()) == {(ts(S3_T), date(2026, 12, 24))}

    # FR-020, plan I3: approving the already bypassed S2 afterwards changes neither its decision nor any date
    pipeline.add_approval(s2, approved_at="2026-12-26 10:00:00")
    st = assert_run_state(pipeline, {s1: "superseded", s2: "bypassed", s3: "applied"}, range(78, 701), None,
                          audit_rows)
    assert decisions(st) == bypassed
    assert st[s2]["reason"] == (f"dropped 72 of 700 ids listed by {s1} (10.3%) > 10%; bypassed by a later approval"
                                f"; its own approval came later and has no effect")
    assert {k: (r["detected_at"], r["detection_date"]) for k, r in audit(pipeline).items()} == dates
    assert held_back_rows(pipeline) == []


def test_f10_approvals_in_snapshot_order(pipeline):
    """Control for the test above: S2 approved before S3 is applied in turn, so S2 dates its own removals."""
    s1, s2 = f1_setup(pipeline)
    s3 = pipeline.add_snapshot(LEAD, S3_T, range(78, 701))
    pipeline.add_approval(s2, approved_at="2026-12-18 09:00:00")
    pipeline.add_approval(s3, approved_at="2026-12-24 09:15:00")
    st = check_state(pipeline, {s1: "superseded", s2: "superseded", s3: "applied"}, range(78, 701), None,
                     {**{i: (s2, True) for i in range(1, 73)}, **{i: (s3, True) for i in range(73, 78)}})
    assert decisions(st) == {
        s1: ("superseded", 1, None, "lakehouse_first", 0, 700, False, False, None),
        s2: ("superseded", 2, s1, "previous_snapshot", 72, 700, True, True, None),
        s3: ("applied", 3, s2, "previous_snapshot", 5, 628, False, True, None),
    }
    assert {r["detection_date"] for k, r in audit(pipeline).items() if k[1] < 73} == {date(2026, 12, 17)}
    assert {r["detection_date"] for k, r in audit(pipeline).items() if k[1] >= 73} == {date(2026, 12, 24)}


def test_f10_approval_with_invalid_time_has_no_effect(pipeline):
    """An approval whose approved_at is not YYYY-MM-DD HH:MM:SS cannot be ordered, so it releases nothing."""
    s1, s2 = f1_setup(pipeline)
    pipeline.add_approval(s2, approved_at="2026-12-18")
    st = check_state(pipeline, {s1: "applied", s2: "held_back"}, ALL_700, None, {})
    assert st[s2]["is_approved"] is False


def f10_bypassed_decisions(s1, s2, s3):
    """S3's approval bypassed S2: S2 keeps its hold fields and removes nothing; S3 dates every removal."""
    return {
        s1: ("superseded", 1, None, "lakehouse_first", 0, 700, False, False, None),
        s2: ("bypassed", 2, s1, "previous_snapshot", 72, 700, True, False, s2),
        s3: ("applied", 3, s2, "previous_snapshot", 5, 628, False, True, None),
    }


def f10_in_turn_decisions(s1, s2, s3, s3_approved):
    """S2's approval came first: S2 is applied in turn and dates its 72 removals; S3 applies the other 5."""
    return {
        s1: ("superseded", 1, None, "lakehouse_first", 0, 700, False, False, None),
        s2: ("superseded", 2, s1, "previous_snapshot", 72, 700, True, True, None),
        s3: ("applied", 3, s2, "previous_snapshot", 5, 628, False, s3_approved, None),
    }


TIE = "2026-12-26 10:00:00"


@pytest.mark.parametrize("arrival", ["later_snapshot_first", "earlier_snapshot_first"])
def test_f10_tied_approval_times_follow_upload_order(pipeline, arrival):
    """Codex round-2 blocking 2: approvals of S2 and S3 with the same approved_at (the CLI records whole seconds),
    each followed by a refresh. Tie rule (data-model §4.5): equal approved_at are ordered by the upload time of the
    approval file, so whichever arrived first keeps the decision the refresh after it showed, in both arrival
    orders, and no detection date moves (FR-020, plan I3)."""
    s1, s2 = f1_setup(pipeline)
    s3 = pipeline.add_snapshot(LEAD, S3_T, range(78, 701))
    by_s3 = {i: (s3, True) for i in range(1, 78)}
    in_turn = {**{i: (s2, True) for i in range(1, 73)}, **{i: (s3, True) for i in range(73, 78)}}
    if arrival == "later_snapshot_first":  # the reviewer's case: S3 approved, refresh, then S2 in the same second
        expected, rows, final = {s1: "superseded", s2: "bypassed", s3: "applied"}, by_s3, f10_bypassed_decisions(
            s1, s2, s3)
        pipeline.add_approval(s3, approved_at=TIE, uploaded_at="2026-12-26 10:00:01")
        st = check_state(pipeline, expected, range(78, 701), None, rows)
        assert decisions(st) == final
        pipeline.add_approval(s2, approved_at=TIE, uploaded_at="2026-12-26 10:00:02")
    else:  # S2 approved and refreshed first, then S3 in the same second
        expected, rows, final = {s1: "superseded", s2: "superseded", s3: "applied"}, in_turn, f10_in_turn_decisions(
            s1, s2, s3, True)
        pipeline.add_approval(s2, approved_at=TIE, uploaded_at="2026-12-26 10:00:01")
        st = check_state(pipeline, expected, range(78, 701), None, rows)
        assert decisions(st) == f10_in_turn_decisions(s1, s2, s3, False)
        pipeline.add_approval(s3, approved_at=TIE, uploaded_at="2026-12-26 10:00:02")
    dates = {k: (r["detected_at"], r["detection_date"]) for k, r in audit(pipeline).items()}
    st = assert_run_state(pipeline, expected, range(78, 701), None, rows)
    assert decisions(st) == final
    assert {k: (r["detected_at"], r["detection_date"]) for k, r in audit(pipeline).items()} == dates
    assert held_back_rows(pipeline) == []
    if arrival == "later_snapshot_first":
        assert st[s2]["reason"] == (f"dropped 72 of 700 ids listed by {s1} (10.3%) > 10%; bypassed by a later "
                                    f"approval; its own approval came later and has no effect")
        assert set(dates.values()) == {(ts(S3_T), date(2026, 12, 24))}


def test_f10_fully_tied_approvals_later_snapshot_wins(pipeline):
    """Equal approved_at and equal upload time (both files first seen by one refresh): the later snapshot's
    approval wins, so S2 is bypassed whatever order the rows are read in."""
    s1, s2 = f1_setup(pipeline)
    s3 = pipeline.add_snapshot(LEAD, S3_T, range(78, 701))
    pipeline.add_approval(s2, approved_at=TIE, uploaded_at="2026-12-26 10:00:05")
    pipeline.add_approval(s3, approved_at=TIE, uploaded_at="2026-12-26 10:00:05")
    st = assert_run_state(pipeline, {s1: "superseded", s2: "bypassed", s3: "applied"}, range(78, 701), None,
                          {i: (s3, True) for i in range(1, 78)})
    assert decisions(st) == f10_bypassed_decisions(s1, s2, s3)


class _Volume:
    """A Unity Catalog volume stand-in for make_uploader: keeps each uploaded file's bytes and upload time by
    relative path and, like the Files API, refuses to replace an existing file when overwrite=False."""

    def __init__(self):
        self.files: dict[str, tuple[bytes, str]] = {}
        self.overwrite: list[bool] = []

    def make_uploader(self, volume, overwrite=True):
        self.overwrite.append(overwrite)

        def upload(local, rel):
            if rel in self.files and not overwrite:
                raise FileExistsError(f"{volume}/{rel} already exists")
            self.files[rel] = (Path(local).read_bytes(), shift("2026-12-24 00:00:00", len(self.overwrite)))
        return upload


def test_f10_replay_from_surviving_approval_files(tmp_path, monkeypatch):
    """Codex round-2 blocking 1: rebuild the approvals table from the files left in the volume after the CLI
    approved S3 (Dec 24), then S2 (Dec 26), then S3 again (Dec 27) from the same and from another --out folder.
    The repeat must not replace S3's first approval, or a full refresh would order S2's approval first, turn S2
    superseded and move the detections from Dec 24 back to Dec 17."""
    import odoo_extract

    volume = _Volume()
    monkeypatch.setattr(odoo_extract, "make_uploader", volume.make_uploader)
    clock = {}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"].replace(tzinfo=tz)
    monkeypatch.setattr(odoo_extract, "datetime", Clock)
    s2, s3 = "crm_lead_ids_20261217T060000Z", "crm_lead_ids_20261224T060000Z"

    def approve(sid, when, out):
        clock["now"] = datetime.strptime(when, "%Y-%m-%d %H:%M:%S")
        args = Namespace(approve_snapshot=sid, reason="r", out=tmp_path / out, volume="/V")
        return odoo_extract.run_approve(args)

    assert approve(s3, "2026-12-24 09:15:00", "a") == 0
    assert approve(s2, "2026-12-26 10:00:00", "a") == 0
    assert approve(s3, "2026-12-27 08:00:00", "a") == 1  # a repeat approval fails; the first one stays
    assert approve(s3, "2026-12-27 08:00:00", "b") == 1
    assert volume.overwrite == [False] * 4

    replay = Pipeline()  # a full refresh: only the surviving volume files feed the approvals table
    f1_setup(replay)
    replay.add_snapshot(LEAD, S3_T, range(78, 701))
    for rel, (data, uploaded_at) in sorted(volume.files.items()):
        for line in data.decode("utf-8").splitlines():
            row = json.loads(line)
            replay.add_approval(row["snapshot_id"], row["model"], row["approved_at"], row["approved_by"],
                                row["reason"], f"/Volumes/x/{rel}", uploaded_at)
    s1 = "crm_lead_ids_20261210T060000Z"
    st = assert_run_state(replay, {s1: "superseded", s2: "bypassed", s3: "applied"}, range(78, 701), None,
                          {i: (s3, True) for i in range(1, 78)})
    assert decisions(st) == f10_bypassed_decisions(s1, s2, s3)
    assert {r["detection_date"] for r in audit(replay).values()} == {date(2026, 12, 24)}
    replay.close()


def test_f7b_truncated_first_copy(pipeline):
    """Plan-review warning 1: a truncated first copy must not give S2 an early upload time."""
    def setup(p, with_s2):
        p.add_leads(ALL_700)
        s1 = p.add_snapshot(LEAD, S1_T, ALL_700, uploaded_at=shift(S1_T, 1))
        if with_s2:  # t1: a truncated copy of S2 (no end row)
            p.add_snapshot(LEAD, S2_T, range(73, 400), uploaded_at=shift(S2_T, 1), drop_end_row=True,
                           source_file="/v/s2_truncated.jsonl", override={"expected_count": 628, "actual_count": 628})
        s3 = p.add_snapshot(LEAD, S3_T, ALL_700, uploaded_at=shift(S3_T, 1))  # t2
        if with_s2:  # t3: the full copy of S2 under another name
            p.add_snapshot(LEAD, S2_T, range(73, 701), uploaded_at=shift(S3_T, 60), source_file="/v/s2_full.jsonl")
        return s1, s3

    s1, s3 = setup(pipeline, True)
    s2 = "crm_lead_ids_20261217T060000Z"
    st = assert_run_state(pipeline, {s1: "superseded", s2: "out_of_order_ignored", s3: "applied"}, ALL_700, None, {})
    assert st[s2]["uploaded_at"] == ts(shift(S3_T, 60))
    assert st[s3]["predecessor_snapshot_id"] == s1
    without = Pipeline()
    w1, w3 = setup(without, False)
    without.run()
    assert without.statuses() == {w1: "superseded", w3: "applied"}
    assert threshold(without.status()[w3]) == threshold(st[s3])
    without.close()


def test_f8b_backdated_settings_row_documented(pipeline):
    """Pins a documented limitation (contracts/pipeline-tables.md, README; research R16).

    The guarantee "settings changes never release a hold" holds only if every new settings row has an
    effective_from later than its deployment. A backdated row re-judges snapshots that started after it:
    here S2, held at 10.3% with the default row, is released by a row effective before it started. A future
    safeguard that changes this outcome must update the contract, the README and this test together.
    """
    s1, s2 = f1_setup(pipeline)
    check_state(pipeline, {s1: "applied", s2: "held_back"})
    pipeline.add_settings_row("2026-12-15 00:00:00", 0.20, 10)  # breaks the R16 operator rule
    st = assert_run_state(pipeline, {s1: "superseded", s2: "applied"}, range(73, 701))
    assert st[s2]["max_removal_share"] == Decimal("0.2") and st[s2]["threshold_count"] == 72


# --- User Story 3: audit trail (T033, T034) ---------------------------------------------------------------

AUDIT_COLUMNS = ["model", "record_id", "record_name", "expected_revenue", "status", "last_odoo_write_date",
                 "detected_at", "detection_date", "detected_by_snapshot_id", "is_deleted", "restored_at",
                 "restored_by_snapshot_id", "removal_reason"]


def test_us3_1_audit_rows(population):
    lead, partner = snapshot_both(population, S1_T, lacking_leads=[42], lacking_companies=[7])
    assert_run_state(population, {lead: "applied", partner: "applied"}, LEADS - {42}, COMPANIES - {7})
    rows = population.dicts("deleted_crm_records")
    assert list(rows[0]) == AUDIT_COLUMNS
    statement = population.statement("deleted_crm_records")
    assert statement.columns == AUDIT_COLUMNS
    assert statement.comment.startswith("Odoo opportunities and companies removed")
    by_key = audit(population)
    assert set(by_key) == {(LEAD, 42), (PARTNER, 7)}
    common = {"last_odoo_write_date": datetime(2026, 12, 1, 10, 0), "detected_at": ts(S1_T),
              "detection_date": date(2026, 12, 10), "is_deleted": True, "restored_at": None,
              "restored_by_snapshot_id": None}
    assert by_key[(LEAD, 42)] == {
        "model": LEAD, "record_id": 42, "record_name": "Opportunity 42", "expected_revenue": 5000.0, "status": "won",
        "detected_by_snapshot_id": lead, "removal_reason": "deleted", **common}
    assert by_key[(PARTNER, 7)] == {
        "model": PARTNER, "record_id": 7, "record_name": "Acme Foods", "expected_revenue": None, "status": None,
        "detected_by_snapshot_id": partner, "removal_reason": "deleted_or_left_scope", **common}


def test_us3_2_detection_date_stable(population):
    s1 = population.add_snapshot(LEAD, S1_T, LEADS - {42})
    check_state(population, {s1: "applied"}, LEADS - {42}, None, {42: (s1, True)})
    s2 = population.add_snapshot(LEAD, S2_T, LEADS - {42})
    assert_run_state(population, {s1: "superseded", s2: "applied"}, LEADS - {42}, None, {42: (s1, True)})
    assert audit(population)[(LEAD, 42)]["detected_at"] == ts(S1_T)


def test_us3_3_restored(population):
    s1 = population.add_snapshot(LEAD, S1_T, LEADS - {42})
    check_state(population, {s1: "applied"}, LEADS - {42})
    s2 = population.add_snapshot(LEAD, S2_T, LEADS)
    assert_run_state(population, {s1: "superseded", s2: "applied"}, LEADS, None, {42: (s1, False)})
    row = audit(population)[(LEAD, 42)]
    assert row["restored_at"] == ts(S2_T) and row["restored_by_snapshot_id"] == s2
    (opp,) = population.dicts("silver_crm_opportunities", where="opportunity_id = 42")
    assert opp["status"] == "won" and opp["expected_revenue"] == 5000.0  # its latest version


def test_a1_audit_stability(population):
    p = population
    expected = {}
    s1 = None

    def check(rerun=False):
        assert_run_state(p, expected, rerun=rerun)
        (row,) = [r for k, r in audit(p).items() if k == (LEAD, 42)]
        assert (row["detected_at"], row["detection_date"], row["detected_by_snapshot_id"], row["is_deleted"]) == (
            ts(S1_T), date(2026, 12, 10), s1, True)
        assert 42 not in silver_ids(p)

    s1 = p.add_snapshot(LEAD, S1_T, LEADS - {42})
    expected[s1] = "applied"
    check()
    check(rerun=True)  # rerun
    p.add_leads(range(3000, 3025), write_date=shift(S1_T, 60))  # 25 new leads
    check()
    p.add_leads(FILLER_LEADS, write_date=shift(S1_T, 120), extracted_at=LATE)  # 100 other leads edited
    check()
    current = (LEADS | set(range(3000, 3025))) - {42}
    s2 = p.add_snapshot(LEAD, S2_T, current)  # also lacks 42: applied
    expected.update({s1: "superseded", s2: "applied"})
    check()
    later = current - set(range(1000, 1030))
    s3 = p.add_snapshot(LEAD, S3_T, later)  # lacks 42 and drops 30 of 129: held back
    expected[s3] = "held_back"
    check()
    p.add_approval(s3)
    expected.update({s2: "superseded", s3: "applied"})
    check()
    s4 = p.add_snapshot(LEAD, S4_T, later)  # lacks 42, ingested twice
    p.add_snapshot(LEAD, S4_T, later, uploaded_at=shift(S4_T, 30), source_file="/v/s4_again.jsonl")
    expected.update({s3: "superseded", s4: "applied"})
    check()
    s2b = p.add_snapshot(LEAD, "2026-12-20 06:00:00", current, uploaded_at=shift(S4_T, 60))  # out of order
    expected[s2b] = "out_of_order_ignored"
    check(rerun=True)


def test_a2_held_or_bypassed_no_audit(population):
    s1 = population.add_snapshot(LEAD, S1_T, LEADS)
    s2 = population.add_snapshot(LEAD, S2_T, LEADS - {43} - TWENTY_PERCENT)
    st = check_state(population, {s1: "applied", s2: "held_back"}, LEADS, None, {})
    s1_row = ("applied", 1, None, "lakehouse_first", 0, 105, False, False, None)
    s2_row = ("held_back", 2, s1, "previous_snapshot", 22, 105, True, False, s2)
    assert decisions(st) == {s1: s1_row, s2: s2_row}
    s3 = population.add_snapshot(LEAD, S3_T, LEADS)
    population.add_approval(s3)
    st = assert_run_state(population, {s1: "superseded", s2: "bypassed", s3: "applied"}, LEADS, None, {})
    assert decisions(st) == {s1: ("superseded", *s1_row[1:]), s2: ("bypassed", *s2_row[1:]),
                             s3: ("applied", 3, s2, "previous_snapshot", 0, 83, False, True, None)}
    assert (LEAD, 43) not in audit(population)


def test_a3_restore_then_new_streak(population):
    s1 = population.add_snapshot(LEAD, S1_T, LEADS - {42})
    check_state(population, {s1: "applied"}, LEADS - {42}, None, {42: (s1, True)})
    s2 = population.add_snapshot(LEAD, S2_T, LEADS)
    check_state(population, {s1: "superseded", s2: "applied"}, LEADS, None, {42: (s1, False)})
    assert audit(population)[(LEAD, 42)]["restored_by_snapshot_id"] == s2
    s3 = population.add_snapshot(LEAD, S3_T, LEADS - {42})
    assert_run_state(population, {s1: "superseded", s2: "superseded", s3: "applied"}, LEADS - {42}, None,
                     {42: (s3, True)})
    row = audit(population)[(LEAD, 42)]
    assert row["detected_at"] == ts(S3_T)
    assert row["restored_at"] is None and row["restored_by_snapshot_id"] is None


def test_a4_restored_by_held_snapshot(population):
    s1 = population.add_snapshot(LEAD, S1_T, LEADS - {42})
    check_state(population, {s1: "applied"}, LEADS - {42}, None, {42: (s1, True)})
    s2 = population.add_snapshot(LEAD, S2_T, LEADS - TWENTY_PERCENT)  # lists 42, held back for other drops
    assert_run_state(population, {s1: "applied", s2: "held_back"}, LEADS, None, {42: (s1, False)})
    row = audit(population)[(LEAD, 42)]
    assert row["restored_by_snapshot_id"] == s2 and row["restored_at"] == ts(S2_T)
