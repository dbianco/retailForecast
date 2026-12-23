"""F15: text rule in Python, offline embedder, ranking and the "why?" fields."""
import duckdb
import numpy as np
import pytest
from sql_harness import ROOT

from catalog_search_lib import BUCKETS, build_text, cosine, embed, extract_text_rule, matched_fields, rank

SQL_TEXT = extract_text_rule((ROOT / "src" / "07_catalog_documents.sql").read_text())


@pytest.mark.parametrize("row", [
    ("P1", "Cola 2.25L", "Beverages", "Cold and sweet"),
    ("P2", "Milk 1L", "Dairy", None),
    ("P3", "Milk 1L", "Dairy", ""),
    ("P4", "Milk 1L", "Dairy", "   "),
    ("P5", "  Milk 1L ", " Dairy  ", " fresh  "),
    ("P6", "Limón 1L", "Bebidas", "con gas"),
])
def test_build_text_equals_the_sql_rule(row):
    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE catalog_inputs (product_id VARCHAR, product_name VARCHAR, category VARCHAR, description VARCHAR)")
    con.execute("INSERT INTO catalog_inputs VALUES (?, ?, ?, ?)", row)
    sql_text = con.execute(f"SELECT search_text FROM ({SQL_TEXT})").fetchone()[0]
    assert build_text(row[1], row[2], row[3]) == sql_text


def test_embedder_is_deterministic_and_unit_length():
    first, second = embed("Leche entera 1L"), embed("Leche entera 1L")
    assert np.array_equal(first, second)
    assert first.shape == (BUCKETS,)
    assert np.linalg.norm(first) == pytest.approx(1.0)


def test_embedder_ignores_accents_and_case():
    assert np.array_equal(embed("Limón Gaseosa"), embed("limon gaseosa"))


def test_text_without_words_gives_the_zero_vector():
    assert not embed("  ... ").any()
    assert cosine(embed(""), embed("milk")) == 0.0


def rows(*pairs):
    return [{"product_id": pid, "embedding": embed(text)} for pid, text in pairs]


def test_cosine_order():
    catalog = rows(("P1", "Cola 2.25L Beverages"), ("P2", "Whole Milk 1L Dairy"), ("P3", "Skim Milk 1L Dairy"))
    ranked, skipped = rank(embed("milk dairy"), catalog)
    assert {r["product_id"] for r, _ in ranked[:2]} == {"P2", "P3"}
    scores = [score for _, score in ranked]
    assert scores == sorted(scores, reverse=True) and skipped == 0
    assert ranked[-1][0]["product_id"] == "P1"


def test_top_ten_and_fewer_than_ten():
    many = rows(*[(f"P{i:02d}", f"Item {i} Snacks") for i in range(25)])
    assert len(rank(embed("snacks"), many)[0]) == 10
    assert len(rank(embed("snacks"), many[:4])[0]) == 4
    assert rank(embed("snacks"), []) == ([], 0)


def test_ties_are_ordered_by_product_id():
    same = rows(("P3", "milk"), ("P1", "milk"), ("P2", "milk"))
    assert [r["product_id"] for r, _ in rank(embed("milk"), same)[0]] == ["P1", "P2", "P3"]


def test_products_with_a_null_embedding_are_skipped_and_counted():
    catalog = rows(("P1", "milk")) + [{"product_id": "P2", "embedding": None}, {"product_id": "P3", "embedding": []}]
    ranked, skipped = rank(embed("milk"), catalog)
    assert [r["product_id"] for r, _ in ranked] == ["P1"] and skipped == 2


def test_matched_fields_fold_case_and_accents():
    fields = {"name": "Limón 1L", "category": "Bebidas", "description": None}
    assert matched_fields("LIMON", fields) == ["name"]
    assert matched_fields("bebidas con limón", fields) == ["name", "category"]
    assert matched_fields("desayuno", fields) == []


def fake_clock():
    now = [0.0]
    return (lambda: now[0]), (lambda seconds: now.__setitem__(0, now[0] + seconds))


def test_wait_for_index_returns_when_ready():
    from catalog_search_lib import wait_for_index

    clock, sleep = fake_clock()
    answers = iter([{"status": {"ready": False}}, {"status": {"ready": False}}, {"status": {"ready": True}}])
    assert wait_for_index(lambda: next(answers), 600, 10, sleep=sleep, clock=clock)["status"]["ready"] is True
    assert clock() == 20


def test_wait_for_index_raises_on_failure_and_on_timeout():
    from catalog_search_lib import wait_for_index

    clock, sleep = fake_clock()
    with pytest.raises(RuntimeError, match="boom"):
        wait_for_index(lambda: {"status": {"detailed_state": "OFFLINE_FAILED", "message": "boom"}}, 600, sleep=sleep, clock=clock)
    with pytest.raises(TimeoutError):
        wait_for_index(lambda: {"status": {"ready": False}}, 60, 20, sleep=sleep, clock=clock)


def test_sync_when_idle_waits_for_a_running_update_before_syncing():
    from catalog_search_lib import sync_when_idle

    clock, sleep = fake_clock()
    answers = iter([{"status": {"ready": False}}, {"status": {"ready": True}}])
    calls = []
    sync_when_idle(lambda: next(answers), lambda: calls.append(clock()), 600, 10, sleep=sleep, clock=clock)
    assert calls == [10]  # synced only after the second poll saw a ready index


def test_sync_when_idle_never_syncs_a_failed_or_stuck_index():
    from catalog_search_lib import sync_when_idle

    clock, sleep = fake_clock()
    calls = []
    with pytest.raises(RuntimeError):
        failed = {"status": {"detailed_state": "OFFLINE_FAILED"}}
        sync_when_idle(lambda: failed, lambda: calls.append(1), 600, sleep=sleep, clock=clock)
    with pytest.raises(TimeoutError):
        sync_when_idle(lambda: {"status": {"ready": False}}, lambda: calls.append(1), 60, 20, sleep=sleep, clock=clock)
    assert calls == []
