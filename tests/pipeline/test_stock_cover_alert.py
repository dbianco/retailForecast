"""Alert condition query and dashboard dataset 11 on the harness (F6 quickstart §4, §5; contracts/alert.md).

src/05_stock_cover_alert.sql and dataset 11 of src/03_dashboard_queries.sql run as written (catalog prefix and
comments removed) on gold_stock_cover built by the real pipeline SQL.
"""
import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from pipeline_harness import split_statements, strip_comments
from retail_harness import (
    ALERT_SQL,
    DASHBOARD_SQL,
    LATEST,
    RetailPipeline,
    _unqualify,
    dashboard_dataset,
    sql_file_query,
    translate_retail,
)

PRE_F6_DASHBOARD = Path(__file__).resolve().parent / "fixtures" / "dashboard_queries_pre_f6.sql"
PAIRS = [("S01", "P001"), ("S01", "P002"), ("S02", "P001"), ("S02", "P002")]
WEEK = [10.0] * 7
ALERT_COLUMNS = ["store_id", "store_name", "product_id", "product_name", "closing_stock", "days_of_cover",
                 "suggested_order_qty", "stock_date", "pairs_below_threshold"]
DATASET_11_COLUMNS = ["store_name", "product_name", "category", "closing_stock", "days_of_cover",
                      "suggested_order_qty", "below_threshold", "undefined_reason", "stock_date", "store_id",
                      "product_id"]

_open = []


@pytest.fixture
def make():
    def factory(stock, shape="f4", start=None, extra_forecast=None):
        p = RetailPipeline(forecast_shape=shape)
        _open.append(p)
        p.add_dims()
        p.add_sales()
        p.add_inventory(stock)
        units = {pair: WEEK for pair in stock}
        units.update(extra_forecast or {})
        p.add_forecast({k: v for k, v in units.items() if v is not None}, start=start)
        return p.run()
    yield factory
    while _open:
        _open.pop().close()


def alert(p):
    return p.query(sql_file_query(ALERT_SQL))


def base_stock(**low):
    stock = {pair: 40 for pair in PAIRS}
    stock[PAIRS[3]] = 30  # exactly 3.00 days
    stock.update({tuple(k.split("_")): v for k, v in low.items()})
    return stock


def test_alert_does_not_fire_when_every_pair_has_3_days_or_more(make):
    """Case 1 (FR-017, SC-006): including one pair at exactly 3.00."""
    p = make(base_stock())
    assert p.cover()[PAIRS[3]]["days_of_cover"] == Decimal("3.00")
    assert alert(p) == []


def test_alert_names_the_one_lowered_pair(make):
    """Case 2: one pair's stock lowered below 3 days -> exactly one row naming it."""
    p = make(base_stock(S02_P001=12))
    rows = alert(p)
    assert len(rows) == 1
    r = rows[0]
    assert (r["store_id"], r["store_name"], r["product_id"], r["product_name"]) == (
        "S02", "Unicenter", "P001", "Cola 2.25L")
    assert r["closing_stock"] == 12 and r["days_of_cover"] == Decimal("1.20")
    assert r["suggested_order_qty"] == 18  # 30.0 + 0.0 - 12
    assert r["stock_date"] == LATEST and r["pairs_below_threshold"] == 1
    assert p.columns(sql_file_query(ALERT_SQL)) == ALERT_COLUMNS


def test_alert_never_returns_undefined_pairs(make):
    """Case 3: zero-forecast and missing-forecast pairs never appear; a stale forecast gives no rows."""
    stock = {**base_stock(S02_P001=12), ("S01", "P003"): 1, ("S02", "P003"): 1}
    p = make(stock, extra_forecast={("S01", "P003"): [0.0] * 7, ("S02", "P003"): None})
    cover = p.cover()
    assert cover["S01", "P003"]["undefined_reason"] == "zero_forecast"
    assert cover["S02", "P003"]["undefined_reason"] == "no_forecast_for_pair"
    assert [(r["store_id"], r["product_id"]) for r in alert(p)] == [("S02", "P001")]
    stale = make(stock, start=LATEST + timedelta(days=2), extra_forecast={("S01", "P003"): [0.0] * 7})
    assert alert(stale) == []


