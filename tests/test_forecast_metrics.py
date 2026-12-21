import math

import pandas as pd
import pytest

from forecast_lib import TARGET, accuracy_table, bias, finite_metrics, should_promote, wape


def test_wape_is_total_absolute_error_over_total_actual():
    # errors: 10, 10 -> 20 / 100
    assert wape([40, 60], [50, 50]) == pytest.approx(0.20)


def test_wape_counts_over_and_under_forecasts_alike():
    assert wape([100], [80]) == pytest.approx(0.20)
    assert wape([100], [120]) == pytest.approx(0.20)


def test_bias_is_positive_when_over_forecasting():
    assert bias([100, 100], [120, 130]) == pytest.approx(0.25)


def test_bias_is_negative_when_under_forecasting():
    assert bias([100, 100], [60, 80]) == pytest.approx(-0.30)


def test_bias_cancels_opposite_errors_but_wape_does_not():
    actual, forecast = [50, 50], [60, 40]
    assert bias(actual, forecast) == pytest.approx(0.0)
    assert wape(actual, forecast) == pytest.approx(0.20)


def test_perfect_forecast_has_zero_error():
    assert wape([5, 7, 9], [5, 7, 9]) == 0.0
    assert bias([5, 7, 9], [5, 7, 9]) == 0.0


def test_accuracy_table_lists_worst_series_first():
    test = pd.DataFrame({
        "store_id": ["S01", "S01", "S02", "S02"],
        "product_id": ["P001", "P001", "P001", "P001"],
        "category": ["Beverages"] * 4,
        TARGET: [10.0, 10.0, 10.0, 10.0],
        "forecast": [10.0, 10.0, 5.0, 15.0],
    })
    table = accuracy_table(test)
    assert list(table["store_id"]) == ["S02", "S01"]
    assert table.loc[0, "wape"] == pytest.approx(0.5)
    assert table.loc[0, "bias"] == pytest.approx(0.0)


def test_should_promote_without_a_champion_or_a_known_champion_wape():
    assert should_promote(0.30, None)
    assert should_promote(0.30, float("nan"))


def test_should_promote_respects_the_tolerance():
    assert should_promote(0.29, 0.30)
    assert should_promote(0.305, 0.30)       # 1.7 % worse: inside the 2 % tolerance
    assert not should_promote(0.32, 0.30)    # 6.7 % worse
    assert should_promote(0.32, 0.30, tolerance=0.10)


def test_should_promote_never_promotes_an_unusable_candidate():
    assert not should_promote(float("nan"), 0.30)
    assert not should_promote(float("nan"), None)
    assert not should_promote(None, 0.30)


def test_wape_and_bias_are_nan_when_there_were_no_actual_units():
    assert math.isnan(wape([0, 0], [3, 4]))
    assert math.isnan(bias([0, 0], [3, 4]))
    assert math.isnan(wape([], []))


def test_accuracy_table_keeps_zero_actual_series_last_with_nan():
    test = pd.DataFrame({
        "store_id": ["S01", "S01", "S02", "S02"],
        "product_id": ["P001"] * 4,
        "category": ["Beverages"] * 4,
        TARGET: [0.0, 0.0, 10.0, 10.0],
        "forecast": [4.0, 4.0, 5.0, 15.0],
    })
    table = accuracy_table(test)
    assert list(table["store_id"]) == ["S02", "S01"]
    assert math.isnan(table.loc[1, "wape"])


def test_finite_metrics_drops_nan():
    assert finite_metrics({"a": 0.2, "b": float("nan"), "c": 0.0}) == {"a": 0.2, "c": 0.0}


def test_accuracy_table_without_interval_columns_keeps_existing_columns():
    test = pd.DataFrame({"store_id": ["S1"], "product_id": ["P1"], "category": ["c"], TARGET: [4], "forecast": [5.0]})
    out = accuracy_table(test)
    assert list(out.columns) == ["store_id", "product_id", "category", "actual_units", "forecast_units", "wape", "bias"]
