"""silver_inventory, stock_cover_settings and gold_stock_cover on the DuckDB harness (F6 quickstart §3).

Real src/pipeline/retail_pipeline.sql, fixture inventory, dims and gold_demand_forecast in three shapes: F4, F4 plus
F5's B2B rows, and the pre-F4 column list (research R16). Contracts: contracts/pipeline-tables.md.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from retail_harness import (
    ALERT_SQL,
    LATEST,
    MODEL_VERSION,
    RUN_ID,
    ExpectationFailed,
    RetailPipeline,
    inventory_row,
    sql_file_query,
)

PAIRS = [("S01", "P001"), ("S01", "P002"), ("S02", "P001"), ("S02", "P002")]
WEEK = [10.0] * 7  # 70 units over 7 days
REASONS = {None, "forecast_missing", "forecast_stale", "no_stock_on_latest_date", "no_forecast_for_pair",
           "zero_forecast", "no_p90_forecast"}
COVER_COLUMNS = ["stock_date", "store_id", "store_name", "product_id", "product_name", "category", "closing_stock",
                 "forecast_start_date", "forecast_7d_units", "avg_daily_forecast_units", "days_of_cover",
                 "cover_threshold_days", "below_threshold", "lead_time_days", "lead_time_demand_units",
                 "safety_stock_units", "suggested_order_qty", "model_version", "model_set_run_id", "undefined_reason"]

_open = []


@pytest.fixture
def make():
    """Factory for RetailPipelines with dims and sales loaded; closed after the test."""
    def factory(shape="f4", sql_text=None):
        p = RetailPipeline(forecast_shape=shape, sql_text=sql_text)
        p.add_dims()
        p.add_sales()
        _open.append(p)
        return p
    yield factory
    while _open:
        _open.pop().close()


def check_guarantees(p, pairs=None):
    """contracts/pipeline-tables.md guarantees 1-3 on whatever gold_stock_cover holds."""
    rows = p.dicts("gold_stock_cover")
    assert p.columns("SELECT * FROM gold_stock_cover") == COVER_COLUMNS
    distinct_pairs = {(r["store_id"], r["product_id"]) for r in p.dicts("silver_inventory")}
    assert len(rows) == len(distinct_pairs) == len({(r["store_id"], r["product_id"]) for r in rows})
    if pairs is not None:
        assert {(r["store_id"], r["product_id"]) for r in rows} == set(pairs)
    latest = max(r["stock_date"] for r in p.dicts("silver_inventory"))
    for r in rows:
        assert r["stock_date"] == latest
        assert r["undefined_reason"] in REASONS
        assert (r["suggested_order_qty"] is not None) == (r["undefined_reason"] is None), r
        assert (r["days_of_cover"] is not None) == (r["undefined_reason"] in (None, "no_p90_forecast")), r
        assert r["below_threshold"] is not None
        if r["days_of_cover"] is None:
            assert r["below_threshold"] is False
        if r["suggested_order_qty"] is not None:
            assert r["suggested_order_qty"] >= 0 and isinstance(r["suggested_order_qty"], int)
    return {(r["store_id"], r["product_id"]): r for r in rows}


def fresh(p, stock=40, units=WEEK, pairs=PAIRS, **kw):
    p.add_inventory({pair: stock for pair in pairs})
    p.add_forecast({pair: list(units) for pair in pairs}, **kw)
    return p


# ---------------------------------------------------------------------------------------------
# silver_inventory (FR-008, V2, V3, V11)
# ---------------------------------------------------------------------------------------------


def test_silver_inventory_drops_bad_rows_and_counts_violations(make):
    p = make()
    good = [inventory_row("S01", "P001", LATEST, 40, received=5, sold=3),
            inventory_row("S01", "P002", LATEST, 0, sold=0, is_stockout=1)]
    bad = [{**inventory_row("S02", "P001", LATEST, 40), "store_id": None},
           {**inventory_row("S02", "P001", LATEST, 40), "product_id": None},
           {**inventory_row("S02", "P001", LATEST, 40), "stock_date": None},
           inventory_row("S02", "P002", LATEST, -1)]
    mismatch = {**inventory_row("S02", "P002", LATEST - timedelta(days=1), 10), "opening_stock": 99}
    p.insert("bronze_inventory", good + bad + [mismatch])
    p.run()
    silver = p.dicts("silver_inventory", order="store_id, product_id, stock_date")
    assert [(r["store_id"], r["product_id"], r["stock_date"]) for r in silver] == [
        ("S01", "P001", LATEST), ("S01", "P002", LATEST), ("S02", "P002", LATEST - timedelta(days=1))]
    assert p.dropped == {("silver_inventory", "store_present"): 1, ("silver_inventory", "product_present"): 1,
                         ("silver_inventory", "date_present"): 1, ("silver_inventory", "stock_not_negative"): 1,
                         ("silver_sales", "store_present"): 0, ("silver_sales", "units_not_negative"): 0,
                         ("silver_sales", "date_present"): 0}
    warned = p.violations("silver_inventory", "stock_balance_holds")
    assert [(r["store_id"], r["product_id"]) for r in warned] == [("S02", "P002")]  # kept and reported
    assert p.statement("silver_inventory").constraints["stock_balance_holds"][1] is None  # warn-only
    assert [r["is_stockout"] for r in silver] == [False, True, False]
    assert p.columns("SELECT * FROM silver_inventory") == [
        "stock_date", "store_id", "product_id", "opening_stock", "units_received", "units_sold", "closing_stock",
        "is_stockout", "source_file", "ingested_at"]


# ---------------------------------------------------------------------------------------------
# gold_stock_cover: cover (US2; FR-009 to FR-012)
# ---------------------------------------------------------------------------------------------


def test_fresh_forecast_gives_one_row_per_pair_on_the_latest_date(make):
    p = make()
    p.add_inventory({pair: 40 for pair in PAIRS}, days=5)
    p.add_forecast({pair: WEEK * 4 for pair in PAIRS})  # 28 days, as the notebook writes
    p.run()
    rows = check_guarantees(p, PAIRS)
    assert {r["stock_date"] for r in rows.values()} == {LATEST}
    r = rows["S01", "P001"]
    assert r["store_name"] == "Palermo" and r["product_name"] == "Cola 2.25L" and r["category"] == "Beverages"
    assert r["forecast_start_date"] == LATEST + timedelta(days=1)
    assert r["model_version"] == MODEL_VERSION and r["model_set_run_id"] == RUN_ID
    assert r["undefined_reason"] is None


def test_cover_40_in_stock_70_over_7_days_is_4_days(make):
    """US2.2."""
    p = fresh(make()).run()
    r = check_guarantees(p)["S01", "P001"]
    assert r["closing_stock"] == 40
    assert r["forecast_7d_units"] == Decimal("70.0")
    assert r["avg_daily_forecast_units"] == Decimal("10.0000")
    assert r["days_of_cover"] == Decimal("4.00")
    assert r["below_threshold"] is False
    assert r["cover_threshold_days"] == 3.0 and r["lead_time_days"] == 3


def test_zero_forecast_gives_undefined_cover(make):
    """US2.3."""
    p = make()
    p.add_inventory({pair: 40 for pair in PAIRS})
    p.add_forecast({**{pair: WEEK for pair in PAIRS[1:]}, PAIRS[0]: [0.0] * 7})
    p.run()
    r = check_guarantees(p)["S01", "P001"]
    assert r["days_of_cover"] is None
    assert r["undefined_reason"] == "zero_forecast"
    assert r["below_threshold"] is False
    assert r["forecast_7d_units"] == Decimal("0.0") and r["avg_daily_forecast_units"] == Decimal("0.0000")
    assert r["suggested_order_qty"] is None


def test_b2b_rows_do_not_change_the_output(make):
    """US2.4, guarantee 4."""
    plain = fresh(make("f5")).run()
    with_b2b = fresh(make("f5"), b2b=True).run()
    assert len(with_b2b.dicts("gold_demand_forecast", where="product_id IS NULL")) > 0
    assert check_guarantees(with_b2b) == check_guarantees(plain)


@pytest.mark.parametrize("start_offset", [2, 0])
def test_stale_forecast_keeps_every_row_with_reason(make, start_offset):
    """US2.5: a forecast starting a day late, or the previous run's (starting on the stock date)."""
    p = fresh(make(), units=WEEK * 2, start=LATEST + timedelta(days=start_offset)).run()
    rows = check_guarantees(p, PAIRS)
    for r in rows.values():
        assert r["closing_stock"] == 40
        assert r["undefined_reason"] == "forecast_stale"
        assert r["days_of_cover"] is None and r["suggested_order_qty"] is None and r["below_threshold"] is False
        assert r["lead_time_demand_units"] is None and r["safety_stock_units"] is None
        assert r["forecast_start_date"] == LATEST + timedelta(days=start_offset)
        if start_offset == 0:
            # data-model §6: the sums are shown whenever all 7 window days are present, also on a stale run
            # (the previous run's 14 days cover stock_date + 1 ... + 7).
            assert r["forecast_7d_units"] == Decimal("70.0")
            assert r["avg_daily_forecast_units"] == Decimal("10.0000")
        else:
            # Starting on stock_date + 2 leaves stock_date + 1 out of the window: incomplete, not shown.
            assert r["forecast_7d_units"] is None and r["avg_daily_forecast_units"] is None


