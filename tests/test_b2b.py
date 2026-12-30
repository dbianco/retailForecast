"""B2B contracts as known future demand (F5): offline tests on hand-made frames and the fixture data.

Scenario map: specs/005-b2b-known-demand/quickstart.md §2. No Databricks, no Odoo.
"""
from __future__ import annotations

import calendar
import re

import numpy as np
import pandas as pd
import pytest

import forecast_lib as f

D = pd.Timestamp


# --------------------------------------------------------------------------------------------
# Helpers: hand-made sales, products, stores and contracts
# --------------------------------------------------------------------------------------------

def make_products():
    return pd.DataFrame({
        "product_id": ["P1", "P2", "P3", "P4"],
        "category": ["Dairy", "Dairy", "Snacks", "Household"],
        "unit_price": [2.0, 4.0, 5.0, 10.0],
    })


def make_sales(price_end="2026-11-30", days=40):
    """Daily sales for P1-P3 (Household has none): Dairy realized price 2.5, Snacks 4.5."""
    end = D(price_end)
    rows = []
    for d in pd.date_range(end - pd.Timedelta(days=days - 1), end):
        rows.append({"sale_date": d, "store_id": "S1", "product_id": "P1", "units_sold": 3, "net_revenue": 6.0})
        rows.append({"sale_date": d, "store_id": "S2", "product_id": "P2", "units_sold": 1, "net_revenue": 4.5})
        rows.append({"sale_date": d, "store_id": "S1", "product_id": "P3", "units_sold": 2, "net_revenue": 9.0})
    return pd.DataFrame(rows)


def make_stores():
    return pd.DataFrame({"store_id": ["S1", "S2", "S3"], "region": ["R1", "R2", "R2"]})


def make_prices(**overrides):
    prices = {"Dairy": 2.0, "Snacks": 5.0, "Household": 10.0, **overrides}
    return pd.DataFrame({"category": list(prices), "price": list(prices.values()),
                         "source": ["realized"] * len(prices)})


def contract(opportunity_id=1, store_id="S1", category="Dairy", monthly_value=3000.0, status="won", active=True,
             closed_date="2026-11-10", start_date="2026-12-01", end_date=None):
    return {"opportunity_id": opportunity_id, "store_id": store_id, "category": category,
            "monthly_value": monthly_value, "status": status, "active": active,
            "closed_date": closed_date, "start_date": start_date, "end_date": end_date}


def opps(*rows):
    return pd.DataFrame(list(rows), columns=list(contract().keys()))


WS, WE = D("2026-12-01"), D("2026-12-28")


def prepare(*rows, prices=None, ws=WS, we=WE, cutoff=None):
    return f.prepare_contracts(opps(*rows), make_stores(), make_prices() if prices is None else prices,
                               ws, we, cutoff=cutoff)


# --------------------------------------------------------------------------------------------
# T010: constants, and the model features are unchanged (FR-011)
# --------------------------------------------------------------------------------------------

def test_b2b_constants_and_features_unchanged():
    assert f.B2B_PRICE_WINDOW_DAYS == 28
    assert f.DEMAND_RETAIL == "retail"
    assert f.DEMAND_B2B == "b2b"
    assert f.B2B_EXCLUSION_REASONS == (
        "not_won", "after_cutoff", "no_store", "unknown_store", "no_category", "unknown_category",
        "no_value", "no_price", "end_before_start", "not_in_window")
    assert f.CATEGORICAL == ["store_id", "product_id", "category", "region", "store_format"]
    assert f.NUMERIC == ["lag_28", "lag_35", "lag_42", "lag_49", "lag_364", "mean_28_lag28", "mean_7_lag28",
                         "discount_pct", "dow", "month", "day_of_year", "is_holiday", "is_xmas_peak"]
    assert f.FEATURES == f.CATEGORICAL + f.NUMERIC
    assert f.DEFAULT_PARAMS == dict(loss="poisson", learning_rate=0.08, max_iter=400, max_leaf_nodes=63,
                                    min_samples_leaf=40, l2_regularization=1.0, random_state=42)


# --------------------------------------------------------------------------------------------
# T012: category_prices (FR-002)
# --------------------------------------------------------------------------------------------

