"""F16: the whole flow offline: pipeline, setup SQL and fills on fixtures (US5)."""
import pytest
from sql_harness import ACCESS_SQL, ROOT, load_access_functions

OPEN_FUNCTIONS = ROOT / "src" / "05_access_control_open.sql"


@pytest.fixture
def seeded(crm):
    crm.describe(1, "We are excited to start")
    crm.describe(101, "They are frustrated")
    crm.health((10, "Alpha", 0, 0.0, ["Centro"]))
    return crm


def test_the_second_run_makes_no_call(seeded):
    first = seeded.fill()
    assert len(seeded.model.items) == 3 == first["sentiment_calls"] + first["digest_calls"]
    second = seeded.fill()
    assert seeded.model.items == [] and second["sentiment_calls"] == second["digest_calls"] == 0


def state(crm):
    return crm.rows("SELECT (SELECT count(*) FROM gold_opportunity_sentiment_cache), (SELECT count(*) FROM crm_ai_run_log), "
                    "(SELECT model_pin FROM crm_ai_settings)")


def test_enforced_mode_outside_hq_nothing_is_removed_published_or_produced(seeded):
    seeded.fill()
    seeded.con.execute("UPDATE gold_opportunity_sentiment_cache SET model_pin = 'old'")
    load_access_functions(seeded.con, groups=("retail-region-centro",), path=ACCESS_SQL)
    before = state(seeded)
    changed = (ROOT / "src" / "09_crm_ai_setup.sql").read_text().replace("CAST(300 AS INT)", "CAST(301 AS INT)")
    with pytest.raises(PermissionError):
        seeded.fill(changed)
    assert state(seeded) == before and seeded.model.items == []


def test_open_mode_a_user_in_no_group_runs_the_whole_fill(seeded):
    load_access_functions(seeded.con, groups=(), path=OPEN_FUNCTIONS)
    assert seeded.fill()["failed"] == 0 and len(seeded.model.items) == 3


def test_with_no_fill_the_views_show_no_ai_output(seeded):
    assert {r[0] for r in seeded.rows("SELECT sentiment FROM gold_opportunity_sentiment")} == {"no label"}
    assert {r[0] for r in seeded.rows("SELECT state FROM gold_weekly_at_risk_digest")} == {"not_available", "nothing_at_risk"}
