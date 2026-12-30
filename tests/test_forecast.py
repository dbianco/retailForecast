"""Forecast library rules (FR-002, FR-003, FR-004) against tests/fixtures (data-model.md §1)."""
import math

import numpy as np
import pandas as pd
import pytest

import forecast_lib as f

LAST_SALE = pd.Timestamp("2025-04-30")
KEY = ["store_id", "product_id", "sale_date"]


def _cells(panel, store, product, start, end=None):
    end = end or start
    rows = panel[
        (panel.store_id == store)
        & (panel.product_id == product)
        & panel.sale_date.between(pd.Timestamp(start), pd.Timestamp(end))
    ]
    return rows[f.TARGET]


# --- panel: grid, zero-fill, empty horizon (FR-004) ---------------------------------


def test_panel_grid_and_date_range(panel):
    assert panel.sale_date.min() == pd.Timestamp("2025-01-01")
    assert panel.sale_date.max() == pd.Timestamp("2025-05-28")
    assert panel.sale_date.nunique() == 148
    assert len(panel) == 888
    assert not panel.duplicated(KEY).any()


def test_panel_history_is_zero_filled(panel):
    history = panel[panel.sale_date <= LAST_SALE]
    assert len(history) == 720
    assert history[f.TARGET].notna().all()
    assert (history[f.TARGET] == 0).sum() == 138


@pytest.mark.parametrize(
    "store, product, start, end, days",
    [
        ("S2", "P3", "2025-01-01", "2025-04-30", 120),  # pair that never sold
        ("S1", "P1", "2025-03-02", None, 1),  # whole calendar day missing
        ("S1", "P2", "2025-03-02", None, 1),
        ("S1", "P3", "2025-03-02", None, 1),
        ("S2", "P1", "2025-03-02", None, 1),
        ("S2", "P2", "2025-03-02", None, 1),
        ("S1", "P2", "2025-02-10", "2025-02-12", 3),  # multi-day gap in one pair
        ("S2", "P1", "2025-04-21", "2025-04-30", 10),  # pair ends before global last sale
    ],
)
def test_panel_deliberate_gaps_are_zero(panel, store, product, start, end, days):
    cells = _cells(panel, store, product, start, end)
    assert len(cells) == days
    assert (cells == 0).all()


def test_panel_forecast_days_are_empty(panel):
    future = panel[panel.sale_date > LAST_SALE]
    assert len(future) == 168
    assert future[f.TARGET].isna().all()


# --- 28-day look-back (FR-002) -----------------------------------------------------


def test_lags_never_look_inside_horizon():
    assert f.HORIZON == 28
    assert min(f.LAGS) >= f.HORIZON


@pytest.mark.parametrize("day, expected", [("2025-04-30", 92), ("2025-05-28", 120)])
def test_lag_28_values(features, day, expected):
    row = features[
        (features.store_id == "S1")
        & (features.product_id == "P1")
        & (features.sale_date == pd.Timestamp(day))
    ]
    assert row["lag_28"].item() == expected


@pytest.mark.parametrize("day", ["2025-01-29", "2025-04-30", "2025-05-28"])
def test_features_ignore_last_28_days(panel, features, day):
    day = pd.Timestamp(day)
    perturbed = panel.copy()
    window = (perturbed.sale_date > day - pd.Timedelta(days=f.HORIZON)) & (
        perturbed.sale_date <= day
    )
    perturbed.loc[window, f.TARGET] = 99_999
    on_day = features.sale_date == day
    assert on_day.sum() == 6
    pd.testing.assert_frame_equal(
        features.loc[on_day, f.FEATURES],
        f.add_features(perturbed).loc[on_day, f.FEATURES],
    )


# --- WAPE and bias (FR-003) ----------------------------------------------------------


@pytest.mark.parametrize(
    "actual, forecast, expected_wape, expected_bias",
    [
        ([4, 6], [5, 4], 0.3, -0.1),  # under-forecast
        ([4, 6], [3, 8], 0.3, 0.1),  # over-forecast
        ([4, 6], [4, 6], 0.0, 0.0),  # perfect
        ([0, 0], [1, 2], math.inf, math.inf),  # zero actuals
        ([0, 0], [0, 0], math.nan, math.nan),  # zero actuals and forecast
    ],
)
def test_wape_and_bias(actual, forecast, expected_wape, expected_bias):
    if sum(actual) == 0:
        with pytest.warns(RuntimeWarning):
            w = f.wape(actual, forecast)
        with pytest.warns(RuntimeWarning):
            b = f.bias(actual, forecast)
        for got, want in [(w, expected_wape), (b, expected_bias)]:
            if math.isnan(want):
                assert math.isnan(got)
            else:
                assert math.isinf(got) and got > 0
        return
    assert f.wape(actual, forecast) == pytest.approx(expected_wape)
    assert f.bias(actual, forecast) == pytest.approx(expected_bias)
    over = np.sum(forecast) - np.sum(actual)
    assert np.sign(f.bias(actual, forecast)) == np.sign(over)  # positive = over-forecast