def test_category_prices_realized_window_and_list_fallback():
    prices = f.category_prices(make_sales(), make_products(), price_end="2026-11-30")
    assert list(prices.columns) == ["category", "price", "source", "window_start", "window_end"]
    assert sorted(prices["category"]) == ["Dairy", "Household", "Snacks"]  # one row per products.category
    p = prices.set_index("category")
    # Dairy: (28*6 + 28*4.5) / (28*3 + 28*1) = 10.5 / 4 = 2.625; Snacks 9 / 2 = 4.5 (all stores)
    assert p.loc["Dairy", "price"] == pytest.approx(10.5 / 4)
    assert p.loc["Snacks", "price"] == pytest.approx(4.5)
    assert p.loc["Dairy", "source"] == "realized"
    # Household has no units in the window -> mean list price of its products
    assert p.loc["Household", "price"] == 10.0
    assert p.loc["Household", "source"] == "list"
    assert (prices["window_start"] == D("2026-11-03")).all()  # price_end - 27
    assert (prices["window_end"] == D("2026-11-30")).all()


def test_category_prices_ignores_rows_outside_the_window():
    sales = make_sales()
    extra = pd.DataFrame([
        {"sale_date": D("2026-12-01"), "store_id": "S1", "product_id": "P1", "units_sold": 1, "net_revenue": 1000.0},
        {"sale_date": D("2026-11-02"), "store_id": "S1", "product_id": "P1", "units_sold": 1, "net_revenue": 1000.0},
    ])
    base = f.category_prices(sales, make_products(), "2026-11-30")
    with_extra = f.category_prices(pd.concat([sales, extra]), make_products(), "2026-11-30")
    pd.testing.assert_frame_equal(base, with_extra)


def test_category_prices_window_days_parameter():
    prices = f.category_prices(make_sales(), make_products(), "2026-11-30", window_days=7)
    assert (prices["window_start"] == D("2026-11-24")).all()


def test_category_prices_non_positive_falls_through_to_missing():
    sales = make_sales()
    sales.loc[sales["product_id"] == "P3", "net_revenue"] = 0.0  # Snacks realized price 0 -> list
    products = make_products()
    products.loc[products["category"] == "Household", "unit_price"] = 0.0  # no units, list 0 -> missing
    prices = f.category_prices(sales, products, "2026-11-30").set_index("category")
    assert prices.loc["Snacks", "source"] == "list"
    assert prices.loc["Snacks", "price"] == 5.0
    assert prices.loc["Household", "source"] == "missing"
    assert np.isnan(prices.loc["Household", "price"])
    assert (prices.loc[prices["source"] != "missing", "price"] > 0).all()


# --------------------------------------------------------------------------------------------
# T013: prepare_contracts (FR-003, FR-004, FR-014)
# --------------------------------------------------------------------------------------------

EXCLUDED_CASES = {
    "not_won": [contract(status="lost"), contract(status="open"), contract(active=False)],
    "after_cutoff": [contract(closed_date="2026-11-20")],
    "no_store": [contract(store_id=None)],
    "unknown_store": [contract(store_id="S99")],
    "no_category": [contract(category=None)],
    "unknown_category": [contract(category="Toys")],
    "no_value": [contract(monthly_value=None), contract(monthly_value=0.0), contract(monthly_value=-5.0)],
    "no_price": [contract(category="Household")],
    "end_before_start": [contract(start_date="2026-12-10", end_date="2026-12-05")],
    "not_in_window": [contract(start_date="2027-01-01"),
                      contract(closed_date="2026-05-01", start_date="2026-05-01", end_date="2026-11-30")],
}


@pytest.mark.parametrize("reason", f.B2B_EXCLUSION_REASONS)
def test_prepare_contracts_each_reason(reason):
    rows = EXCLUDED_CASES[reason]
    prices = make_prices(Household=float("nan"))
    used, counts = prepare(*rows, prices=prices, cutoff=D("2026-11-15"))
    assert counts[reason] == len(rows)
    assert counts["used"] == 0 and used.empty
    assert sum(counts[r] for r in f.B2B_EXCLUSION_REASONS) == len(rows)


def test_prepare_contracts_first_failing_reason_and_counts_sum():
    rows = [
        contract(1, status="lost", store_id=None, category=None),   # not_won first
        contract(2, store_id=None, category="Toys"),                 # no_store before unknown_category
        contract(3, store_id="S99", monthly_value=0.0),               # unknown_store before no_value
        contract(4, category="Toys", monthly_value=None),             # unknown_category before no_value
        contract(5),                                                  # used
        contract(6, store_id="S2", category="Snacks"),                # used
    ]
    used, counts = prepare(*rows)
    assert set(counts) == set(f.B2B_EXCLUSION_REASONS) | {"used", "start_defaulted", "start_clamped"}
    assert counts["not_won"] == 1 and counts["no_store"] == 1 and counts["unknown_store"] == 1
    assert counts["unknown_category"] == 1 and counts["used"] == 2
    assert counts["after_cutoff"] == 0 and counts["no_value"] == 0  # zeros present
    assert sum(counts[r] for r in f.B2B_EXCLUSION_REASONS) + counts["used"] == len(rows)
    assert list(used["opportunity_id"]) == [5, 6]
    assert {"effective_start", "effective_end", "price"} <= set(used.columns)


