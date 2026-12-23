"""F16: the digest fill with the stand-in model."""
import pytest


@pytest.fixture
def risky(crm):
    crm.health((10, "Alpha", 0, 100.0, ["Centro"]), (14, "Beta", 1, 0.0, ["AMBA"]))
    return crm


def cache(crm):
    return crm.rows("SELECT region, digest, customer_names FROM gold_weekly_at_risk_digest_cache ORDER BY region")


def test_one_call_per_region_with_at_risk_customers(risky):
    counts = risky.fill()
    assert counts["digest_calls"] == 2 == risky.model.count("digest")
    assert [(r[0], r[2]) for r in cache(risky)] == [("AMBA", "Beta"), ("Centro", "Alpha")]


def test_no_at_risk_customer_no_call(crm):
    crm.health()
    assert crm.fill()["digest_calls"] == 0 and cache(crm) == []


def test_a_second_run_in_the_week_makes_no_call(risky):
    risky.fill()
    counts = risky.fill()
    assert counts["digest_calls"] == 0 and counts["reused"] == 2 and len(cache(risky)) == 2


def test_changed_rows_redo_only_that_region(risky):
    risky.fill()
    risky.con.execute("UPDATE gold_customer_health SET open_pipeline_value = 900 WHERE customer_name = 'Alpha'")
    assert risky.fill()["digest_calls"] == 1
    assert [text for _, text, kind in risky.model.items if kind == "digest"][0].startswith("Alpha:")


def test_a_new_week_gets_a_new_digest(risky):
    risky.fill()
    risky.con.execute("UPDATE gold_weekly_at_risk_digest_cache SET week_start = week_start - 7")
    assert risky.fill()["digest_calls"] == 2 and len(cache(risky)) == 4


def test_an_empty_answer_stores_nothing(risky):
    risky.model.behaviour["Alpha"] = "empty"
    counts = risky.fill()
    assert counts["failed"] == 1 and [r[0] for r in cache(risky)] == ["AMBA"]


def test_the_digest_calls_are_logged(risky):
    risky.fill()
    assert risky.rows("SELECT digest_calls, failed FROM crm_ai_run_log") == [(2, 0)]


def test_two_regions_with_the_same_rows_share_one_call(crm):
    crm.health((10, "Alpha", 0, 100.0, ["Centro", "AMBA"]))
    assert crm.fill()["digest_calls"] == 1
    assert [r[0] for r in cache(crm)] == ["AMBA", "Centro"]
