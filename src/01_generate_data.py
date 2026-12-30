# Databricks notebook source
# MAGIC %md
# MAGIC # 01 - Generate synthetic retail data
# MAGIC
# MAGIC Writes a fictional retail chain's data as CSV files into the Unity Catalog volume
# MAGIC `/Volumes/workspace/retail_demo/raw`:
# MAGIC
# MAGIC | Folder | Content |
# MAGIC | --- | --- |
# MAGIC | `stores/` | 12 stores across 6 regions |
# MAGIC | `products/` | 40 products in 5 categories |
# MAGIC | `promotions/` | Promotions, including ones scheduled after the last sales date |
# MAGIC | `sales/` | Daily units and revenue per store and product, one file per month |
# MAGIC | `inventory/` | Daily stock per store and product (opening, received, sold, closing, stock-out flag), one gzip CSV per month |
# MAGIC
# MAGIC The data is synthetic. It has weekly and yearly seasonality (Southern Hemisphere summer),
# MAGIC holiday effects, promotion lift, growth and a few deliberately bad rows so the pipeline's
# MAGIC data quality rules have something to catch.
# MAGIC
# MAGIC The same file also runs locally: `python 01_generate_data.py ./data`

# COMMAND ----------

import math
import os
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

SEED = 42
START = date(2025, 1, 1)
END = date(2026, 11, 30)          # last day with sales
PROMO_END = date(2026, 12, 28)    # promotions are planned up to here (future, for the forecast)
MONTHS_TO_WRITE = None            # None = all months; e.g. 22 to hold back the last month for an incremental demo

# Inventory (F6): deliveries every MIN_CYCLE_DAYS..MAX_CYCLE_DAYS days per store and product, sized up to
# SAFETY_DAYS days of expected demand above the demand until the next delivery. The cycles come from their
# own random stream, so every existing output keeps its bytes.
SAFETY_DAYS = 4
INVENTORY_SEED_KEY = 6            # np.random.default_rng([SEED, INVENTORY_SEED_KEY])
MIN_CYCLE_DAYS = 2
MAX_CYCLE_DAYS = 7


def output_dir() -> str:
    """Volume path on Databricks, CLI argument or ./data locally."""
    try:
        dbutils.widgets.text("output_dir", "/Volumes/workspace/retail_demo/raw")  # noqa: F821
        return dbutils.widgets.get("output_dir")  # noqa: F821
    except NameError:
        return sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "./data"


# COMMAND ----------

STORES = [
    # store_id, name, city, region, format, size_sqm, open_date
    ("S01", "Palermo", "Buenos Aires", "AMBA", "Street", 1400, "2019-03-01"),
    ("S02", "Unicenter", "Buenos Aires", "AMBA", "Mall", 1800, "2018-06-15"),
    ("S03", "La Plata Centro", "La Plata", "AMBA", "Street", 1100, "2020-09-01"),
    ("S04", "Nueva Cordoba", "Cordoba", "Centro", "Street", 1200, "2019-11-01"),
    ("S05", "Cordoba Shopping", "Cordoba", "Centro", "Mall", 1600, "2021-04-10"),
    ("S06", "Rosario Centro", "Rosario", "Centro", "Street", 1300, "2018-02-01"),
    ("S07", "Santa Fe Puerto", "Santa Fe", "Centro", "Outlet", 900, "2022-08-20"),
    ("S08", "Mendoza Plaza", "Mendoza", "Cuyo", "Mall", 1500, "2020-01-15"),
    ("S09", "Tucuman Centro", "San Miguel de Tucuman", "NOA", "Street", 1000, "2021-07-01"),
    ("S10", "Salta Alto", "Salta", "NOA", "Mall", 1100, "2023-03-01"),
    ("S11", "Neuquen Paseo", "Neuquen", "Patagonia", "Mall", 1200, "2022-05-01"),
    ("S12", "Mar del Plata Costa", "Mar del Plata", "Costa", "Street", 1000, "2019-12-01"),
]

FORMAT_FACTOR = {"Street": 1.0, "Mall": 1.15, "Outlet": 0.8}
REGION_GROWTH = {"AMBA": 0.05, "Centro": 0.09, "Cuyo": 0.07, "NOA": 0.11, "Patagonia": 0.13, "Costa": 0.04}
# Coastal stores sell much more in summer (tourism)
REGION_SUMMER_BOOST = {"Costa": 0.45}

