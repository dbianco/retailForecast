"""F16: after a settings change nothing old is shown, and the next fill replaces it (US4)."""
import pytest
from stubs import setup_sql

import crm_ai_lib as lib

CACHES = ("gold_opportunity_sentiment_cache", "gold_weekly_at_risk_digest_cache")
CHANGED = setup_sql().replace("Answer with exactly one word", "Reply with exactly one word")


@pytest.fixture
def filled(crm):
    crm.describe(1, "We are excited to start")
    crm.describe(101, "Asked for a price list")
    crm.health((10, "Alpha", 0, 0.0, ["Centro"]))
    crm.fill()
    return crm


def pins(crm):
    return {r[0] for table in CACHES for r in crm.rows(f"SELECT model_pin FROM {table}")}


def publish(crm, sql):
    crm.query(lib.extract_settings_block(sql))


def test_the_views_show_nothing_old_before_any_fill(filled):
    publish(filled, CHANGED)
    assert {r[0] for r in filled.rows("SELECT sentiment FROM gold_opportunity_sentiment")} == {"no label"}
    assert "digest" not in {r[0] for r in filled.rows("SELECT state FROM gold_weekly_at_risk_digest")}


def test_the_next_fill_removes_the_old_rows_before_its_first_call(filled):
    (old,) = pins(filled)
    seen = []
    model = filled.model

    def watching(items, settings):
        seen.append(pins(filled))
        return model(items, settings)

    counts = lib.run_fill(filled.query, watching, CHANGED, emit=lambda message: None)
    assert counts["removed"] == 3 and (counts["sentiment_calls"], counts["digest_calls"]) == (2, 1)
    assert old not in seen[0] and pins(filled) == {counts["model_pin"]} != {old}


def test_a_run_interrupted_after_the_prune_finishes_without_duplicates(filled):
    filled.model.broken.add("")
    with pytest.raises(RuntimeError):
        filled.fill(CHANGED)
    assert pins(filled) == set()
    filled.model.broken.clear()
    filled.fill(CHANGED)
    filled.fill(CHANGED)
    assert [len(filled.rows(f"SELECT * FROM {table}")) for table in CACHES] == [2, 1]


def test_a_standalone_fill_publishes_the_changed_settings_first(filled):
    before = filled.rows("SELECT model_pin FROM crm_ai_settings")
    counts = filled.fill(CHANGED)
    assert filled.rows("SELECT model_pin FROM crm_ai_settings") != before and counts["removed"] == 3