# --- point model pinned before the interval work (FR-002, SC-003; research R8) -------------

POINT_PRED_SUM = 2932.9870478711055
POINT_PRED_MIN = 0.01655502390454787
POINT_PRED_MAX = 88.98936147219251
POINT_PRED_HEAD = [88.22837682581212, 88.98936147219251, 85.8594983101455, 7.089325569588763, 87.9573519663597]


def test_point_model_unchanged(backtest_split, point_model):
    _, test, _ = backtest_split
    pred = point_model.predict(f.model_input(test))
    assert len(pred) == len(test) == 168
    assert float(pred.sum()) == pytest.approx(POINT_PRED_SUM, rel=1e-9)
    assert float(pred.min()) == pytest.approx(POINT_PRED_MIN, rel=1e-9)
    assert float(pred.max()) == pytest.approx(POINT_PRED_MAX, rel=1e-9)
    assert [float(x) for x in pred[:5]] == pytest.approx(POINT_PRED_HEAD, rel=1e-9)
    assert f.DEFAULT_PARAMS == dict(
        loss="poisson", learning_rate=0.08, max_iter=400, max_leaf_nodes=63,
        min_samples_leaf=40, l2_regularization=1.0, random_state=42,
    )


# --- quantile models (FR-001, FR-003) ------------------------------------------------------


@pytest.mark.parametrize("key, level", [("p10", 0.1), ("p90", 0.9)])
def test_quantile_model_predicts_every_row(backtest_split, quantile_models, key, level):
    _, test, _ = backtest_split
    model = quantile_models[key]
    pred = model.predict(f.model_input(test))
    assert pred.shape == (len(test),)
    assert np.isfinite(pred).all()
    regressor = model.named_steps["model"]
    assert regressor.loss == "quantile"
    assert regressor.quantile == level
    assert list(model.feature_names_in_) == f.FEATURES


def test_quantile_constants():
    assert (f.QUANTILE_LOW, f.QUANTILE_HIGH) == (0.1, 0.9)
    assert f.COVERAGE_TARGET == (0.75, 0.85)
    assert f.QUANTILE_PARAMS == {**f.DEFAULT_PARAMS, "loss": "quantile"}
    assert "quantile" not in f.QUANTILE_PARAMS


def test_quantile_model_is_reproducible(backtest_split, quantile_models):
    train, test, _ = backtest_split
    again = f.train_quantile_model(train, f.QUANTILE_HIGH)
    X = f.model_input(test)
    np.testing.assert_array_equal(again.predict(X), quantile_models["p90"].predict(X))


@pytest.mark.parametrize("level", [0, 1, -0.1, 1.5])
def test_quantile_model_rejects_invalid_level(backtest_split, level):
    train, _, _ = backtest_split
    with pytest.raises(ValueError):
        f.train_quantile_model(train, level)


# --- order_intervals: ordering, floor, crossed count (FR-004, FR-006; R2, R3) --------------


def test_order_intervals_fixes_crossings_and_negatives():
    low = [5.0, 1.0, -2.0, 1.0, -1.0, 2.0]
    point = [4.0, 3.0, 2.0, 3.0, -0.5, 2.0]
    high = [6.0, 2.0, 4.0, -1.0, -0.2, 2.0]
    out, crossed = f.order_intervals(low, point, high)
    assert list(out.columns) == ["forecast_p10", "forecast_units", "forecast_p90"]
    lo, pt, hi = (out[c].to_numpy() for c in out.columns)
    assert (lo >= 0).all() and (lo <= pt).all() and (pt <= hi).all()
    np.testing.assert_array_equal(pt, [4.0, 3.0, 2.0, 3.0, 0.0, 2.0])  # point only floored and rounded
    np.testing.assert_array_equal(lo, [4.0, 1.0, 0.0, 1.0, 0.0, 2.0])
    np.testing.assert_array_equal(hi, [6.0, 3.0, 4.0, 3.0, 0.0, 2.0])
    # row 0: low > point; row 1: high < point; row 3: negative high < point.
    # Row 2 (negative low only) and row 4 (all negative, equal after the floor) are floor-only.
    assert crossed == 3


def test_order_intervals_rejects_unequal_lengths():
    with pytest.raises(ValueError):
        f.order_intervals([1.0, 2.0], [1.0, 2.0, 3.0], [1.0, 2.0])
    with pytest.raises(ValueError):
        f.order_intervals([1.0], [1.0], [1.0, 2.0])


