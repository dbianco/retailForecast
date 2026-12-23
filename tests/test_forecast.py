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