def test_empty_forecast_table_gives_forecast_missing(make):
    """The 00_setup.sql placeholder (no rows)."""
    p = make()
    p.add_inventory({pair: 40 for pair in PAIRS})
    p.run()
    for r in check_guarantees(p, PAIRS).values():
        assert r["undefined_reason"] == "forecast_missing"
        assert r["model_version"] is None and r["model_set_run_id"] is None
        assert r["forecast_start_date"] is None and r["forecast_7d_units"] is None
        assert r["closing_stock"] == 40


def test_pair_missing_from_forecast_or_with_fewer_than_7_days(make):
    p = make()
    p.add_inventory({pair: 40 for pair in PAIRS})
    p.add_forecast({PAIRS[0]: WEEK[:6], PAIRS[1]: WEEK, PAIRS[2]: WEEK})  # PAIRS[3] absent
    p.run()
    rows = check_guarantees(p)
    assert rows[PAIRS[0]]["undefined_reason"] == "no_forecast_for_pair"
    assert rows[PAIRS[0]]["forecast_7d_units"] is None
    assert rows[PAIRS[3]]["undefined_reason"] == "no_forecast_for_pair"
    assert rows[PAIRS[1]]["undefined_reason"] is None


def test_pair_without_a_latest_date_stock_row(make):
    p = make()
    p.add_inventory({pair: 40 for pair in PAIRS[1:]})
    p.add_inventory({PAIRS[0]: 25}, stock_date=LATEST - timedelta(days=1), days=1)
    p.add_forecast({pair: WEEK for pair in PAIRS})
    p.run()
    r = check_guarantees(p, PAIRS)[PAIRS[0]]
    assert r["undefined_reason"] == "no_stock_on_latest_date"
    assert r["closing_stock"] is None and r["stock_date"] == LATEST


