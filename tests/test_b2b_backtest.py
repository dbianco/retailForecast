"""Backtest with and without the known B2B units (US4): both WAPEs per group, and the guard for stores without contracts."""
import math

import pandas as pd
import pytest

from forecast_lib import (
    append_b2b_columns,
    backtest_b2b_metrics,
    contracts_known_at,
    finite_metrics,
    no_contract_violations,
    wape,
)


def backtest_frame():
    rows = []
    for store in ("S04", "S05"):          # S04 has a contract, S05 does not
        for day in pd.date_range("2026-11-03", periods=4):
            rows.append((store, "P1", day, 10.0 if store == "S04" else 8.0, 8.0))
    return pd.DataFrame(rows, columns=["store_id", "product_id", "sale_date", "units_sold", "forecast"])


def units_for_s04(per_day):
    days = pd.date_range("2026-11-03", periods=4)
    return pd.DataFrame({"store_id": "S04", "product_id": "P1", "category": "Dairy", "sale_date": days, "b2b_units": per_day})


def test_stores_without_contracts_have_identical_wape_in_both_columns():
    m = backtest_b2b_metrics(backtest_frame(), units_for_s04(5.0), contract_stores=["S04"])
    assert m["wape_retail_only_no_contract_stores"] == m["wape_with_b2b_no_contract_stores"] == pytest.approx(0.0)


def test_contract_stores_change_when_actuals_have_no_contract_purchases():
    m = backtest_b2b_metrics(backtest_frame(), units_for_s04(5.0), contract_stores=["S04"])
    assert m["wape_retail_only_contract_stores"] == pytest.approx(wape([10] * 4, [8] * 4))
    assert m["wape_with_b2b_contract_stores"] == pytest.approx(wape([10] * 4, [13] * 4))
    assert m["wape_with_b2b_contract_stores"] > m["wape_retail_only_contract_stores"]


def test_overall_numbers_combine_both_groups():
    m = backtest_b2b_metrics(backtest_frame(), units_for_s04(2.0), contract_stores=["S04"])
    actual = [10] * 4 + [8] * 4
    assert m["wape_retail_only"] == pytest.approx(wape(actual, [8] * 8))
    assert m["wape_with_b2b"] == pytest.approx(wape(actual, [10] * 4 + [8] * 4))


def test_a_group_without_rows_is_nan_and_dropped_by_finite_metrics():
    m = backtest_b2b_metrics(backtest_frame(), units_for_s04(5.0), contract_stores=[])
    assert math.isnan(m["wape_retail_only_contract_stores"])
    assert "wape_with_b2b_contract_stores" not in finite_metrics(m)


def test_regression_guard_counts_contract_less_rows_whose_total_differs():
    frame = append_b2b_columns(backtest_frame().rename(columns={"forecast": "forecast_units"}), units_for_s04(5.0))
    assert no_contract_violations(frame, contract_stores=["S04"]) == 0
    frame.loc[frame["store_id"] == "S05", "forecast_total"] += 1.0
    assert no_contract_violations(frame, contract_stores=["S04"]) == 4


def test_only_contracts_known_at_the_cutoff_are_used():
    contracts = pd.DataFrame({"opportunity_id": [1, 2, 3], "closed_date": ["2026-11-01", "2026-11-02", "2026-11-03"]})
    assert list(contracts_known_at(contracts, "2026-11-02")["opportunity_id"]) == [1, 2]
    assert contracts_known_at(contracts.assign(closed_date=[None, None, None]), "2026-11-30").empty
