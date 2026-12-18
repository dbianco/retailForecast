"""Guards against look-ahead leaks in the forecast features (every sales-derived feature lags >= HORIZON)."""
import re

import numpy as np
import pandas as pd
import pytest

from forecast_lib import HORIZON, LAGS, NUMERIC, TARGET, add_features, build_panel

SALES_DERIVED = [c for c in NUMERIC if c.startswith("lag_") or c.startswith("mean_")]


def _series_panel(n_days: int = 120) -> pd.DataFrame:
    """One store x product with units equal to the day index (0, 1, 2, ...), so shifts are easy to verify."""
    dates = pd.date_range("2026-01-01", periods=n_days, freq="D")
    return pd.DataFrame({
        "sale_date": dates,
        "store_id": "S01",
        "product_id": "P001",
        TARGET: np.arange(n_days, dtype=float),
    })


def test_sales_derived_features_are_found():
    assert {f"lag_{n}" for n in LAGS} <= set(SALES_DERIVED)
    assert "mean_28_lag28" in SALES_DERIVED and "mean_7_lag28" in SALES_DERIVED


def test_every_lag_feature_looks_back_at_least_the_horizon():
    for name in SALES_DERIVED:
        lag = int(re.search(r"lag_?(\d+)$", name).group(1))
        assert lag >= HORIZON, f"{name} looks back only {lag} days, below the horizon of {HORIZON}"


@pytest.mark.parametrize("lag", LAGS)
def test_lag_value_is_the_target_n_days_earlier(lag):
    feats = add_features(_series_panel(400)).reset_index(drop=True)
    row = feats.iloc[lag + 5]
    assert row[f"lag_{lag}"] == row[TARGET] - lag
    assert feats[f"lag_{lag}"].iloc[:lag].isna().all()


def test_rolling_means_end_at_the_horizon_lag():
    feats = add_features(_series_panel(120)).reset_index(drop=True)
    t = 80
    # mean_7_lag28 at day t is the mean of days t-34 .. t-28; mean_28_lag28 is days t-55 .. t-28
    assert feats.loc[t, "mean_7_lag28"] == pytest.approx(np.mean(np.arange(t - 34, t - 27)))
    assert feats.loc[t, "mean_28_lag28"] == pytest.approx(np.mean(np.arange(t - 55, t - 27)))


def test_features_ignore_sales_inside_the_horizon():
    """Changing the target on day d must not change any feature on a day before d + HORIZON."""
    base = _series_panel(400)
    changed = base.copy()
    d = 200
    changed.loc[d, TARGET] = 1e6
    f0 = add_features(base).reset_index(drop=True)
    f1 = add_features(changed).reset_index(drop=True)
    cols = SALES_DERIVED
    pd.testing.assert_frame_equal(f0.loc[: d + HORIZON - 1, cols], f1.loc[: d + HORIZON - 1, cols])
    assert not f0.loc[d + HORIZON, cols].equals(f1.loc[d + HORIZON, cols])


def test_features_on_fixture_panel(stores, products, sales, promotions):
    feats = add_features(build_panel(sales, stores, products, promotions))
    assert len(feats) == (120 + HORIZON) * 2 * 3
    # lag_28 needs 28 days of history: the first 28 days per series have none
    first_days = feats.groupby(["store_id", "product_id"]).head(HORIZON)
    assert first_days["lag_28"].isna().all()


def test_generator_and_forecast_share_one_holiday_list():
    import calendar_constants
    import forecast_lib
    import generate_data_lib

    assert forecast_lib.HOLIDAYS is calendar_constants.HOLIDAYS
    assert generate_data_lib.HOLIDAYS is calendar_constants.HOLIDAYS