def test_cover_exactly_3_is_not_below_threshold(make):
    """US4.3."""
    p = fresh(make(), stock=30).run()
    r = check_guarantees(p)["S01", "P001"]
    assert r["days_of_cover"] == Decimal("3.00") and r["below_threshold"] is False


def test_threshold_applies_to_cover_as_shown_rounded_to_2_decimals(make):
    """214 x 7 / 500.0 = 2.996, shown as 3.00, not below threshold (research R9)."""
    p = fresh(make(), stock=214, units=[71.4] * 6 + [71.6]).run()
    r = check_guarantees(p)["S01", "P001"]
    assert r["forecast_7d_units"] == Decimal("500.0")
    assert r["avg_daily_forecast_units"] == Decimal("71.4286")
    assert r["days_of_cover"] == Decimal("3.00")
    assert r["below_threshold"] is False


def test_cover_just_below_threshold_is_flagged(make):
    p = fresh(make(), stock=29).run()
    r = check_guarantees(p)["S01", "P001"]
    assert r["days_of_cover"] == Decimal("2.90") and r["below_threshold"] is True


def test_missing_dims_still_give_the_row(make):
    p = make()
    extra = ("S09", "P009")
    fresh(p, pairs=PAIRS + [extra]).run()
    r = check_guarantees(p, PAIRS + [extra])[extra]
    assert r["store_name"] is None and r["product_name"] is None and r["category"] is None
    assert r["days_of_cover"] == Decimal("4.00")


def test_latest_stock_row_loaded_twice_gives_one_row_per_pair(make):
    """Guarantee 1 with a repeated load: the same latest-date row twice (stock 20, 10 a day) is one row."""
    p = make()
    p.add_inventory({pair: 40 for pair in PAIRS[1:]})
    p.add_inventory({PAIRS[0]: 20})
    p.insert("bronze_inventory", [inventory_row("S01", "P001", LATEST, 20)])  # the same row a second time
    p.add_forecast({pair: WEEK for pair in PAIRS})
    p.run()
    assert len(p.dicts("silver_inventory", where=f"store_id = 'S01' AND product_id = 'P001' "
                                                 f"AND stock_date = DATE '{LATEST}'")) == 2
    rows = check_guarantees(p, PAIRS)
    assert len(rows) == len(PAIRS) == len(p.dicts("gold_stock_cover"))
    r = rows["S01", "P001"]
    assert r["closing_stock"] == 20 and r["days_of_cover"] == Decimal("2.00") and r["suggested_order_qty"] == 10
    alert_rows = p.query(sql_file_query(ALERT_SQL))
    assert [(a["store_id"], a["product_id"], a["pairs_below_threshold"]) for a in alert_rows] == [("S01", "P001", 1)]