CATEGORIES = {
    # category: (yearly seasonal amplitude, promo elasticity, cost ratio)
    "Beverages": (0.30, 3.0, 0.55),
    "Snacks": (0.12, 3.5, 0.50),
    "Dairy": (0.03, 2.0, 0.70),
    "Household": (0.05, 2.5, 0.60),
    "Personal Care": (0.08, 2.8, 0.45),
}

PRODUCT_NAMES = {
    "Beverages": [("Cola 2.25L", "Andes Fizz"), ("Lemon Soda 1.5L", "Andes Fizz"), ("Mineral Water 2L", "Sierra Pura"),
                  ("Sparkling Water 1.5L", "Sierra Pura"), ("Orange Juice 1L", "Valle Sol"), ("Iced Tea 500ml", "Valle Sol"),
                  ("Energy Drink 473ml", "Volt"), ("Craft Beer 473ml", "Patagonia Lab")],
    "Snacks": [("Potato Chips 150g", "Crunchy"), ("Corn Puffs 120g", "Crunchy"), ("Salted Peanuts 200g", "Mani Mani"),
               ("Chocolate Bar 100g", "Cacao Sur"), ("Alfajor Triple", "Cacao Sur"), ("Cookies 300g", "Horno Viejo"),
               ("Crackers 200g", "Horno Viejo"), ("Granola Bar x6", "NutriVida")],
    "Dairy": [("Whole Milk 1L", "La Pradera"), ("Skim Milk 1L", "La Pradera"), ("Yogurt 1kg", "La Pradera"),
              ("Dulce de Leche 400g", "Estancia Real"), ("Cream Cheese 300g", "Estancia Real"), ("Butter 200g", "Estancia Real"),
              ("Grated Cheese 150g", "Queseria Norte"), ("Cheese Slices 200g", "Queseria Norte")],
    "Household": [("Dish Soap 750ml", "Brillo"), ("Laundry Detergent 3L", "Brillo"), ("Bleach 2L", "Brillo"),
                  ("Paper Towels x3", "Suave"), ("Toilet Paper x12", "Suave"), ("Trash Bags x30", "Fuerte"),
                  ("Sponges x3", "Fuerte"), ("Glass Cleaner 500ml", "Brillo")],
    "Personal Care": [("Shampoo 400ml", "Natura Viva"), ("Conditioner 400ml", "Natura Viva"), ("Bar Soap x3", "Natura Viva"),
                      ("Toothpaste 90g", "Sonrisa"), ("Toothbrush x2", "Sonrisa"), ("Deodorant 150ml", "Fresco"),
                      ("Sunscreen SPF50 200ml", "Fresco"), ("Hand Cream 100ml", "Fresco")],
}

# Fixed-date holidays (stores trade less) and the pre-Christmas peak
HOLIDAYS = {(1, 1), (3, 24), (4, 2), (5, 1), (5, 25), (6, 20), (7, 9), (12, 8), (12, 25)}
WEEKDAY_FACTOR = [0.85, 0.88, 0.92, 0.98, 1.15, 1.30, 1.00]  # Mon..Sun


def build_dimensions(rng: np.random.Generator):
    stores = pd.DataFrame(STORES, columns=["store_id", "store_name", "city", "region", "store_format", "size_sqm", "open_date"])

    rows = []
    pid = 1
    for cat, items in PRODUCT_NAMES.items():
        cost_ratio = CATEGORIES[cat][2]
        for name, brand in items:
            price = round(float(rng.uniform(1.5, 12.0)), 2)
            rows.append({
                "product_id": f"P{pid:03d}",
                "product_name": name,
                "category": cat,
                "brand": brand,
                "unit_price": price,
                "unit_cost": round(price * cost_ratio * float(rng.uniform(0.9, 1.1)), 2),
                "base_daily_units": round(float(rng.uniform(3, 30)), 1),  # used only by the generator
            })
            pid += 1
    products = pd.DataFrame(rows)
    return stores, products


