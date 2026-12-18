"""Guards against look-ahead leaks in the forecast features (every sales-derived feature lags >= HORIZON)."""
import re

import numpy as np
import pandas as pd
import pytest

from forecast_lib import HORIZON, LAGS, NUMERIC, TARGET, _discounts, add_features, build_panel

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


def _discounts_reference(panel, promotions):
    """The original loop: test every promotion against every row. Slow, obviously correct."""
    out = np.zeros(len(panel))
    dates = panel["sale_date"].values
    for pr in promotions.itertuples():
        mask = (
            (panel["product_id"].values == pr.product_id)
            & (dates >= np.datetime64(pd.Timestamp(pr.start_date)))
            & (dates <= np.datetime64(pd.Timestamp(pr.end_date)))
        )
        if isinstance(pr.region, str) and pr.region:
            mask &= panel["region"].values == pr.region
        out[mask] = np.maximum(out[mask], pr.discount_pct)
    return out


def test_vectorized_discounts_match_the_loop_on_overlapping_promotions():
    rng = np.random.default_rng(3)
    days = pd.date_range("2026-01-01", periods=60)
    panel = pd.DataFrame(
        [(d, p, r) for d in days for p in ["P1", "P2", "P3"] for r in ["AMBA", "Centro", "Cuyo"]],
        columns=["sale_date", "product_id", "region"],
    )
    rows = []
    for i in range(40):
        start = days[int(rng.integers(0, 55))]
        rows.append({
            "promo_id": f"PR{i}", "product_id": rng.choice(["P1", "P2", "P3", "P9"]),
            "region": rng.choice(["AMBA", "Centro", "", None]), "start_date": start.date().isoformat(),
            "end_date": (start + pd.Timedelta(days=int(rng.integers(0, 12)))).date().isoformat(),
            "discount_pct": float(rng.choice([5, 10, 15, 20, 30])),
        })
    promotions = pd.DataFrame(rows)
    np.testing.assert_array_equal(_discounts(panel, promotions), _discounts_reference(panel, promotions))


def test_discounts_without_promotions_are_zero():
    panel = pd.DataFrame({"sale_date": pd.date_range("2026-01-01", periods=3), "product_id": "P1", "region": "AMBA"})
    promotions = pd.DataFrame(columns=["promo_id", "product_id", "region", "start_date", "end_date", "discount_pct"])
    assert (_discounts(panel, promotions) == 0).all()


def test_rolling_means_match_a_per_series_rolling_window(stores, products, sales, promotions):
    panel = build_panel(sales, stores, products, promotions)
    feats = add_features(panel)
    shifted = panel.groupby(["store_id", "product_id"], sort=False)[TARGET].shift(HORIZON)
    expected = shifted.groupby([panel["store_id"], panel["product_id"]]).transform(lambda s: s.rolling(28, min_periods=7).mean())
    pd.testing.assert_series_equal(feats["mean_28_lag28"], expected, check_names=False)
    expected7 = shifted.groupby([panel["store_id"], panel["product_id"]]).transform(lambda s: s.rolling(7, min_periods=3).mean())
    pd.testing.assert_series_equal(feats["mean_7_lag28"], expected7, check_names=False)
