import pandas as pd
import pytest

import forecast_lib as f


@pytest.fixture
def panel():
    stores = pd.DataFrame(dict(store_id=["A", "B"], region="R", store_format="S"))
    products = pd.DataFrame(dict(product_id=["X", "Y", "Z"], category="Food"))
    days = pd.date_range("2025-01-01", periods=120)
    sales = pd.DataFrame(
        dict(sale_date=days, store_id="A", product_id="X", units_sold=range(120))
    )
    return f.build_panel(sales.drop(index=60), stores, products, pd.DataFrame())


def test_grid_and_missing_days(panel):
    assert len(panel) == 2 * 3 * (120 + 28)
    assert not panel.duplicated(["store_id", "product_id", "sale_date"]).any()
    history = panel[panel.sale_date <= "2025-04-30"]
    assert len(history) == 720
    assert history[f.TARGET].notna().all()
    assert (history.loc[history.sale_date == "2025-03-02", f.TARGET] == 0).all()
    assert (history.loc[history.store_id == "B", f.TARGET] == 0).all()
    assert panel.loc[panel.sale_date > "2025-04-30", f.TARGET].isna().all()


def test_no_recent_sales_leak_into_features(panel):
    day = pd.Timestamp("2025-04-30")
    target = panel.sale_date == day
    original = f.add_features(panel)
    assert (
        original.loc[
            target & (panel.product_id == "X") & (panel.store_id == "A"), "lag_28"
        ].item()
        == 91
    )
    assert f.HORIZON == 28 and min(f.LAGS) >= 28
    panel.loc[panel.sale_date > day - pd.Timedelta(days=28), f.TARGET] = 999
    pd.testing.assert_frame_equal(
        original.loc[target, f.FEATURES], f.add_features(panel).loc[target, f.FEATURES]
    )


@pytest.mark.parametrize("prediction, expected_bias", [([5, 4], -0.1), ([3, 8], 0.1)])
def test_metrics(prediction, expected_bias):
    assert f.wape([4, 6], prediction) == pytest.approx(0.3)
    assert f.bias([4, 6], prediction) == pytest.approx(expected_bias)
