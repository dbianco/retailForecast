"""Rebuild the small fixture dataset from the generator.

Run from the repo root: python tests/fixtures/build_fixtures.py
Picks 2 stores x 3 products x 120 consecutive days (720 rows) and the promotions of those
products. The window and keys are fixed, so the output is reproducible. The script fails
loudly if a deliberately bad generator row lands inside the window.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

import generate_data_lib as gen  # noqa: E402

STORES = ["S01", "S04"]  # S01 is in region AMBA, S04 in Centro
PRODUCTS = ["P001", "P002", "P003"]
WINDOW_START = "2026-05-22"
WINDOW_END = "2026-09-18"  # 120 days, inclusive


def main() -> None:
    tables = gen.generate()

    stores = tables["stores"][tables["stores"]["store_id"].isin(STORES)]
    products = tables["products"][tables["products"]["product_id"].isin(PRODUCTS)].drop(columns=["base_daily_units"])

    sales = tables["sales"]
    sales = sales[sales["store_id"].isin(STORES) & sales["product_id"].isin(PRODUCTS)]
    sales = sales[(sales["sale_date"] >= WINDOW_START) & (sales["sale_date"] <= WINDOW_END)]
    assert len(sales) == 720, f"expected 720 sales rows, got {len(sales)} (a bad row fell in the window)"
    assert (sales["units_sold"] >= 0).all(), "negative units in the window"

    promos = tables["promotions"]
    promos = promos[promos["product_id"].isin(PRODUCTS) & (promos["end_date"] >= WINDOW_START)]

    stores.to_csv(HERE / "stores.csv", index=False)
    products.to_csv(HERE / "products.csv", index=False)
    sales.to_csv(HERE / "sales.csv", index=False)
    promos.to_csv(HERE / "promotions.csv", index=False)
    print(f"stores={len(stores)} products={len(products)} sales={len(sales)} promotions={len(promos)}")


if __name__ == "__main__":
    main()
