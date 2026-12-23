"""F16: when the fill task fails (every attempted call failed) and when it does not (FR-016)."""
import pytest

import crm_ai_lib as lib


@pytest.fixture
def busy(crm):
    crm.describe(1, "We are excited to start")
    crm.describe(101, "Asked for a price list")
    crm.health((10, "Alpha", 0, 0.0, ["Centro"]))
    return crm


def stored(crm):
    return crm.rows("SELECT (SELECT count(*) FROM gold_opportunity_sentiment_cache), "
                    "(SELECT count(*) FROM gold_weekly_at_risk_digest_cache)")[0]


def log(crm):
    return crm.rows("SELECT sentiment_calls + digest_calls, failed FROM crm_ai_run_log")


@pytest.mark.parametrize("how", ["behaviour", "broken"])
def test_the_task_fails_when_every_call_failed_after_logging(busy, how):
    if how == "behaviour":
        busy.model.behaviour.update({"": "error"})
    else:
        busy.model.broken.add("")
    with pytest.raises(RuntimeError):
        busy.fill()
    assert stored(busy) == (0, 0) and log(busy) == [(3, 3)]


def test_one_failed_item_does_not_fail_the_task(busy):
    busy.model.behaviour["price list"] = "error"
    assert busy.fill()["failed"] == 1
    assert stored(busy) == (1, 1)


def test_one_failed_chunk_does_not_fail_the_task(busy):
    busy.model.broken.add("Alpha:")  # the digest request fails as a whole, the sentiment request succeeds
    assert busy.fill()["failed"] == 1
    assert stored(busy) == (2, 0) and log(busy) == [(3, 1)]


def test_a_run_with_nothing_to_call_succeeds(busy):
    busy.fill()
    counts = busy.fill()
    assert counts["failed"] == 0 and counts["sentiment_calls"] == counts["digest_calls"] == 0


@pytest.mark.parametrize("calls, failed", [(0, 0), (3, 2)])
def test_outcome_rule(calls, failed):
    lib.check_outcome(calls, failed)


def test_outcome_rule_all_failed():
    with pytest.raises(RuntimeError):
        lib.check_outcome(3, 3)