def test_prepare_contracts_start_default_and_clamp():
    rows = [
        contract(1, closed_date="2026-12-03", start_date=None),           # missing -> close date
        contract(2, closed_date="2026-12-05", start_date="2026-11-20"),   # before close -> clamped
        contract(3, closed_date="2026-11-10", start_date="2026-12-02", end_date="2026-12-20"),
    ]
    used, counts = prepare(*rows)
    eff = used.set_index("opportunity_id")
    assert eff.loc[1, "effective_start"] == D("2026-12-03")
    assert eff.loc[2, "effective_start"] == D("2026-12-05")
    assert eff.loc[3, "effective_start"] == D("2026-12-02")
    assert pd.isna(eff.loc[1, "effective_end"])  # NULL end -> open-ended (NaT)
    assert eff.loc[3, "effective_end"] == D("2026-12-20")
    assert eff.loc[1, "price"] == 2.0
    assert counts["start_defaulted"] == 1 and counts["start_clamped"] == 1


def test_prepare_contracts_clamp_counted_only_for_contributing_contracts():
    rows = [contract(1, status="lost", start_date=None), contract(2, start_date="2026-11-01", store_id="S99")]
    _, counts = prepare(*rows)
    assert counts["start_defaulted"] == 0 and counts["start_clamped"] == 0


def test_prepare_contracts_window_edges():
    rows = [
        contract(1, start_date="2026-12-29"),                                                # after window end
        contract(2, closed_date="2026-10-01", start_date="2026-10-01", end_date="2026-11-30"),  # before start
        contract(3, start_date="2026-12-28"),                                                # last day: used
        contract(4, closed_date="2026-10-01", start_date="2026-10-01", end_date="2026-12-01"),  # first day: used
    ]
    used, counts = prepare(*rows)
    assert counts["not_in_window"] == 2
    assert sorted(used["opportunity_id"]) == [3, 4]


def test_prepare_contracts_accepts_python_dates_and_strings():
    from datetime import date
    rows = [contract(1, closed_date=date(2026, 11, 10), start_date=date(2026, 12, 1), end_date=date(2026, 12, 31))]
    used, counts = prepare(*rows, ws="2026-12-01", we="2026-12-28")
    assert counts["used"] == 1
    assert used["effective_start"].iat[0] == D("2026-12-01")


def test_prepare_contracts_fr014_closed_after_last_sales_day_is_used_without_cutoff():
    # Production window: last sales day 2026-11-30 (= price_end), window 2026-12-01..2026-12-28, no cutoff.
    late = contract(1, closed_date="2026-12-02", start_date="2026-12-05")
    used, counts = prepare(late)
    assert counts["used"] == 1 and counts["after_cutoff"] == 0
    units = f.b2b_known_units(used, WS, WE)
    assert units["sale_date"].min() == D("2026-12-05")
    # The same contract in a backtest with a cutoff before its close is after_cutoff.
    _, counts_bt = prepare(late, cutoff=D("2026-11-30"))
    assert counts_bt["after_cutoff"] == 1


@pytest.mark.parametrize("closed_date", [None, np.nan, pd.NaT])
def test_prepare_contracts_missing_close_date_is_not_known_at_a_cutoff(closed_date):
    # FR-018: a backtest uses only contracts won on or before the cutoff. A won contract with no close
    # date has no evidence of that, so it is counted under after_cutoff and adds zero units.
    undated = contract(1, closed_date=closed_date, start_date="2026-12-01")
    cutoff = D("2026-11-30")
    used, counts = prepare(undated, cutoff=cutoff)
    assert used.empty
    assert counts["after_cutoff"] == 1 and counts["used"] == 0
    assert sum(counts[r] for r in f.B2B_EXCLUSION_REASONS) + counts["used"] == 1
    units = f.b2b_known_units(used, cutoff + pd.Timedelta(days=1), cutoff + pd.Timedelta(days=f.HORIZON))
    assert units.empty and units["b2b_units"].sum() == 0


