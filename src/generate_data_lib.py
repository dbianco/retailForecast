"""Synthetic retail data generator: stores, products, promotions, daily sales and daily inventory.

Importable with no side effects (no file writes, no `dbutils`), so tests and the
`01_generate_data` notebook share one implementation. `generate()` is the entry point.
"""
from __future__ import annotations

import math
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd

from calendar_constants import HOLIDAYS

SEED = 42
START = date(2025, 1, 1)
END = date(2026, 11, 30)          # last day with sales
PROMO_END = date(2026, 12, 28)    # promotions are planned up to here (future, for the forecast)
MONTHS_TO_WRITE = None            # None = all months; e.g. 22 to hold back the last month for an incremental demo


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

# Holidays (stores trade less) come from calendar_constants; weekday multipliers below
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


def build_sales(rng: np.random.Generator, stores, products, promos) -> pd.DataFrame:
    """Daily sales for every date, store and product (with the deliberate bad rows injected)."""
    return _simulate_sales(rng, stores, products, promos)[0]


def _simulate_sales(rng: np.random.Generator, stores, products, promos):
    """Run the sales simulation and return the sales frame, the clean units array and the stock-out mask.

    `units` has shape (date, store, product) and is free of injected bad rows; `stockout` is the same shape and marks the
    ~1% days forced to zero sales. The mask is the existing draw, so sales output does not change.
    """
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
    # ~1% stock-out days
    stockout = rng.random(units.shape) < 0.01
    units[stockout] = 0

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
    return df, units, stockout


DELIVERY_CYCLES = (3, 4, 5)      # days between regular deliveries, drawn once per store-product pair
MAX_BUFFER_DAYS = 1.5            # safety buffer on each delivery, uniform(0, 1.5) days of the pair's mean units


def build_inventory(seed: int, stores, products, units: np.ndarray, stockout: np.ndarray) -> pd.DataFrame:
    """Daily closing stock per date, store and product, consistent with the sales simulation.

    Each pair gets a delivery cycle of 3, 4 or 5 days with a random phase. Day 1 is a delivery day, and so is the day after
    a stock-out (unless that day is a stock-out too). A delivery day brings the units sold until the next delivery plus a
    random buffer, minus the opening stock, so stock never goes negative. A stock-out day forces closing stock and
    deliveries to 0. Outside stock-out days: closing = previous closing + delivered - sold. Uses its own RNG stream, so the
    sales draws are untouched.
    """
    rng = np.random.default_rng([seed, 1])
    n_d, n_s, n_p = units.shape
    u = units.reshape(n_d, n_s * n_p)
    m = stockout.reshape(n_d, n_s * n_p)
    n_pairs = u.shape[1]

    cycle = rng.choice(DELIVERY_CYCLES, size=n_pairs)
    phase = rng.integers(0, cycle)
    buffer_days = rng.uniform(0, MAX_BUFFER_DAYS, size=(n_d, n_pairs))
    buffer_units = buffer_days * u.mean(axis=0)

    day = np.arange(n_d)[:, None]
    deliver = (day - phase[None, :]) % cycle[None, :] == 0
    deliver[0, :] = True
    after_stockout = np.zeros_like(m)
    after_stockout[1:] = m[:-1]
    deliver |= after_stockout
    deliver &= ~m                                     # a stock-out day never receives a delivery

    # Units sold from each day until the day before the next delivery (backwards pass)
    segment = np.zeros((n_d, n_pairs))
    for t in range(n_d - 1, -1, -1):
        segment[t] = u[t]
        if t + 1 < n_d:
            segment[t] += np.where(deliver[t + 1], 0.0, segment[t + 1])

    closing = np.zeros((n_d, n_pairs), dtype=np.int64)
    delivered = np.zeros((n_d, n_pairs), dtype=np.int64)
    previous = np.zeros(n_pairs, dtype=np.int64)
    for t in range(n_d):
        need = np.ceil(segment[t] + buffer_units[t]).astype(np.int64) - previous
        delivered[t] = np.where(deliver[t], np.maximum(need, 0), 0)
        closing[t] = np.where(m[t], 0, previous + delivered[t] - u[t])
        previous = closing[t]

    dates = pd.date_range(START, END, freq="D")
    dd, ss, pp = np.meshgrid(np.arange(n_d), np.arange(n_s), np.arange(n_p), indexing="ij")
    return pd.DataFrame({
        "inventory_date": dates.strftime("%Y-%m-%d").values[dd.ravel()],
        "store_id": stores["store_id"].values[ss.ravel()],
        "product_id": products["product_id"].values[pp.ravel()],
        "closing_stock": closing.ravel(),
        "units_delivered": delivered.ravel(),
        "is_stockout": m.ravel(),
    })


def write_csv(df: pd.DataFrame, path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False)


def generate(out_dir: str | None = None, seed: int = SEED) -> dict[str, pd.DataFrame]:
    """Build every table with a seeded RNG, in the original order (dimensions, promotions, sales).

    When `out_dir` is given, also write the CSV layout the pipeline reads:
    stores/, products/ (without base_daily_units), promotions/, sales/sales_YYYY_MM.csv and inventory/inventory_YYYY_MM.csv.
    """
    rng = np.random.default_rng(seed)
    stores, products = build_dimensions(rng)
    promos = build_promotions(rng, products, stores)
    sales, units, stockout = _simulate_sales(rng, stores, products, promos)
    inventory = build_inventory(seed, stores, products, units, stockout)

    if out_dir is not None:
        write_csv(stores, f"{out_dir}/stores/stores.csv")
        write_csv(products.drop(columns=["base_daily_units"]), f"{out_dir}/products/products.csv")
        write_csv(promos, f"{out_dir}/promotions/promotions.csv")

        months = sorted(sales["sale_date"].str[:7].unique())
        if MONTHS_TO_WRITE:
            months = months[:MONTHS_TO_WRITE]
        for m in months:
            write_csv(sales[sales["sale_date"].str.startswith(m)], f"{out_dir}/sales/sales_{m.replace('-', '_')}.csv")
            write_csv(
                inventory[inventory["inventory_date"].str.startswith(m)],
                f"{out_dir}/inventory/inventory_{m.replace('-', '_')}.csv",
            )

    return {"stores": stores, "products": products, "promotions": promos, "sales": sales, "inventory": inventory}
