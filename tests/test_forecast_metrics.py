import pandas as pd
import pytest

from forecast_lib import TARGET, accuracy_table, bias, wape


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