def test_prepare_contracts_missing_close_date_mixed_with_dated_contracts_at_a_cutoff():
    rows = (contract(1, closed_date=None, start_date="2026-12-01"),
            contract(2, store_id="S2", closed_date="2026-11-10", start_date="2026-12-01"))
    used, counts = prepare(*rows, cutoff=D("2026-11-30"))
    assert list(used["opportunity_id"]) == [2]
    assert counts["after_cutoff"] == 1 and counts["used"] == 1


def test_prepare_contracts_missing_close_date_without_cutoff_is_unchanged():
    # Production (no cutoff): the cutoff rule does not apply; the structured start is used as before.
    used, counts = prepare(contract(1, closed_date=None, start_date="2026-12-05"))
    assert counts["after_cutoff"] == 0 and counts["used"] == 1
    assert used["effective_start"].iat[0] == D("2026-12-05")
    # With neither a close nor a start date there is no effective start: not_in_window, as before.
    _, counts_none = prepare(contract(1, closed_date=None, start_date=None))
    assert counts_none["not_in_window"] == 1 and counts_none["used"] == 0


def test_b2b_opportunity_columns_map_gold_to_prepare_contracts_input():
    assert f.B2B_OPPORTUNITY_COLUMNS == {
        "opportunity_id": "opportunity_id", "store_id": "store_id", "b2b_category": "category",
        "expected_revenue": "monthly_value", "status": "status", "active": "active", "closed_date": "closed_date",
        "contract_start_date": "start_date", "contract_end_date": "end_date"}
    assert set(f.B2B_OPPORTUNITY_COLUMNS.values()) == set(contract())


def test_b2b_missing_columns():
    assert f.b2b_missing_columns(list(f.B2B_OPPORTUNITY_COLUMNS) + ["lost_reason"]) == []
    before_t032 = ["opportunity_id", "store_id", "status", "expected_revenue", "closed_date", "lost_reason"]
    assert f.b2b_missing_columns(before_t032) == ["b2b_category", "active", "contract_start_date", "contract_end_date"]
    assert f.b2b_missing_columns([]) == list(f.B2B_OPPORTUNITY_COLUMNS)
    assert f.b2b_missing_columns(set(f.B2B_OPPORTUNITY_COLUMNS) - {"active"}) == ["active"]


def test_no_opportunities_gives_zero_contracts():
    empty = f.no_opportunities()
    assert empty.empty and list(empty.columns) == list(f.B2B_OPPORTUNITY_COLUMNS.values())
    used, counts = f.prepare_contracts(empty, make_stores(), make_prices(), WS, WE, cutoff=D("2026-11-30"))
    assert used.empty and counts["used"] == 0 and all(counts[r] == 0 for r in f.B2B_EXCLUSION_REASONS)
    units = f.b2b_known_units(used, WS, WE)
    assert units.empty
    rows = f.b2b_forecast_rows(units, make_stores(), ["sale_date", "store_id", "demand_type", "forecast_units",
                                                      "model_version"], {"model_version": 1})
    assert rows.empty


def test_prepare_contracts_empty_input():
    used, counts = prepare()
    assert used.empty
    assert counts["used"] == 0 and all(counts[r] == 0 for r in f.B2B_EXCLUSION_REASONS)


# --------------------------------------------------------------------------------------------
# T014: b2b_known_units (FR-001, FR-015, US1-1, US1-3, US1-5)
# --------------------------------------------------------------------------------------------

def units_for(*rows, ws=WS, we=WE, prices=None):
    used, _ = prepare(*rows, ws=ws, we=we, prices=prices)
    return f.b2b_known_units(used, ws, we)


def test_known_units_one_contract():
    out = units_for(contract(monthly_value=3100.0, start_date="2026-12-01"))
    assert list(out.columns) == ["sale_date", "store_id", "category", "b2b_units"]
    assert len(out) == 28
    assert (out["b2b_units"] == round(3100.0 / 2.0 / 31, 1)).all()  # V / P / days_in_month = 50.0
    assert (out["store_id"] == "S1").all() and (out["category"] == "Dairy").all()


def test_known_units_mid_month_start():
    out = units_for(contract(monthly_value=3100.0, start_date="2026-12-15"))
    assert out["sale_date"].min() == D("2026-12-15")
    assert len(out) == 14