def test_alert_works_on_a_pre_f4_forecast(make):
    """Case 4: no forecast_p90 / model_set_run_id -> the pair is named, with its order NULL."""
    p = make(base_stock(S02_P001=12), shape="pre_f4")
    rows = alert(p)
    assert [(r["store_id"], r["product_id"]) for r in rows] == [("S02", "P001")]
    assert rows[0]["suggested_order_qty"] is None and rows[0]["days_of_cover"] == Decimal("1.20")
    assert p.cover()["S02", "P001"]["undefined_reason"] == "no_p90_forecast"


def test_alert_orders_by_cover_then_store_and_product(make):
    p = make(base_stock(S02_P001=10, S01_P002=10, S01_P001=20))
    rows = alert(p)
    assert [(r["store_id"], r["product_id"], r["days_of_cover"]) for r in rows] == [
        ("S01", "P002", Decimal("1.00")), ("S02", "P001", Decimal("1.00")), ("S01", "P001", Decimal("2.00"))]
    assert {r["pairs_below_threshold"] for r in rows} == {3}


def test_alert_query_does_not_repeat_the_threshold():
    """The threshold lives in stock_cover_settings only (FR-017)."""
    query = strip_comments(ALERT_SQL.read_text(encoding="utf-8"))
    assert "below_threshold" in query
    assert not re.search(r"\b3(\.0+)?\b", query)
    assert "workspace.retail_demo.gold_stock_cover" in query


# ---------------------------------------------------------------------------------------------
# Dashboard dataset 11 (FR-019; contracts/consumers.md)
# ---------------------------------------------------------------------------------------------


def dataset_11_query():
    statements = split_statements(strip_comments(dashboard_dataset(11)))
    assert len(statements) == 1
    return translate_retail(_unqualify(statements[0]))


def test_dataset_11_orders_by_cover_with_undefined_last(make):
    stock = {**base_stock(S02_P001=12, S01_P002=20), ("S01", "P003"): 5}
    p = make(stock, extra_forecast={("S01", "P003"): [0.0] * 7})
    query = dataset_11_query()
    assert p.columns(query) == DATASET_11_COLUMNS
    rows = p.query(query)
    assert [(r["store_id"], r["product_id"]) for r in rows] == [
        ("S02", "P001"), ("S01", "P002"), ("S02", "P002"), ("S01", "P001"), ("S01", "P003")]
    assert [r["days_of_cover"] for r in rows] == [Decimal("1.20"), Decimal("2.00"), Decimal("3.00"),
                                                  Decimal("4.00"), None]
    assert rows[-1]["undefined_reason"] == "zero_forecast"
    assert [r["below_threshold"] for r in rows] == [True, True, False, False, False]


def test_dataset_11_text():
    text = dashboard_dataset(11)
    assert "stock_cover_watchlist" in text
    query = strip_comments(text)
    assert "LIMIT" not in query.upper()
    assert re.search(r"ORDER BY days_of_cover IS NULL, days_of_cover, store_id, product_id;\s*$", query)


def test_datasets_1_to_10_are_unchanged():
    """The pre-F6 file (F1-F5 datasets 1-10) is an unchanged prefix of the current file (FR-019)."""
    before = PRE_F6_DASHBOARD.read_text(encoding="utf-8")
    after = DASHBOARD_SQL.read_text(encoding="utf-8")
    assert after.startswith(before)
    added = after[len(before):]
    assert "-- Dataset 11: stock_cover_watchlist" in added
    for n in range(1, 11):
        assert f"-- Dataset {n}:" not in added
        assert dashboard_dataset(n) in before