def build_promotions(rng: np.random.Generator, products: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    promos = []
    pid = 1
    month = date(START.year, START.month, 1)
    while month <= PROMO_END:
        for _ in range(8):
            start = month + timedelta(days=int(rng.integers(0, 25)))
            if start > PROMO_END:
                continue
            end = min(start + timedelta(days=int(rng.integers(6, 14))), PROMO_END)
            product = products.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
            # 60% chain-wide, 40% limited to one region
            region = None if rng.random() < 0.6 else str(rng.choice(stores["region"].unique()))
            promos.append({
                "promo_id": f"PR{pid:04d}",
                "product_id": product["product_id"],
                "region": region,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "discount_pct": float(rng.choice([0.10, 0.15, 0.20, 0.30])),
            })
            pid += 1
        month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    return pd.DataFrame(promos)


# COMMAND ----------

def build_sales(rng: np.random.Generator, stores, products, promos):
    """Sales rows plus, for the inventory (F6), the true units (after the stock-out mask, before the
    deliberate corruption), the stock-out mask, the expected demand `mu` and the dates."""
    dates = pd.date_range(START, END, freq="D")
    n_d, n_s, n_p = len(dates), len(stores), len(products)

    doy = dates.dayofyear.values
    # Peak mid-January (Southern Hemisphere summer)
    yearly = np.cos(2 * math.pi * (doy - 15) / 365.25)
    weekday = np.array(WEEKDAY_FACTOR)[dates.weekday.values]
    md = list(zip(dates.month, dates.day))
    holiday = np.array([0.7 if x in HOLIDAYS else 1.0 for x in md])
    xmas = np.array([1.45 if (m == 12 and 15 <= d <= 24) else 1.0 for m, d in md])
    years = (dates - pd.Timestamp(START)).days.values / 365.25

    # Discount per (date, store, product)
    disc = np.zeros((n_d, n_s, n_p))
    store_idx = {s: i for i, s in enumerate(stores["store_id"])}
    prod_idx = {p: i for i, p in enumerate(products["product_id"])}
    for pr in promos.itertuples():
        d0 = (pd.Timestamp(pr.start_date) - pd.Timestamp(START)).days
        d1 = (pd.Timestamp(pr.end_date) - pd.Timestamp(START)).days
        if d0 >= n_d:
            continue
        d0, d1 = max(d0, 0), min(d1, n_d - 1)
        s_mask = np.ones(n_s, bool) if pd.isna(pr.region) else (stores["region"].values == pr.region)
        p = prod_idx[pr.product_id]
        disc[d0:d1 + 1, s_mask, p] = np.maximum(disc[d0:d1 + 1, s_mask, p], pr.discount_pct)

    mu = np.empty((n_d, n_s, n_p))
    for j, st in enumerate(stores.itertuples()):
        store_factor = st.size_sqm / 1300 * FORMAT_FACTOR[st.store_format]
        growth = (1 + REGION_GROWTH[st.region]) ** years
        summer = 1 + REGION_SUMMER_BOOST.get(st.region, 0.0) * np.clip(yearly, 0, None)
        for k, pr in enumerate(products.itertuples()):
            amp, elasticity, _ = CATEGORIES[pr.category]
            if pr.product_name.startswith("Sunscreen"):
                amp = 0.8
            season = 1 + amp * yearly
            lift = 1 + elasticity * disc[:, j, k]
            mu[:, j, k] = pr.base_daily_units * store_factor * growth * summer * season * weekday * holiday * xmas * lift

    # Gamma-Poisson noise (overdispersed counts)
    shape = 8.0
    lam = rng.gamma(shape, mu / shape)
    units = rng.poisson(lam)
    # ~1% stock-out days; the mask is kept for the inventory (F6, same single draw as before)
    stockout = rng.random(units.shape) < 0.01
    units[stockout] = 0
    true_units = units.copy()  # before the deliberate corruption below, which only touches the sales rows

    dd, ss, pp = np.meshgrid(np.arange(n_d), np.arange(n_s), np.arange(n_p), indexing="ij")
    price = products["unit_price"].values[pp.ravel()]
    d = disc.ravel()
    df = pd.DataFrame({
        "sale_date": dates.values[dd.ravel()],
        "store_id": stores["store_id"].values[ss.ravel()],
        "product_id": products["product_id"].values[pp.ravel()],
        "units_sold": units.ravel(),
        "unit_price": price,
        "discount_pct": d,
    })
    df["net_revenue"] = (df["units_sold"] * df["unit_price"] * (1 - df["discount_pct"])).round(2)
    df["sale_date"] = pd.to_datetime(df["sale_date"]).dt.date.astype(str)

    # Deliberate data quality problems for the pipeline expectations to catch
    n = len(df)
    bad = rng.choice(n, size=int(n * 0.001), replace=False)
    half = len(bad) // 2
    df["store_id"] = df["store_id"].astype(object)
    df.loc[bad[:half], "store_id"] = None
    df.loc[bad[half:], "units_sold"] = -df.loc[bad[half:], "units_sold"].clip(lower=1)
    return df, true_units, stockout, mu, dates


# COMMAND ----------

# MAGIC %md
# MAGIC ### Inventory (F6)
# MAGIC
# MAGIC Daily stock per store and product that agrees with the sales: deliveries arrive on a fixed cycle of 2-7 days
# MAGIC per product and store, a stock-out day (the kept ~1% mask) has zero stock, the stock sells out exactly on the
# MAGIC last day with sales before it, and a recovery delivery arrives on the first day after it. Zero-sales days from
# MAGIC ordinary noise keep stock on hand. Day 0 is the first day of the sales period.

# COMMAND ----------

def draw_delivery_cycles(n_stores: int, n_products: int):
    """Cycle length (MIN_CYCLE_DAYS..MAX_CYCLE_DAYS) and phase per store and product, from their own stream."""
    rng6 = np.random.default_rng([SEED, INVENTORY_SEED_KEY])
    cycle_days = rng6.integers(MIN_CYCLE_DAYS, MAX_CYCLE_DAYS + 1, size=(n_stores, n_products))
    phase = rng6.integers(0, cycle_days)
    return cycle_days, phase


def _pair_stock(units, flagged, mu, cycle: int, phase: int):
    """Opening stock on day 0 and units received per day for one store and product.

    The unflagged days form stretches between flagged runs. A stretch followed by a run sells out exactly on its
    last day with sales (the sell-out day `end`); the days after it are the tail and get nothing. A stretch with
    no sales before a run is all tail and gets nothing. The last stretch of the period has no sell-out day.
    Each stretch is sized as a sequence whose first element is the anchor: the recovery delivery on the first
    unflagged day after a run, or the opening stock in the first stretch (day 0 is then an ordinary cycle day).
    Cycle days too close to the sell-out day to receive at least one unit are dropped first, the one closest to
    the sell-out day each time.
    """
    n = len(units)
    sold_before = np.concatenate([[0], np.cumsum(units)]).tolist()
    mu_before = np.concatenate([[0.0], np.cumsum(mu)]).tolist()
    units_list = units.tolist()
    flagged_list = flagged.tolist()
    received = [0] * n
    opening = 0

    def sold(x: int, y: int) -> int:
        return sold_before[y + 1] - sold_before[x] if y >= x else 0

    t = 0
    while t < n:
        if flagged_list[t]:
            t += 1
            continue
        a = t
        while t < n and not flagged_list[t]:
            t += 1
        b = t - 1
        followed_by_run = b < n - 1
        if followed_by_run:
            sales_days = [d for d in range(b, a - 1, -1) if units_list[d] > 0]
            if not sales_days:
                continue  # all tail: no delivery of any kind
            end = sales_days[0]
        else:
            end = b
        lo = a if a == 0 else a + 1
        first_cycle = lo + (phase - lo) % cycle
        seq = [a] + list(range(first_cycle, end + 1, cycle))
        if followed_by_run:
            while True:
                k = len(seq)
                offending = [i for i in range(1, k) if sold(seq[i], end) < k - i + 1]
                if not offending:
                    break
                del seq[max(offending)]
        k = len(seq)
        stock = 0
        for i, r in enumerate(seq):
            nxt = seq[i + 1] if i + 1 < k else end + 1
            sold_until_next = sold(r, nxt - 1)
            if nxt > r:
                demand = mu_before[nxt] - mu_before[r]
                mean = demand / (nxt - r)
            else:  # the opening stock when day 0 is also a delivery day covers no sales of its own
                demand, mean = 0.0, float(mu[r])
            target = math.ceil(demand + SAFETY_DAYS * mean) - stock
            lower = sold_until_next + 1 - stock
            if not followed_by_run:
                q = max(1, lower, target)
            elif i < k - 1:
                upper = sold(r, end) - stock - (k - i - 1)
                assert lower <= upper, (r, lower, upper)
                q = min(upper, max(1, lower, target))
            else:
                q = sold(r, end) - stock  # sells out exactly on the sell-out day
            assert q >= 1, (r, q)
            stock += q - sold_until_next
            if a == 0 and i == 0:
                opening = q
            else:
                received[r] += q
    return opening, np.array(received, dtype=np.int64)


def build_inventory(units, stockout, mu, cycle_days, phase, dates, stores, products) -> pd.DataFrame:
    """Daily inventory rows (sorted by stock_date, store_id, product_id); pure, no I/O and no randomness.

    `units`, `stockout` and `mu` are (days, stores, products) arrays: true units sold, the stock-out mask and the
    expected demand. `cycle_days` and `phase` are (stores, products) arrays. `stores` and `products` are the
    dimension frames (or sequences of ids) in the same order as the array axes.
    """
    store_ids = np.asarray(stores["store_id"] if isinstance(stores, pd.DataFrame) else stores)
    product_ids = np.asarray(products["product_id"] if isinstance(products, pd.DataFrame) else products)
    units = np.asarray(units, dtype=np.int64)
    stockout = np.asarray(stockout, dtype=bool)
    n_d, n_s, n_p = units.shape
    received = np.zeros_like(units)
    opening0 = np.zeros((n_s, n_p), dtype=np.int64)
    for j in range(n_s):
        for k in range(n_p):
            opening0[j, k], received[:, j, k] = _pair_stock(
                units[:, j, k], stockout[:, j, k], mu[:, j, k], int(cycle_days[j, k]), int(phase[j, k]))
    closing = opening0[None, :, :] + np.cumsum(received - units, axis=0)
    opening = np.concatenate([opening0[None, :, :], closing[:-1]], axis=0)
    assert (closing >= 0).all(), "negative closing stock"
    assert not (closing[stockout] != 0).any() and not (received[stockout] != 0).any(), "stock on a stock-out day"

    dd, ss, pp = np.meshgrid(np.arange(n_d), np.arange(n_s), np.arange(n_p), indexing="ij")
    return pd.DataFrame({
        "stock_date": pd.DatetimeIndex(dates).strftime("%Y-%m-%d").values[dd.ravel()],
        "store_id": store_ids[ss.ravel()],
        "product_id": product_ids[pp.ravel()],
        "opening_stock": opening.ravel(),
        "units_received": received.ravel(),
        "units_sold": units.ravel(),
        "closing_stock": closing.ravel(),
        "is_stockout": stockout.ravel().astype(np.int64),
    })


# COMMAND ----------

def write_csv(df: pd.DataFrame, path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False)


def main():
    out = output_dir()
    rng = np.random.default_rng(SEED)
    stores, products = build_dimensions(rng)
    promos = build_promotions(rng, products, stores)
    sales, true_units, stockout, mu, dates = build_sales(rng, stores, products, promos)

    write_csv(stores, f"{out}/stores/stores.csv")
    write_csv(products.drop(columns=["base_daily_units"]), f"{out}/products/products.csv")
    write_csv(promos, f"{out}/promotions/promotions.csv")

    # Month of each row ("YYYY-MM"), computed once as fixed-width strings: the same rows as a per-month
    # `str.startswith` filter, in a fraction of the time (the written bytes are unchanged).
    sales_month = sales["sale_date"].to_numpy().astype("U7")
    months = sorted(set(sales_month.tolist()))
    if MONTHS_TO_WRITE:
        months = months[:MONTHS_TO_WRITE]
    for m in months:
        write_csv(sales[sales_month == m], f"{out}/sales/sales_{m.replace('-', '_')}.csv")

    # Empty landing folders for Odoo id snapshots and approvals (F3, research R14): the pipeline's
    # streaming tables read them, and a missing path would fail the pipeline update.
    for folder in ("odoo_reconcile/snapshots", "odoo_reconcile/approvals"):
        os.makedirs(f"{out}/{folder}", exist_ok=True)

    # Daily inventory (F6): gzip CSV with no timestamp in the header, so two runs write the same bytes.
    # Level 1 compresses the 23 files in a fraction of a second (level 9 takes seconds for ~15% smaller files).
    cycle_days, phase = draw_delivery_cycles(len(stores), len(products))
    inventory = build_inventory(true_units, stockout, mu, cycle_days, phase, dates, stores, products)
    inventory_rows = 0
    inventory_month = inventory["stock_date"].to_numpy().astype("U7")
    for m in months:
        month_rows = inventory[inventory_month == m]
        path = f"{out}/inventory/inventory_{m.replace('-', '_')}.csv.gz"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        month_rows.to_csv(path, index=False, lineterminator="\n",
                          compression={"method": "gzip", "mtime": 0, "compresslevel": 1})
        inventory_rows += len(month_rows)

    print(f"Wrote {len(stores)} stores, {len(products)} products, {len(promos)} promotions, "
          f"{len(sales):,} sales rows in {len(months)} monthly files to {out}")
    print(f"Wrote {inventory_rows:,} inventory rows in {len(months)} monthly files to {out}/inventory")


if __name__ == "__main__":
    main()