def test_repeated_latest_stock_load_keeps_the_most_recent_load(make):
    """A later load of the same pair and date wins (ingested_at, then source_file); a full tie keeps the lower
    closing stock. The other pairs are unchanged."""
    p = make()
    p.add_inventory({pair: 40 for pair in PAIRS})
    p.add_forecast({pair: WEEK for pair in PAIRS})
    p.insert("bronze_inventory", [
        {**inventory_row("S01", "P001", LATEST, 10), "ingested_at": "2026-12-02 06:00:00"},
        {**inventory_row("S01", "P002", LATEST, 35), "source_file": "inventory_b.csv.gz"},
        {**inventory_row("S02", "P001", LATEST, 15)},
    ])
    p.run()
    rows = check_guarantees(p, PAIRS)
    assert len(p.dicts("gold_stock_cover")) == len(PAIRS)
    assert rows["S01", "P001"]["closing_stock"] == 10  # most recent ingested_at
    assert rows["S01", "P002"]["closing_stock"] == 35  # same ingested_at, greater source_file
    assert rows["S02", "P001"]["closing_stock"] == 15  # full tie: the lower closing stock
    assert rows["S02", "P002"]["closing_stock"] == 40


# ---------------------------------------------------------------------------------------------
# Settings (FR-014) and the pre-F4 forecast table (research R16)
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("lead", [0, 29])
def test_lead_time_out_of_range_fails_the_update(make, lead):
    p = make()
    p.set_settings("3 AS lead_time_days", f"{lead} AS lead_time_days")
    fresh(p)
    with pytest.raises(ExpectationFailed, match="lead_time_in_range"):
        p.run()
    assert [r["lead_time_days"] for r in p.violations("stock_cover_settings", "lead_time_in_range")] == [lead]


@pytest.mark.parametrize("lead", [1, 28])
def test_lead_time_bounds_are_accepted(make, lead):
    p = make()
    p.set_settings("3 AS lead_time_days", f"{lead} AS lead_time_days")
    fresh(p, units=WEEK * 4).run()
    r = check_guarantees(p)["S01", "P001"]
    assert r["lead_time_days"] == lead and r["undefined_reason"] is None
    assert r["lead_time_demand_units"] == Decimal(f"{10 * lead}.0")


def test_settings_view_holds_the_documented_values(make):
    p = fresh(make()).run()
    assert p.dicts("stock_cover_settings") == [
        {"lead_time_days": 3, "cover_threshold_days": 3.0, "cover_horizon_days": 7}]
    assert p.statement("stock_cover_settings").constraints["lead_time_in_range"] == (
        "lead_time_days BETWEEN 1 AND 28", "FAIL UPDATE")


def test_pre_f4_forecast_gives_cover_without_order(make):
    """Fresh pre-F4 table: no error, cover as with F4, order NULL with no_p90_forecast, run id NULL."""
    p = fresh(make("pre_f4")).run()
    rows = check_guarantees(p, PAIRS)
    with_f4 = check_guarantees(fresh(make("f4")).run())
    for pair, r in rows.items():
        assert r["days_of_cover"] == Decimal("4.00") == with_f4[pair]["days_of_cover"]
        assert r["below_threshold"] == with_f4[pair]["below_threshold"]
        assert r["model_set_run_id"] is None and r["model_version"] == MODEL_VERSION
        assert r["undefined_reason"] == "no_p90_forecast"
        assert r["lead_time_demand_units"] == Decimal("30.0")
        assert r["safety_stock_units"] is None and r["suggested_order_qty"] is None


def test_forecast_is_read_only_through_retail_forecast_input():
    """R16: no statement names forecast_p90 or model_set_run_id as a column of gold_demand_forecast."""
    from retail_harness import RETAIL_SQL
    from pipeline_harness import split_statements, strip_comments

    for stmt in split_statements(strip_comments(RETAIL_SQL.read_text(encoding="utf-8"))):
        if "gold_demand_forecast" in stmt:
            assert stmt.upper().startswith("CREATE TEMPORARY VIEW RETAIL_FORECAST_INPUT"), stmt[:80]
            for name in ("forecast_p90", "model_set_run_id"):
                for line in stmt.splitlines():
                    if name in line:
                        assert f"'$.{name}'" in line, line