def test_known_units_month_boundary_nov_dec():
    ws, we = D("2026-11-20"), D("2026-12-10")
    out = units_for(contract(monthly_value=6000.0, closed_date="2026-11-01", start_date="2026-11-01"), ws=ws, we=we)
    by_month = out.groupby(out["sale_date"].dt.month)["b2b_units"].unique()
    assert list(by_month[11]) == [round(6000 / 2 / 30, 1)]  # 100.0
    assert list(by_month[12]) == [round(6000 / 2 / 31, 1)]  # 96.8
    assert len(out) == 21


@pytest.mark.parametrize("year,days", [(2028, 29), (2027, 28)])
def test_known_units_february(year, days):
    ws, we = D(f"{year}-02-01"), D(f"{year}-02-{days}")
    out = units_for(contract(monthly_value=5800.0, closed_date=f"{year}-01-10", start_date=f"{year}-02-01"),
                    ws=ws, we=we)
    assert len(out) == days
    assert (out["b2b_units"] == round(5800 / 2 / days, 1)).all()


@pytest.mark.parametrize("month", range(1, 13))
def test_known_units_full_month_unrounded_sum_equals_value_over_price(month):
    days = calendar.monthrange(2027, month)[1]
    ws, we = D(f"2027-{month:02d}-01"), D(f"2027-{month:02d}-{days}")
    used, _ = prepare(contract(monthly_value=3333.0, closed_date="2026-12-01", start_date="2026-12-01"),
                      ws=ws, we=we)
    out = f.b2b_known_units(used, ws, we, decimals=12)
    assert out["b2b_units"].sum() == pytest.approx(3333.0 / 2.0, rel=1e-9)


def test_known_units_sum_before_rounding():
    # Two contracts of 0.04 units/day each: rounded separately they would be 0; summed 0.08 -> 0.1
    v = 0.04 * 2.0 * 31
    out = units_for(contract(1, monthly_value=v), contract(2, monthly_value=v))
    assert len(out) == 28
    assert (out["b2b_units"] == 0.1).all()


def test_known_units_rounding_and_zero_rows_dropped():
    # 0.04 units/day rounds to 0.0 -> no rows; 0.26 -> 0.3 (one decimal)
    assert units_for(contract(monthly_value=0.04 * 2.0 * 31)).empty
    out = units_for(contract(monthly_value=0.26 * 2.0 * 31))
    assert (out["b2b_units"] == 0.3).all()


