import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import forecast_lib as f


def test_panel_and_cutoff():
    stores = pd.DataFrame(dict(store_id=["a", "b"], region="R", store_format="S"))
    products = pd.DataFrame(dict(product_id=["x", "y", "z"], category="food"))
    dates = pd.date_range("2025-01-01", periods=120)
    sales = pd.DataFrame(
        dict(sale_date=dates, store_id="a", product_id="x", units_sold=range(120))
    )
    panel = f.build_panel(sales, stores, products, pd.DataFrame())
    assert len(panel) == 6 * 148
    assert panel.loc[panel.sale_date > dates[-1], f.TARGET].isna().all()
    assert (
        panel.loc[(panel.store_id == "b") & (panel.sale_date <= dates[-1]), f.TARGET]
        == 0
    ).all()
    before = f.add_features(panel).iloc[119]
    assert before.lag_28 == 91
    panel.loc[panel.sale_date >= dates[-27], f.TARGET] = 999
    pd.testing.assert_series_equal(
        before[f.FEATURES], f.add_features(panel).iloc[119][f.FEATURES]
    )
    assert min(f.LAGS) >= 28


def test_metrics():
    assert f.wape([4, 6], [5, 4]) == pytest.approx(0.3)
    assert f.bias([4, 6], [5, 4]) == pytest.approx(-0.1)


def test_generator(tmp_path):
    script = Path(__file__).resolve().parents[1] / "src/01_generate_data.py"
    a, b = tmp_path / "a", tmp_path / "b"
    for folder in (a, b):
        subprocess.run([sys.executable, str(script), str(folder)], check=True)
    files = sorted(a.rglob("*.csv"))
    assert len(files) == 27
    inventory = pd.read_csv(a / "inventory/stock.csv")
    assert inventory.stockout.any()
    assert (
        (inventory.loc[inventory.stockout, ["closing_stock", "units_sold"]] == 0)
        .all()
        .all()
    )
    assert (inventory[["delivery", "closing_stock"]] >= 0).all().all()
    previous = inventory.groupby(["store_id", "product_id"]).closing_stock.shift(
        fill_value=0
    )
    assert (
        previous + inventory.delivery - inventory.units_sold == inventory.closing_stock
    ).all()
    for path in files:
        assert path.read_bytes() == (b / path.relative_to(a)).read_bytes()
    for name, count in [("stores", 12), ("products", 40), ("promotions", 192)]:
        assert len(pd.read_csv(a / name / (name + ".csv"))) == count
    sales = pd.concat(pd.read_csv(path) for path in (a / "sales").glob("*.csv"))
    assert len(sales) == 335520
    assert (sales.store_id.isna() | (sales.units_sold < 0)).sum() == 335
