"""F16: the sentiment fill with the stand-in model."""
import pytest

TEXTS = {1: "We are excited to start", 101: "They are frustrated with delays", 102: "Asked for a price list"}


@pytest.fixture
def described(crm):
    for opportunity_id, text in TEXTS.items():
        crm.describe(opportunity_id, text)
    crm.health()
    return crm


def cache(crm):
    return crm.rows("SELECT opportunity_id, sentiment, region FROM gold_opportunity_sentiment_cache ORDER BY opportunity_id")


def test_no_description_no_call(crm):
    crm.health()
    counts = crm.fill()
    assert counts["sentiment_calls"] == 0 and crm.model.items == [] and cache(crm) == []


def test_one_call_per_distinct_text_and_one_row_per_opportunity(described):
    described.describe(3, TEXTS[1])
    counts = described.fill()
    assert counts["sentiment_calls"] == 3 == described.model.count("sentiment")
    assert [(r[0], r[1]) for r in cache(described)] == [(1, "positive"), (3, "positive"), (101, "negative"), (102, "neutral")]
    assert counts["failed"] == 0 and counts["reused"] == 0


def test_a_second_run_makes_no_call(described):
    described.fill()
    before = cache(described)
    counts = described.fill()
    assert counts["sentiment_calls"] == 0 and counts["reused"] == 3 and cache(described) == before


def test_one_changed_text_makes_one_call(described):
    described.fill()
    described.describe(102, "They are delighted")
    assert described.fill()["sentiment_calls"] == 1


def test_a_text_already_labelled_makes_no_call(described):
    described.fill()
    described.describe(102, TEXTS[1])
    assert described.fill()["sentiment_calls"] == 0
    assert described.rows("SELECT sentiment FROM gold_opportunity_sentiment WHERE opportunity_id = 102") == [("positive",)]


@pytest.mark.parametrize("behaviour", ["error", "empty", "mixed"])
def test_a_failed_item_stores_nothing_and_is_tried_again(described, behaviour):
    described.model.behaviour["price list"] = behaviour
    counts = described.fill()
    assert counts["failed"] == 1 and [r[0] for r in cache(described)] == [1, 101]
    described.model.behaviour.clear()
    assert described.fill()["sentiment_calls"] == 1 and len(cache(described)) == 3


def many(crm, count=25):
    ids = crm.opportunities()
    for number in range(count):
        crm.con.execute("INSERT INTO silver_crm_opportunities (opportunity_id, type, description_text) "
                        "VALUES (?, 'opportunity', ?)", [1000 + number, f"text number {number:02d}"])
        crm.con.execute("INSERT INTO gold_crm_opportunities (opportunity_id, region) VALUES (?, 'Centro')", [1000 + number])
    return ids


def test_one_failed_chunk_does_not_stop_the_others_and_resumes_without_duplicates(crm):
    crm.health()
    many(crm)
    crm.model.broken.add("text number 00")
    counts = crm.fill()
    assert counts["sentiment_calls"] == 25 and 0 < counts["failed"] <= 20
    assert len(cache(crm)) == 25 - counts["failed"]
    crm.model.broken.clear()
    again = crm.fill()
    assert again["sentiment_calls"] == counts["failed"]
    ids = [r[0] for r in cache(crm)]
    assert len(ids) == len(set(ids)) == 25


def test_a_moved_opportunity_gets_its_new_region_without_a_call(described):
    described.fill()
    described.con.execute("UPDATE gold_crm_opportunities SET region = 'Cuyo' WHERE opportunity_id = 101")
    described.con.execute("UPDATE gold_crm_opportunities SET region = NULL WHERE opportunity_id = 1")
    assert described.fill()["sentiment_calls"] == 0
    assert {r[0]: r[2] for r in cache(described)} == {1: None, 101: "Cuyo", 102: None}


def test_every_run_appends_one_log_row(described):
    described.fill()
    described.fill()
    log = described.rows("SELECT sentiment_calls, digest_calls, reused, removed, failed FROM crm_ai_run_log ORDER BY run_at")
    assert log == [(3, 0, 0, 0, 0), (0, 0, 3, 0, 0)]
