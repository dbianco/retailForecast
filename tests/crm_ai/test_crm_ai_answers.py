"""The answer struct of ``ai_query(..., failOnError => false)`` has the fields ``result`` and ``errorMessage``.

The first workspace run (2026-12-24) failed every call because the notebook read a field called ``response``, which does not
exist: the tests used a stand-in model that bypassed that read, so nothing covered it.
"""

from pathlib import Path

import pytest

import crm_ai_lib as lib

SRC = Path(__file__).resolve().parents[2] / "src"


def _row(input_hash, result, error=None):
    # Same shape as a Spark Row: items by name, the struct is itself a mapping
    return {"input_hash": input_hash, "answer": {"result": result, "errorMessage": error}}


def test_unpack_answers_reads_result_and_error_message():
    rows = [_row("h1", "positive"), _row("h2", None, "rate limited")]
    assert lib.unpack_answers(rows) == [("h1", "positive", None), ("h2", None, "rate limited")]


def test_unpack_answers_does_not_accept_a_response_field():
    with pytest.raises(KeyError):
        lib.unpack_answers([{"input_hash": "h", "answer": {"response": "x", "errorMessage": None}}])


def test_the_fill_notebook_unpacks_through_the_library_and_never_reads_response():
    text = (SRC / "09b_crm_ai_fill.py").read_text(encoding="utf-8")
    assert "unpack_answers(answers)" in text
    assert '["response"]' not in text