# ---------------------------------------------------------------------------------------------
# Suggested order (US3; FR-013, R9)
# ---------------------------------------------------------------------------------------------

POINT = [10.0, 12.0, 8.0, 9.0, 9.0, 11.0, 11.0]
HIGH = [14.0, 15.0, 11.0, 12.0, 12.0, 14.0, 14.0]


def order_fixture(p, stock, high=HIGH, **kw):
    p.add_inventory({pair: stock for pair in PAIRS})
    p.add_forecast({pair: POINT for pair in PAIRS}, p90={pair: high for pair in PAIRS}, **kw)
    return p


def test_order_quantity_worked_example(make):
    """US3.1: lead 3, point 10/12/8, p90 14/15/11, stock 20 -> 30.0 + 10.0 - 20 = 20."""
    p = order_fixture(make(), 20).run()
    r = check_guarantees(p)["S01", "P001"]
    assert r["lead_time_demand_units"] == Decimal("30.0")
    assert r["safety_stock_units"] == Decimal("10.0")
    assert r["suggested_order_qty"] == 20
    assert r["undefined_reason"] is None


def test_order_is_zero_when_stock_covers_the_lead_time(make):
    """US3.2."""
    p = order_fixture(make(), 200).run()
    assert check_guarantees(p)["S01", "P001"]["suggested_order_qty"] == 0


def test_fractional_net_rounds_up(make):
    """US3.4: 30.0 + 10.2 - 21 = 19.2 -> 20."""
    p = order_fixture(make(), 21, high=[14.2] + HIGH[1:]).run()
    r = check_guarantees(p)["S01", "P001"]
    assert r["safety_stock_units"] == Decimal("10.2")
    assert r["suggested_order_qty"] == 20


@pytest.mark.parametrize("case", ["stale", "missing"])
def test_order_is_null_with_the_cover_reason(make, case):
    """US3.3."""
    p = make()
    if case == "stale":
        order_fixture(p, 20, start=LATEST + timedelta(days=2))
    else:
        p.add_inventory({pair: 20 for pair in PAIRS})
    p.run()
    for r in check_guarantees(p).values():
        assert r["suggested_order_qty"] is None
        assert r["undefined_reason"] == ("forecast_stale" if case == "stale" else "forecast_missing")


def test_pre_f4_stale_forecast_gives_forecast_stale(make):
    p = fresh(make("pre_f4"), start=LATEST + timedelta(days=2)).run()
    assert {r["undefined_reason"] for r in check_guarantees(p).values()} == {"forecast_stale"}


def test_one_missing_lead_window_p90_affects_that_pair_only(make):
    p = make()
    p.add_inventory({pair: 20 for pair in PAIRS})
    p.add_forecast({pair: POINT for pair in PAIRS},
                   p90={**{pair: HIGH for pair in PAIRS}, PAIRS[0]: [14.0, None, 11.0] + HIGH[3:]})
    p.run()
    rows = check_guarantees(p)
    assert rows[PAIRS[0]]["undefined_reason"] == "no_p90_forecast"
    assert rows[PAIRS[0]]["days_of_cover"] is not None and rows[PAIRS[0]]["safety_stock_units"] is None
    for pair in PAIRS[1:]:
        assert rows[pair]["undefined_reason"] is None and rows[pair]["suggested_order_qty"] == 20


def test_p90_outside_the_lead_window_is_not_needed(make):
    p = make()
    p.add_inventory({pair: 20 for pair in PAIRS})
    p.add_forecast({pair: POINT for pair in PAIRS}, p90={pair: HIGH[:3] + [None] * 4 for pair in PAIRS})
    p.run()
    assert {r["suggested_order_qty"] for r in check_guarantees(p).values()} == {20}


def test_window_is_anchored_on_the_stock_date(make):
    """A later latest stock date with the same forecast makes it stale (never silently used)."""
    p = make()
    p.add_inventory({pair: 20 for pair in PAIRS}, stock_date=date(2026, 12, 1))
    p.add_forecast({pair: POINT for pair in PAIRS})
    p.run()
    assert {r["undefined_reason"] for r in check_guarantees(p).values()} == {"forecast_stale"}