def test_order_intervals_rounding_edges():
    point = pd.Series([0.05, 0.05, 0.05, 2.25, 0.04], index=[10, 11, 12, 13, 14])
    low = [0.04, 0.05, 0.06, 2.26, 0.0]
    high = [0.06, 0.04, 0.05, 2.24, 0.06]
    out, _ = f.order_intervals(low, point, high)
    assert list(out.index) == [10, 11, 12, 13, 14]
    lo, pt, hi = (out[c].to_numpy() for c in ["forecast_p10", "forecast_units", "forecast_p90"])
    assert (lo <= pt).all() and (pt <= hi).all()  # equal values allowed
    for col in out.columns:
        np.testing.assert_array_equal(out[col].to_numpy(), np.round(out[col].to_numpy(), 1))
    np.testing.assert_array_equal(pt, np.round(point.to_numpy(), 1))


def test_order_intervals_keeps_point_forecast(backtest_split, point_model, quantile_models):
    """US1-5: forecast_units is exactly what the notebook writes today with `.round(1)`."""
    _, test, _ = backtest_split
    X = f.model_input(test)
    point = point_model.predict(X)
    out, _ = f.order_intervals(quantile_models["p10"].predict(X), point, quantile_models["p90"].predict(X))
    expected = np.round(point, 1)
    assert (out["forecast_units"].to_numpy() == expected).all()
    assert (out["forecast_units"].to_numpy() == pd.Series(point).round(1).to_numpy()).all()


def test_fixture_end_to_end_intervals(backtest_split, point_model, quantile_models):
    """US1 independent test: every fixture row is 0 <= p10 <= point <= p90 with one decimal."""
    _, test, _ = backtest_split
    X = f.model_input(test)
    out, crossed = f.order_intervals(
        quantile_models["p10"].predict(X), pd.Series(point_model.predict(X), index=test.index),
        quantile_models["p90"].predict(X),
    )
    assert len(out) == len(test) and (out.index == test.index).all()
    assert out.notna().all().all()
    assert (out["forecast_p10"] >= 0).all()
    assert (out["forecast_p10"] <= out["forecast_units"]).all()
    assert (out["forecast_units"] <= out["forecast_p90"]).all()
    for col in out.columns:
        np.testing.assert_array_equal(out[col].to_numpy(), np.round(out[col].to_numpy(), 1))
    assert 0 <= crossed <= len(test)


# --- interval coverage and warning (FR-009, FR-012; R6) ------------------------------------


def test_interval_coverage_known_inputs():
    low = [1.0] * 10
    high = [3.0] * 10
    actual = [2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 3.0, 4.0]  # 8 inside, 1 on the boundary, 1 above
    got = f.interval_coverage(actual, low, high)
    assert set(got) == {"coverage", "share_below", "share_above"}
    assert got["coverage"] == pytest.approx(0.9)
    assert got["share_below"] == 0.0
    assert got["share_above"] == pytest.approx(0.1)
    assert got["coverage"] + got["share_below"] + got["share_above"] == pytest.approx(1.0)


def test_interval_coverage_zero_sales_and_shares():
    got = f.interval_coverage([0.0, 0.0, 5.0, 1.0], [0.0, 0.5, 1.0, 1.0], [1.0, 1.0, 4.0, 1.0])
    # row 0: 0 actual with 0 low is inside; row 1 below; row 2 above; row 3 on both boundaries
    assert got == pytest.approx({"coverage": 0.5, "share_below": 0.25, "share_above": 0.25})
    assert sum(got.values()) == pytest.approx(1.0)
    assert all(isinstance(v, float) for v in got.values())


def test_interval_coverage_rejects_bad_input():
    with pytest.raises(ValueError):
        f.interval_coverage([], [], [])
    with pytest.raises(ValueError):
        f.interval_coverage([1.0, 2.0], [0.0], [3.0, 3.0])
    with pytest.raises(ValueError):
        f.interval_coverage([1.0], [0.0], [3.0, 3.0])


@pytest.mark.parametrize("coverage, pct", [(0.74, "74.0%"), (0.86, "86.0%"), (0.714, "71.4%")])
def test_coverage_warning_outside_band(coverage, pct):
    text = f.coverage_warning(coverage)
    assert isinstance(text, str)
    assert pct in text
    assert "75" in text and "85%" in text


@pytest.mark.parametrize("coverage", [0.75, 0.8, 0.85])
def test_coverage_warning_inside_band(coverage):
    assert f.coverage_warning(coverage) is None


def test_coverage_warning_custom_target():
    assert f.coverage_warning(0.95, target=(0.9, 0.99)) is None
    assert "90" in f.coverage_warning(0.5, target=(0.9, 0.99))
