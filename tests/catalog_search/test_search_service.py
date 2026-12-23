"""F15: the rules of the search service, over fake backends."""
import logging

import pytest

from search_service import (
    EMPTY,
    EXPIRED,
    FALLBACK,
    INDEX,
    OFFLINE,
    OK,
    SYNCING,
    TOO_LONG,
    UNAVAILABLE,
    BackendExpired,
    BackendResult,
    BackendSyncing,
    banner,
    search,
)


class FakeBackend:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def query(self, text, limit):
        self.calls.append((text, limit))
        if self.error:
            raise self.error
        return self.result


def row(pid, score, name="Milk", category="Dairy", **extra):
    return {"product_id": pid, "product_name": name, "category": category, "score": score,
            "search_text": f"{name} {category}", **extra}


@pytest.mark.parametrize("query", ["", "   ", None, "\t\n"])
def test_empty_or_blank_query_asks_for_text_and_calls_no_backend(query):
    backend = FakeBackend(BackendResult([row("P1", 1)]))
    outcome = search(backend, query, INDEX)
    assert outcome.status == EMPTY and outcome.results == [] and outcome.message and backend.calls == []


def test_a_query_over_the_cap_is_rejected_without_a_backend_call():
    backend = FakeBackend(BackendResult())
    assert search(backend, "x" * 201, INDEX).status == TOO_LONG and backend.calls == []
    assert search(backend, "x" * 200, INDEX).status == OK


def test_the_query_is_stripped_before_it_is_sent():
    backend = FakeBackend(BackendResult())
    search(backend, "  leche  ", INDEX)
    assert backend.calls == [("leche", 10)]


def test_at_most_ten_results_sorted_by_descending_score_with_ties_by_product_id():
    rows = [row(f"P{i:02d}", 0.5) for i in range(14)] + [row("P99", 0.9), row("P98", 0.5)]
    outcome = search(FakeBackend(BackendResult(rows)), "milk", INDEX)
    assert outcome.status == OK and len(outcome.results) == 10
    assert outcome.results[0].product_id == "P99"
    assert [r.product_id for r in outcome.results[1:4]] == ["P00", "P01", "P02"]


def test_scores_have_three_decimals():
    outcome = search(FakeBackend(BackendResult([row("P1", 0.123456)])), "milk", INDEX)
    assert outcome.results[0].score == 0.123


def test_the_skipped_count_is_passed_through():
    assert search(FakeBackend(BackendResult([row("P1", 1)], skipped=3)), "milk", FALLBACK).skipped == 3


def test_why_lists_the_fields_that_share_words_with_the_query():
    rows = [row("P1", 1, name="Limón 1L", category="Bebidas", description="con gas")]
    result = search(FakeBackend(BackendResult(rows)), "LIMON con gas", INDEX).results[0]
    assert result.matched_fields == ("name", "description")


def test_description_is_taken_from_the_text_when_the_backend_has_no_column():
    rows = [{"product_id": "P1", "product_name": "Milk", "category": "Dairy", "score": 1, "search_text": "Milk Dairy fresh farm"}]
    assert search(FakeBackend(BackendResult(rows)), "farm", INDEX).results[0].matched_fields == ("description",)


@pytest.mark.parametrize("error, status", [
    (BackendSyncing("x"), SYNCING), (BackendExpired("x"), EXPIRED), (RuntimeError("secret detail"), UNAVAILABLE),
])
def test_errors_give_a_message_and_no_results(error, status):
    outcome = search(FakeBackend(error=error), "milk", INDEX)
    assert outcome.status == status and outcome.results == [] and outcome.message
    assert "secret detail" not in outcome.message and "milk" not in outcome.message


def test_an_earlier_result_is_not_shown_as_current():
    backend = FakeBackend(BackendResult([row("P1", 1)]))
    assert search(backend, "milk", INDEX).results
    backend.error = RuntimeError("down")
    assert search(backend, "milk", INDEX).results == []


@pytest.mark.parametrize("state, status", [("provisioning", SYNCING), ("syncing", SYNCING), ("failed", UNAVAILABLE)])
def test_an_index_that_is_not_ready_shows_its_message_and_no_ranking(state, status):
    outcome = search(FakeBackend(BackendResult([row("P1", 1)], state=state)), "milk", INDEX)
    assert outcome.status == status and outcome.results == [] and state in outcome.message.lower()


def test_queries_are_not_written_to_any_log(caplog):
    with caplog.at_level(logging.DEBUG):
        search(FakeBackend(BackendResult([row("P1", 1)])), "very private words", INDEX)
        search(FakeBackend(error=RuntimeError("boom")), "very private words", INDEX)
    assert "very private words" not in caplog.text


def test_banner_text_per_mode():
    assert banner(INDEX) == ""
    assert "a lesson about embeddings, not a Vector Search replacement" in banner(FALLBACK)
    assert "offline demo (word overlap, not semantic)" in banner(OFFLINE)
    assert "a lesson about embeddings, not a Vector Search replacement" in banner(OFFLINE)
