"""Inventory generator (F6): consistency with sales, determinism and the sales-unchanged guarantee."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import generate_data_lib as gen

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    out = tmp_path_factory.mktemp("gen")
    result = gen.generate(str(out))
    result["out"] = out
    return result


@pytest.fixture(scope="module")
def grid(tables):
    """Inventory joined to clean units sold, sorted by pair and date."""
    inv = tables["inventory"].sort_values(["store_id", "product_id", "inventory_date"]).reset_index(drop=True)
    sales = tables["sales"]
    sales = sales[sales["store_id"].notna() & (sales["units_sold"] >= 0)]
    merged = inv.merge(
        sales[["sale_date", "store_id", "product_id", "units_sold"]],
        left_on=["inventory_date", "store_id", "product_id"],
        right_on=["sale_date", "store_id", "product_id"], how="left",
    )
    return merged


def test_row_count_and_grain(tables):
    inv = tables["inventory"]
    assert len(inv) == 335_520
    assert not inv.duplicated(["inventory_date", "store_id", "product_id"]).any()
    assert inv["store_id"].notna().all()
    assert list(inv.columns) == ["inventory_date", "store_id", "product_id", "closing_stock", "units_delivered", "is_stockout"]


def test_closing_stock_is_never_negative(tables):
    inv = tables["inventory"]
    assert (inv["closing_stock"] >= 0).all()
    assert (inv["units_delivered"] >= 0).all()


def test_stockout_rows_have_zero_stock_zero_sales_and_no_delivery(grid):
    so = grid[grid["is_stockout"]]
    assert len(so) > 0
    assert (so["closing_stock"] == 0).all()
    assert (so["units_delivered"] == 0).all()
    assert (so["units_sold"].fillna(0) == 0).all()


def test_stockout_share_is_about_one_percent(tables):
    share = tables["inventory"]["is_stockout"].mean()
    assert 0.008 <= share <= 0.012


def test_stock_identity_on_every_non_stockout_day(grid):
    g = grid.copy()
    g["previous"] = g.groupby(["store_id", "product_id"])["closing_stock"].shift(1).fillna(0)
    # The 335 sales rows corrupted on purpose (no store, negative units) have no clean sales counterpart; skip them
    ok = g[~g["is_stockout"] & g["units_sold"].notna()]
    assert len(ok) > 330_000
    expected = ok["previous"] + ok["units_delivered"] - ok["units_sold"]
    assert (ok["closing_stock"] == expected).all()


def test_zero_sales_non_stockout_days_keep_stock(grid):
    g = grid.copy()
    g["previous"] = g.groupby(["store_id", "product_id"])["closing_stock"].shift(1).fillna(0)
    quiet = g[(~g["is_stockout"]) & (g["units_sold"] == 0) & (g["units_delivered"] == 0)]
    assert len(quiet) > 0
    assert (quiet["closing_stock"] == quiet["previous"]).all()


def test_first_day_and_day_after_stockout_restock(grid):
    g = grid.copy()
    g["was_stockout"] = g.groupby(["store_id", "product_id"])["is_stockout"].shift(1, fill_value=False)
    first = g["inventory_date"] == g["inventory_date"].min()
    # No stock before the first day, so a sale there must come from a delivery that day
    day1 = g[first & ~g["is_stockout"] & (g["units_sold"] > 0)]
    assert (day1["units_delivered"] >= day1["units_sold"]).all()
    # The day after a stock-out starts from zero: any sale must be covered by that day's delivery
    after = g[g["was_stockout"] & ~g["is_stockout"] & (g["units_sold"] > 0)]
    assert len(after) > 0
    assert (after["units_delivered"] >= after["units_sold"]).all()


def test_delivery_collision_and_consecutive_stockouts_stay_non_negative():
    """Force a stock-out run on one pair: stock must stay non-negative and the day after the run must restock."""
    n_d = 30
    units = np.full((n_d, 1, 1), 5)
    stockout = np.zeros((n_d, 1, 1), dtype=bool)
    stockout[10:13] = True
    stockout[20] = True
    units[stockout] = 0

    stores = pd.DataFrame({"store_id": ["S01"]})
    products = pd.DataFrame({"product_id": ["P001"]})
    inv = _inventory_for_window(n_d, units, stockout, stores, products)
    assert (inv["closing_stock"] >= 0).all()
    assert inv.loc[stockout[:, 0, 0], "closing_stock"].eq(0).all()
    assert inv.loc[13, "units_delivered"] >= 5     # day after the run restocks
    assert inv.loc[21, "units_delivered"] >= 5


def test_delivery_collision_on_regular_cycle_day_includes_both_triggers():
    """T007 collision rule: when the day after a stock-out coincides with a regular cycle delivery day, the delivery
    includes both triggers (regular + post-stockout). Verified by crafting the collision and comparing to a baseline
    where the stock-out is absent: the colliding-day delivery must be at least as large as the baseline delivery
    (regular trigger preserved) and must also cover the units sold that day from zero opening stock (post-stockout
    trigger preserved). Neither trigger is dropped and closing stock stays non-negative."""
    stores = pd.DataFrame({"store_id": ["S01"]})
    products = pd.DataFrame({"product_id": ["P001"]})

    # Discover the pair's regular cycle for seed 42, n_pairs=1 (same RNG stream build_inventory uses).
    rng = np.random.default_rng([42, 1])
    cycle = int(rng.choice(gen.DELIVERY_CYCLES, size=1)[0])
    phase = int(rng.integers(0, cycle))

    # Choose K so that K+1 is a regular delivery day (K+1 >= phase and (K+1 - phase) % cycle == 0) and K is a real day
    # (K >= 1 so the stock-out does not land on the forced day-1 delivery). The smallest such K+1 is phase + cycle.
    k_plus_one = phase + cycle
    if k_plus_one < 2:
        k_plus_one += cycle
    K = k_plus_one - 1
    n_d = K + 3 * cycle                           # enough room for a next-cycle delivery after the collision

    sold = 5
    baseline_units = np.full((n_d, 1, 1), sold)
    no_stockout = np.zeros((n_d, 1, 1), dtype=bool)
    baseline = _inventory_for_window(n_d, baseline_units, no_stockout, stores, products)
    baseline_delivered = int(baseline.loc[k_plus_one, "units_delivered"])

    collision_units = baseline_units.copy()
    collision_units[K, 0, 0] = 0
    stockout = np.zeros((n_d, 1, 1), dtype=bool)
    stockout[K, 0, 0] = True
    inv = _inventory_for_window(n_d, collision_units, stockout, stores, products)

    # k_plus_one is both a regular delivery day and a day-after-stock-out, and not a stock-out itself.
    assert not bool(inv.loc[k_plus_one, "is_stockout"])
    collision_delivered = int(inv.loc[k_plus_one, "units_delivered"])
    # Regular trigger preserved: delivery is at least as large as the no-collision baseline.
    assert collision_delivered >= baseline_delivered
    # Post-stockout trigger preserved: delivery covers the day's sale from zero opening stock.
    assert collision_delivered >= sold
    # Whole-series invariants still hold.
    assert (inv["closing_stock"] >= 0).all()
    inv_sorted = inv.sort_values("inventory_date").reset_index(drop=True)
    previous = inv_sorted["closing_stock"].shift(1, fill_value=0)
    non_stockout = ~inv_sorted["is_stockout"]
    assert (inv_sorted.loc[non_stockout, "closing_stock"] ==
            previous[non_stockout] + inv_sorted.loc[non_stockout, "units_delivered"] - sold).all()


def _inventory_for_window(n_d, units, stockout, stores, products):
    from datetime import date

    original = gen.END
    gen.END = date.fromordinal(gen.START.toordinal() + n_d - 1)
    try:
        return gen.build_inventory(42, stores, products, units, stockout)
    finally:
        gen.END = original


def test_same_seed_gives_identical_inventory(tables, tmp_path):
    again = gen.generate(str(tmp_path))
    assert tables["inventory"].equals(again["inventory"])


def test_different_seed_changes_inventory():
    a = gen.generate(seed=1)["inventory"]
    b = gen.generate(seed=2)["inventory"]
    assert not a["closing_stock"].equals(b["closing_stock"])


def test_inventory_files_follow_the_contract(tables):
    out = tables["out"]
    files = sorted((out / "inventory").glob("inventory_*.csv"))
    assert len(files) == 23
    lines = files[0].read_text().splitlines()
    assert lines[0] == "inventory_date,store_id,product_id,closing_stock,units_delivered,is_stockout"
    assert lines[1].split(",")[-1] in {"True", "False"}


def test_regenerated_sales_match_the_pre_change_hashes(tables):
    """SC-007 / FR-006: the sales files for seed 42 are byte-identical to those committed before F6."""
    expected = json.loads((FIXTURES / "sales_hashes_seed42.json").read_text())
    actual = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((tables["out"] / "sales").glob("*.csv"))}
    assert actual == expected
