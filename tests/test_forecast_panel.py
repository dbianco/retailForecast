import numpy as np
import pandas as pd

from forecast_lib import HORIZON, TARGET, build_panel


def _dims():
    stores = pd.DataFrame({"store_id": ["S01"], "region": ["AMBA"], "store_format": ["Street"]})
    products = pd.DataFrame({"product_id": ["P001"], "category": ["Beverages"]})
    promotions = pd.DataFrame(columns=["promo_id", "product_id", "region", "start_date", "end_date", "discount_pct"])
    return stores, products, promotions


def test_missing_days_are_zero_and_future_days_are_nan():
    stores, products, promotions = _dims()
    sales = pd.DataFrame({
        "sale_date": ["2026-01-01", "2026-01-02", "2026-01-05", "2026-01-06"],  # 3 and 4 January are missing
        "store_id": "S01",
        "product_id": "P001",
        TARGET: [5, 6, 7, 8],
    })
    panel = build_panel(sales, stores, products, promotions).set_index("sale_date")

    assert panel.loc["2026-01-03", TARGET] == 0.0
    assert panel.loc["2026-01-04", TARGET] == 0.0
    assert panel.loc["2026-01-05", TARGET] == 7
    # days after the last sale are the ones to forecast
    future = panel.loc["2026-01-07":]
    assert len(future) == HORIZON
    assert future[TARGET].isna().all()
    assert panel.loc[:"2026-01-06", TARGET].notna().all()


def test_series_with_no_sales_on_some_days_still_get_a_full_grid():
    stores, products, promotions = _dims()
    stores = pd.concat([stores, pd.DataFrame({"store_id": ["S02"], "region": ["Centro"], "store_format": ["Mall"]})])
    sales = pd.DataFrame({
        "sale_date": ["2026-01-01", "2026-01-02"],
        "store_id": ["S01", "S01"],
        "product_id": "P001",
        TARGET: [3, 4],
    })
    panel = build_panel(sales, stores, products, promotions)
    s02 = panel[panel["store_id"] == "S02"]
    assert len(s02) == 2 + HORIZON
    assert (s02.loc[s02["sale_date"] <= "2026-01-02", TARGET] == 0.0).all()


def test_fixture_panel_shape(stores, products, sales, promotions):
    panel = build_panel(sales, stores, products, promotions)
    assert len(panel) == (120 + HORIZON) * 2 * 3
    past = panel[panel["sale_date"] <= sales["sale_date"].max()]
    assert past[TARGET].notna().all()
    assert panel.loc[panel["sale_date"] > sales["sale_date"].max(), TARGET].isna().all()


def test_planned_discounts_apply_by_region_and_chain_wide(stores, products, sales, promotions):
    panel = build_panel(sales, stores, products, promotions, end_date="2026-11-01")
    panel = panel.set_index(["sale_date", "store_id", "product_id"])
    # PR0159: P002 only in region Centro (store S04), 2026-08-21..29, 10%
    day = pd.Timestamp("2026-08-24")
    assert panel.loc[(day, "S04", "P002"), "discount_pct"] == 0.1
    assert panel.loc[(day, "S01", "P002"), "discount_pct"] == 0.0
    # PR0170: P003 chain-wide from 2026-10-21, after the last sale date (2026-09-18): a planned future promotion
    future = pd.Timestamp("2026-10-22")
    assert panel.loc[(future, "S01", "P003"), "discount_pct"] == 0.3
    assert np.isnan(panel.loc[(future, "S01", "P003"), TARGET])


def test_days_before_a_store_opened_are_not_zero_filled():
    stores, products, promotions = _dims()
    stores["open_date"] = "2026-01-03"
    sales = pd.DataFrame({
        "sale_date": ["2026-01-03", "2026-01-04", "2026-01-06"],
        "store_id": "S01", "product_id": "P001", TARGET: [5, 6, 7],
    })
    panel = build_panel(sales, stores, products, promotions)
    assert panel["sale_date"].min() == pd.Timestamp("2026-01-03")
    assert panel.set_index("sale_date").loc["2026-01-05", TARGET] == 0.0  # open and silent: a real zero


def test_store_without_open_date_keeps_its_whole_history():
    stores, products, promotions = _dims()
    stores["open_date"] = pd.NaT
    sales = pd.DataFrame({"sale_date": ["2026-01-01", "2026-01-02"], "store_id": "S01", "product_id": "P001", TARGET: [1, 2]})
    assert len(build_panel(sales, stores, products, promotions)) == 2 + HORIZON