def test_known_units_unique_and_sorted():
    out = units_for(
        contract(1, store_id="S2", category="Snacks", start_date="2026-12-10"),
        contract(2, store_id="S1", category="Snacks"),
        contract(3, store_id="S1", category="Dairy", start_date="2026-12-20"),
        contract(4, store_id="S1", category="Dairy"),
    )
    assert not out.duplicated(["sale_date", "store_id", "category"]).any()
    expected = out.sort_values(["store_id", "category", "sale_date"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(out, expected)
    assert (out["b2b_units"] > 0).all()


def test_known_units_outside_window_gives_no_rows():
    used = pd.DataFrame([{**contract(), "effective_start": D("2027-01-05"), "effective_end": pd.NaT, "price": 2.0}])
    assert f.b2b_known_units(used, WS, WE).empty


def test_known_units_empty_input_keeps_columns_and_dtypes():
    used, _ = prepare()
    out = f.b2b_known_units(used, WS, WE)
    assert out.empty
    assert list(out.columns) == ["sale_date", "store_id", "category", "b2b_units"]
    assert str(out["sale_date"].dtype) == "datetime64[ns]"
    assert out["store_id"].dtype == object and out["category"].dtype == object
    assert out["b2b_units"].dtype == np.float64
    non_empty = units_for(contract())
    assert list(non_empty.dtypes) == list(out.dtypes)


# --------------------------------------------------------------------------------------------
# T015: b2b_forecast_rows (FR-012, FR-017)
# --------------------------------------------------------------------------------------------

RETAIL_F4 = ["sale_date", "store_id", "product_id", "category", "region", "demand_type", "discount_pct",
             "forecast_units", "forecast_p10", "forecast_p90", "model_version", "model_version_p10",
             "model_version_p90", "model_set_run_id", "created_at"]
RUN_F4 = {"model_version": 7, "model_version_p10": 3, "model_version_p90": 4, "model_set_run_id": "run-1",
          "created_at": D("2026-12-28 10:00", tz="UTC")}


def test_forecast_rows_with_f4_columns():
    b2b = units_for(contract(1, store_id="S2", monthly_value=3100.0), contract(2, store_id="S1", category="Snacks"))
    rows = f.b2b_forecast_rows(b2b, make_stores(), RETAIL_F4, RUN_F4)
    assert list(rows.columns) == RETAIL_F4
    assert len(rows) == len(b2b)
    assert (rows["demand_type"] == "b2b").all()
    assert rows["product_id"].isna().all() and rows["product_id"].map(lambda v: v is None).all()
    assert rows["discount_pct"].isna().all()
    assert (rows["forecast_units"].to_numpy() == b2b["b2b_units"].to_numpy()).all()
    assert (rows["forecast_p10"] == rows["forecast_units"]).all()
    assert (rows["forecast_p90"] == rows["forecast_units"]).all()
    assert dict(zip(rows["store_id"], rows["region"])) == {"S1": "R1", "S2": "R2"}
    for key, value in RUN_F4.items():
        assert (rows[key] == value).all()
    assert not {"opportunity_id", "customer", "partner_id", "monthly_value"} & set(rows.columns)


def test_forecast_rows_point_only_columns():
    retail = ["sale_date", "store_id", "product_id", "category", "region", "demand_type", "discount_pct",
              "forecast_units", "model_version", "created_at"]
    rows = f.b2b_forecast_rows(units_for(contract()), make_stores(), retail,
                               {"model_version": 7, "created_at": D("2026-12-28", tz="UTC")})
    assert list(rows.columns) == retail
    assert "forecast_p10" not in rows.columns and "forecast_p90" not in rows.columns


def test_forecast_rows_missing_column_raises():
    with pytest.raises(ValueError, match="model_version"):
        f.b2b_forecast_rows(units_for(contract()), make_stores(), ["sale_date", "forecast_units", "model_version"], {})


def test_forecast_rows_empty_b2b():
    rows = f.b2b_forecast_rows(units_for(contract(start_date="2027-02-01")), make_stores(), RETAIL_F4, RUN_F4)
    assert rows.empty and list(rows.columns) == RETAIL_F4


# validate_b2b_rows (FR-016, repair round 2): run before any registration in the notebook
DATA_F4 = RETAIL_F4[:10]  # the forecast columns without the run values, as the notebook builds them


def valid_rows(columns=DATA_F4):
    b2b = units_for(contract(1, store_id="S2", monthly_value=3100.0), contract(2, store_id="S1", category="Snacks"))
    return f.b2b_forecast_rows(b2b, make_stores(), columns, {})


def test_validate_b2b_rows_accepts_b2b_forecast_rows_output():
    rows = valid_rows()
    assert len(rows) > 0
    assert f.validate_b2b_rows(rows, DATA_F4) is None
    assert f.validate_b2b_rows(rows.iloc[0:0], DATA_F4) is None
    point_only = [c for c in DATA_F4 if c not in ("forecast_p10", "forecast_p90")]
    assert f.validate_b2b_rows(valid_rows(point_only), point_only) is None
    with_run = f.b2b_forecast_rows(units_for(contract()), make_stores(), RETAIL_F4, RUN_F4)
    assert f.validate_b2b_rows(with_run, RETAIL_F4) is None


def test_validate_b2b_rows_column_mismatch_raises():
    rows = valid_rows()
    with pytest.raises(ValueError, match="columns"):
        f.validate_b2b_rows(rows, RETAIL_F4)
    with pytest.raises(ValueError, match="columns"):
        f.validate_b2b_rows(rows[DATA_F4[::-1]], DATA_F4)


BREAKS = {
    "demand_type": lambda r: r.assign(demand_type=f.DEMAND_RETAIL),
    "product_id not missing": lambda r: r.assign(product_id="P1"),
    "discount_pct not missing": lambda r: r.assign(discount_pct=0.0),
    "missing region": lambda r: r.assign(region=None),
    "missing store_id": lambda r: r.assign(store_id=None),
    "missing category": lambda r: r.assign(category=None),
    "missing sale_date": lambda r: r.assign(sale_date=pd.NaT),
    "forecast_units not a finite": lambda r: r.assign(forecast_units=np.nan, forecast_p10=np.nan, forecast_p90=np.nan),
    "forecast_units not a finite number > 0": lambda r: r.assign(forecast_units=0.0, forecast_p10=0.0, forecast_p90=0.0),
    "forecast_p10 != forecast_units": lambda r: r.assign(forecast_p10=r["forecast_units"] - 0.1),
    "forecast_p90 != forecast_units": lambda r: r.assign(forecast_p90=r["forecast_units"] + 0.1),
    "more than one row": lambda r: pd.concat([r, r.iloc[[0]]], ignore_index=True),
}


@pytest.mark.parametrize("problem", list(BREAKS))
def test_validate_b2b_rows_rejects_each_broken_rule(problem):
    with pytest.raises(ValueError, match=re.escape(problem)):
        f.validate_b2b_rows(BREAKS[problem](valid_rows()), DATA_F4)


# --------------------------------------------------------------------------------------------
# T016: forecast level on the fixture model (US1-2, US1-4, SC-001, SC-003, FR-011)
# --------------------------------------------------------------------------------------------

def fixture_inputs(fixture_tables):
    """Fixture sales with a net revenue column, and products with list prices (inputs for the B2B step)."""
    sales = fixture_tables["sales"].copy()
    sales["net_revenue"] = sales["units_sold"] * 2.0
    products = fixture_tables["products"].assign(unit_price=2.0)
    return sales, products


def test_forecast_retail_unchanged_and_totals_add_b2b(fixture_tables, features, point_model):
    future = features[features[f.TARGET].isna()].copy()
    features_before = features.copy()
    retail_before = np.round(point_model.predict(f.model_input(future)), 1)

    sales, products = fixture_inputs(fixture_tables)
    last_day = sales["sale_date"].max()
    ws, we = last_day + pd.Timedelta(days=1), last_day + pd.Timedelta(days=f.HORIZON)
    prices = f.category_prices(sales, products, price_end=last_day)
    opportunities = opps(contract(1, store_id="S1", category="Food", monthly_value=6200.0,
                                  closed_date=str(last_day.date()), start_date=str((ws + pd.Timedelta(days=3)).date())))
    used, counts = f.prepare_contracts(opportunities, fixture_tables["stores"], prices, ws, we)
    b2b = f.b2b_known_units(used, ws, we)
    assert counts["used"] == 1 and len(b2b) == f.HORIZON - 3

    # (a) retail predictions identical with and without the B2B step; features untouched
    pd.testing.assert_frame_equal(features, features_before)
    retail_after = np.round(point_model.predict(f.model_input(future)), 1)
    assert (retail_after == retail_before).all()

    # (b) totals per (store, category, day): with - without = B2B units; other keys identical
    retail = future[["sale_date", "store_id", "product_id", "category", "region", "discount_pct"]].copy()
    retail.insert(5, "demand_type", f.DEMAND_RETAIL)
    retail["forecast_units"] = retail_before
    retail["model_version"] = 1
    b2b_rows = f.b2b_forecast_rows(b2b, fixture_tables["stores"], list(retail.columns), {"model_version": 1})
    keys = ["store_id", "category", "sale_date"]
    without = retail.groupby(keys)["forecast_units"].sum()
    with_b2b = pd.concat([retail, b2b_rows], ignore_index=True).groupby(keys)["forecast_units"].sum()
    assert with_b2b.index.equals(without.index)
    diff = (with_b2b - without)
    expected = b2b.set_index(keys)["b2b_units"].reindex(diff.index, fill_value=0.0)
    assert (diff - expected).abs().max() <= 0.1
    untouched = expected == 0
    assert (with_b2b[untouched] == without[untouched]).all()
    assert (expected > 0).sum() == f.HORIZON - 3


# --------------------------------------------------------------------------------------------
# T035-T036: backtest comparison (FR-018, US3-1..3, SC-002) and no leakage
# --------------------------------------------------------------------------------------------

def backtest_rows(backtest_split, point_model):
    _, test, cutoff = backtest_split
    test = test.copy()
    test["forecast"] = point_model.predict(f.model_input(test))
    return test, cutoff


def test_backtest_comparison_groups_and_exact_equality(backtest_split, point_model):
    test, cutoff = backtest_rows(backtest_split, point_model)
    ws, we = cutoff + pd.Timedelta(days=1), cutoff + pd.Timedelta(days=f.HORIZON)
    used, _ = f.prepare_contracts(
        opps(contract(1, store_id="S1", category="Food", monthly_value=620.0, closed_date=str(cutoff.date()),
                      start_date=str(ws.date()))),
        pd.DataFrame({"store_id": ["S1", "S2"]}),
        pd.DataFrame({"category": ["Food", "Drink"], "price": [2.0, 2.0], "source": ["list", "list"]}), ws, we)
    b2b = f.b2b_known_units(used, ws, we)
    out = f.b2b_backtest_comparison(test, b2b)

    for group in ("all", "with_contracts", "without_contracts"):
        for kind in ("with", "without"):
            assert f"b2b_wape_{group}_{kind}" in out and f"b2b_bias_{group}_{kind}" in out
    assert out["b2b_stores_all"] == 2 and out["b2b_stores_with_contracts"] == 1
    assert out["b2b_stores_without_contracts"] == 1
    # Stores without contracts are unchanged, exactly (SC-002)
    assert out["b2b_wape_without_contracts_with"] == out["b2b_wape_without_contracts_without"]
    assert out["b2b_bias_without_contracts_with"] == out["b2b_bias_without_contracts_without"]

    # Reference values at store x category x day
    agg = test.groupby(["sale_date", "store_id", "category"])[[f.TARGET, "forecast"]].sum().reset_index()
    s2 = agg[agg["store_id"] == "S2"]
    assert out["b2b_wape_without_contracts_without"] == f.wape(s2[f.TARGET], s2["forecast"])
    s1 = agg[agg["store_id"] == "S1"].merge(b2b, on=["sale_date", "store_id", "category"], how="left")
    s1_with = s1["forecast"] + s1["b2b_units"].fillna(0.0)
    assert out["b2b_bias_with_contracts_with"] == pytest.approx(f.bias(s1[f.TARGET], s1_with))
    assert out["b2b_bias_with_contracts_with"] > out["b2b_bias_with_contracts_without"]
    assert out["b2b_wape_all_without"] == pytest.approx(f.wape(agg[f.TARGET], agg["forecast"]))


def test_backtest_comparison_group_is_defined_by_b2b_rows(backtest_split, point_model):
    """Deviation D1: a store whose contract is excluded or rounds to 0 units is in without_contracts."""
    test, cutoff = backtest_rows(backtest_split, point_model)
    ws, we = cutoff + pd.Timedelta(days=1), cutoff + pd.Timedelta(days=f.HORIZON)
    prices = pd.DataFrame({"category": ["Food", "Drink"], "price": [2.0, float("nan")],
                           "source": ["list", "missing"]})
    used, counts = f.prepare_contracts(
        opps(contract(1, store_id="S1", category="Food", monthly_value=0.01, closed_date=str(cutoff.date()),
                      start_date=str(ws.date())),                     # rounds to 0 units every day
             contract(2, store_id="S2", category="Drink", closed_date=str(cutoff.date()),
                      start_date=str(ws.date()))),                    # active but excluded: no_price
        pd.DataFrame({"store_id": ["S1", "S2"]}), prices, ws, we)
    b2b = f.b2b_known_units(used, ws, we)
    assert counts["no_price"] == 1 and counts["used"] == 1 and b2b.empty
    out = f.b2b_backtest_comparison(test, b2b)
    assert out["b2b_stores_with_contracts"] == 0 and out["b2b_stores_without_contracts"] == 2
    # A group with no stores has its metrics omitted, not NaN
    assert not any(k.startswith(("b2b_wape_with_contracts", "b2b_bias_with_contracts")) for k in out)
    assert out["b2b_wape_all_with"] == out["b2b_wape_all_without"]


def test_backtest_comparison_custom_pred_col(backtest_split, point_model):
    test, _ = backtest_rows(backtest_split, point_model)
    test = test.rename(columns={"forecast": "pred"})
    empty = f.b2b_known_units(prepare()[0], WS, WE)
    out = f.b2b_backtest_comparison(test, empty, pred_col="pred")
    assert out["b2b_stores_with_contracts"] == 0
    assert out["b2b_wape_all_with"] == out["b2b_wape_all_without"]


def test_backtest_no_leakage():
    cutoff = D("2026-11-02")
    ws, we = cutoff + pd.Timedelta(days=1), cutoff + pd.Timedelta(days=f.HORIZON)
    sales = make_sales(price_end="2026-11-30", days=60)
    prices = f.category_prices(sales, make_products(), price_end=cutoff)
    # Changing sales after the cutoff does not change the price
    later = sales["sale_date"] > cutoff
    changed = sales.copy()
    changed.loc[later, "net_revenue"] *= 10
    pd.testing.assert_frame_equal(prices, f.category_prices(changed, make_products(), price_end=cutoff))
    assert (prices["window_end"] == cutoff).all()

    rows = opps(contract(1, closed_date="2026-11-01", start_date="2026-11-05"),
                contract(2, store_id="S2", closed_date="2026-11-03", start_date="2026-11-05"))  # closed after cutoff
    used, counts = f.prepare_contracts(rows, make_stores(), prices, ws, we, cutoff=cutoff)
    assert counts["after_cutoff"] == 1 and counts["used"] == 1
    b2b = f.b2b_known_units(used, ws, we)
    assert set(b2b["store_id"]) == {"S1"}
