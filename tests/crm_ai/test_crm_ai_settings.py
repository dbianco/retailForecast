"""F16: the settings view, the identifier derived from it and the request built from its values."""
import pytest
from stubs import StandInModel, build_crm_ai_db, duckdb_query, setup_sql

import crm_ai_lib as lib


@pytest.fixture(scope="module")
def settings():
    return lib.read_settings(duckdb_query(build_crm_ai_db()))


def pin_of(sql):
    con = build_crm_ai_db()
    query = duckdb_query(con)
    query(lib.extract_settings_block(sql))
    return lib.read_settings(query).model_pin


def test_the_view_has_one_row():
    query = duckdb_query(build_crm_ai_db())
    assert query("SELECT count(*) FROM workspace.retail_demo.crm_ai_settings") == [(1,)]


def test_the_fixed_values(settings):
    assert settings.model == "system.ai.meta-llama-3-3-70b-instruct"
    assert settings.temperature == 0.0 and settings.max_tokens == 300
    assert len(settings.model_pin) == 64


@pytest.mark.parametrize("old, new", [
    ("meta-llama-3-3-70b-instruct", "another-model"),
    ("CAST(0.0 AS DOUBLE) AS temperature", "CAST(0.5 AS DOUBLE) AS temperature"),
    ("CAST(300 AS INT)", "CAST(301 AS INT)"),
    ("Answer with exactly one word", "Reply with exactly one word"),
    ("in at most 80 words", "in at most 60 words"),
])
def test_the_pin_changes_with_every_setting(settings, old, new):
    assert setup_sql().count(old) == 1
    assert pin_of(setup_sql().replace(old, new)) != settings.model_pin


def test_the_pin_does_not_change_otherwise(settings):
    assert pin_of(setup_sql().replace("-- settings begin", "-- another comment\n-- settings begin")) == settings.model_pin


def test_the_block_is_one_statement():
    block = lib.extract_settings_block(setup_sql())
    assert block.startswith("CREATE OR REPLACE VIEW workspace.retail_demo.crm_ai_settings")
    assert ";" not in block


@pytest.mark.parametrize("marker", [lib.SETTINGS_BEGIN, lib.SETTINGS_END])
def test_a_missing_marker_raises(marker):
    with pytest.raises(ValueError):
        lib.extract_settings_block(setup_sql().replace(marker, ""))


@pytest.mark.parametrize("kind, prompt", [("sentiment", "sentiment_prompt"), ("digest", "digest_prompt")])
def test_the_request_names_the_settings(settings, kind, prompt):
    sql = lib.build_request_sql(settings, kind, "items_view")
    assert f"'{settings.model}'" in sql and lib.sql_literal(getattr(settings, prompt)) in sql
    assert "'temperature', CAST(0.0 AS DOUBLE)" in sql and "'max_tokens', 300" in sql
    assert "failOnError => false" in sql and "FROM items_view" in sql and "input_text" in sql


def test_item_text_is_never_part_of_the_request(settings):
    sql = lib.build_request_sql(settings, "sentiment", "items_view")
    assert "concat(" in sql and "input_text)" in sql


def test_literals_are_escaped():
    assert lib.sql_literal("a'b\\c") == "'a\\'b\\\\c'"


def test_a_request_without_a_pin_fails(settings):
    bare = lib.Settings(settings.model, 0.0, 300, "s", "d", "")
    with pytest.raises(ValueError):
        StandInModel()([("h", "text", "sentiment")], bare)


@pytest.mark.parametrize("response, expected", [
    ("positive", "positive"), (" Negative. ", "negative"), ('"neutral"', "neutral"),
    ("mixed", None), ("positive, I think", None), ("", None), (None, None),
])
def test_accepted_sentiment_answers(response, expected):
    assert lib.accept_answer("sentiment", response, None) == expected


@pytest.mark.parametrize("response, error, expected", [
    ("  A summary.  ", None, "A summary."), ("   ", None, None), (None, None, None), ("A summary", "boom", None),
])
def test_accepted_digest_answers(response, error, expected):
    assert lib.accept_answer("digest", response, error) == expected


def test_chunks_of_twenty():
    assert [len(c) for c in lib.chunks(list(range(45)))] == [20, 20, 5]
