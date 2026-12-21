import math

import numpy as np
import pandas as pd
import pytest

from forecast_lib import (
    TARGET,
    accuracy_table,
    add_features,
    build_panel,
    enforce_interval,
    interval_coverage,
    model_input,
    train_model,
)


def test_enforce_interval_orders_crossed_inputs():
    low, high = enforce_interval([10.0, 10.0], [12.0, 3.0], [8.0, 20.0])
    assert list(low) == [10.0, 3.0]
    assert list(high) == [10.0, 20.0]


def test_enforce_interval_never_returns_negative_low():
    low, _ = enforce_interval([0.4], [-2.0], [3.0])
    assert low[0] == 0.0


def test_enforce_interval_does_not_change_point_forecast():
    forecast = np.array([5.04, 7.26])
    before = forecast.copy()
    enforce_interval(forecast, [1.0, 9.0], [4.0, 12.0])
    assert (forecast == before).all()


def test_enforce_interval_rounding_keeps_inequality_exact():
    forecast = [5.04, 2.26]
    low, high = enforce_interval(forecast, [5.04, 2.26], [5.04, 2.26])
    rounded = np.round(forecast, 1)
    assert (low <= rounded).all() and (rounded <= high).all()


def test_enforce_interval_zero_width_on_sparse_series():
    low, high = enforce_interval([0.0], [0.0], [0.0])
    assert low[0] == 0.0 and high[0] == 0.0


def test_interval_coverage_bounds_are_inclusive():
    assert interval_coverage([1, 3], [1, 1], [3, 3]) == 1.0


def test_interval_coverage_all_outside_is_zero():
    assert interval_coverage([10, 0], [1, 1], [3, 3]) == 0.0


def test_interval_coverage_empty_input_is_nan():
    assert math.isnan(interval_coverage([], [], []))


def test_accuracy_table_reports_interval_columns_per_pair():
    test = pd.DataFrame({
        "store_id": ["S1"] * 3 + ["S2"] * 3, "product_id": ["P1"] * 6, "category": ["c"] * 6,
        TARGET: [1, 2, 9, 1, 1, 1], "forecast": [2.0] * 6,
        "p10": [0.0] * 6, "p90": [4.0] * 3 + [1.0] * 3,
    })
    out = accuracy_table(test, p10_col="p10", p90_col="p90").set_index("store_id")
    assert out.loc["S1", "interval_coverage"] == pytest.approx(2 / 3)
    assert out.loc["S2", "interval_coverage"] == 1.0
    assert out.loc["S1", "mean_interval_width"] == 4.0
    assert out.loc["S2", "mean_interval_width"] == 1.0


def test_quantile_models_give_wider_range_for_the_more_volatile_series():
    rng = np.random.default_rng(0)
    days = pd.date_range("2024-01-01", periods=700, freq="D")
    sales = []
    for product, spread in (("P_CALM", 1), ("P_WILD", 12)):
        units = np.clip(20 + rng.normal(0, spread, len(days)), 0, None).round()
        sales.append(pd.DataFrame({"sale_date": days, "store_id": "S1", "product_id": product, "units_sold": units}))
    stores = pd.DataFrame({"store_id": ["S1"], "region": ["r"], "store_format": ["f"]})
    products = pd.DataFrame({"product_id": ["P_CALM", "P_WILD"], "category": ["c", "c"]})
    promos = pd.DataFrame(columns=["product_id", "region", "start_date", "end_date", "discount_pct"])
    feats = add_features(build_panel(pd.concat(sales), stores, products, promos))
    known = feats[feats[TARGET].notna() & feats["lag_49"].notna()]
    fast = dict(max_iter=60, min_samples_leaf=20)
    low = train_model(known, quantile=0.1, **fast).predict(model_input(known))
    high = train_model(known, quantile=0.9, **fast).predict(model_input(known))
    width = pd.Series(high - low, index=known.index).groupby(known["product_id"]).mean()
    assert width["P_WILD"] > width["P_CALM"]
