"""Demand forecast helpers: plain pandas + scikit-learn, so they run in a Databricks
notebook and on a laptop alike.

Approach: one global gradient-boosting model for every store x product, predicting daily
units up to HORIZON days ahead. Every sales-based feature looks back at least HORIZON days,
so the same model scores any day in the next four weeks without recursive forecasting.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

HORIZON = 28
LAGS = [28, 35, 42, 49, 364]  # same weekday, 4-7 weeks back, and one year back
HOLIDAYS = {(1, 1), (3, 24), (4, 2), (5, 1), (5, 25), (6, 20), (7, 9), (12, 8), (12, 25)}
CATEGORICAL = ["store_id", "product_id", "category", "region", "store_format"]
NUMERIC = (
    [f"lag_{l}" for l in LAGS]
    + ["mean_28_lag28", "mean_7_lag28", "discount_pct", "dow", "month", "day_of_year", "is_holiday", "is_xmas_peak"]
)
FEATURES = CATEGORICAL + NUMERIC
TARGET = "units_sold"


def build_panel(sales: pd.DataFrame, stores: pd.DataFrame, products: pd.DataFrame,
                promotions: pd.DataFrame, end_date: str | None = None) -> pd.DataFrame:
    """Full store x product x day grid from the first sales day to end_date
    (default: last sales day + HORIZON). Days without sales get 0 units;
    days after the last sale keep NaN units (they are the ones to forecast)."""
    sales = sales.copy()
    sales["sale_date"] = pd.to_datetime(sales["sale_date"])
    daily = sales.groupby(["sale_date", "store_id", "product_id"], as_index=False)[TARGET].sum()
    last_sale = daily["sale_date"].max()
    end = pd.Timestamp(end_date) if end_date else last_sale + pd.Timedelta(days=HORIZON)

    grid = pd.MultiIndex.from_product(
        [pd.date_range(daily["sale_date"].min(), end, freq="D"), stores["store_id"], products["product_id"]],
        names=["sale_date", "store_id", "product_id"],
    ).to_frame(index=False)
    panel = grid.merge(daily, how="left", on=["sale_date", "store_id", "product_id"])
    panel.loc[(panel["sale_date"] <= last_sale) & panel[TARGET].isna(), TARGET] = 0.0

    panel = panel.merge(stores[["store_id", "region", "store_format"]], on="store_id")
    panel = panel.merge(products[["product_id", "category"]], on="product_id")
    panel["discount_pct"] = _discounts(panel, promotions)
    return panel.sort_values(["store_id", "product_id", "sale_date"]).reset_index(drop=True)


def _discounts(panel: pd.DataFrame, promotions: pd.DataFrame) -> np.ndarray:
    """Planned discount for each row (promotions are known in advance, so this is a valid future feature)."""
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


def add_features(panel: pd.DataFrame) -> pd.DataFrame:
    df = panel.copy()
    g = df.groupby(["store_id", "product_id"], sort=False)[TARGET]
    for lag in LAGS:
        df[f"lag_{lag}"] = g.shift(lag)
    shifted = g.shift(HORIZON)
    key = [df["store_id"], df["product_id"]]
    df["mean_28_lag28"] = shifted.groupby(key).transform(lambda s: s.rolling(28, min_periods=7).mean())
    df["mean_7_lag28"] = shifted.groupby(key).transform(lambda s: s.rolling(7, min_periods=3).mean())

    d = df["sale_date"]
    df["dow"] = d.dt.dayofweek
    df["month"] = d.dt.month
    df["day_of_year"] = d.dt.dayofyear
    df["is_holiday"] = [int((m, x) in HOLIDAYS) for m, x in zip(d.dt.month, d.dt.day)]
    df["is_xmas_peak"] = ((d.dt.month == 12) & d.dt.day.between(15, 24)).astype(int)
    return df


DEFAULT_PARAMS = dict(loss="poisson", learning_rate=0.08, max_iter=400, max_leaf_nodes=63,
                      min_samples_leaf=40, l2_regularization=1.0, random_state=42)

# Prediction intervals (F4): a low and a high quantile model next to the point model.
QUANTILE_LOW = 0.1
QUANTILE_HIGH = 0.9
COVERAGE_TARGET = (0.75, 0.85)  # share of actuals expected inside [p10, p90]
# Same settings as the point model with only the loss changed; the quantile level is passed separately.
QUANTILE_PARAMS = {**DEFAULT_PARAMS, "loss": "quantile"}


def _build_pipeline(params: dict) -> Pipeline:
    """Unfitted encoder + gradient boosting pipeline shared by the point and quantile models,
    so all three use the same features and categorical handling."""
    encoder = ColumnTransformer(
        [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan), CATEGORICAL),
         ("num", "passthrough", NUMERIC)]
    )
    model = HistGradientBoostingRegressor(categorical_features=list(range(len(CATEGORICAL))), **params)
    return Pipeline([("encode", encoder), ("model", model)])


def train_model(train: pd.DataFrame, **params) -> Pipeline:
    """A scikit-learn Pipeline (encoder + gradient boosting). It uses only sklearn classes,
    so MLflow can log it, Unity Catalog can register it and Model Serving can serve it as is."""
    pipe = _build_pipeline({**DEFAULT_PARAMS, **params})
    pipe.fit(model_input(train), train[TARGET])
    return pipe


def train_quantile_model(train: pd.DataFrame, quantile: float, **params) -> Pipeline:
    """Same pipeline as train_model with quantile loss: predicts the given quantile of daily units
    (for example 0.1 for the low estimate, 0.9 for the high one)."""
    if not 0 < quantile < 1:
        raise ValueError(f"quantile must be strictly between 0 and 1, got {quantile}")
    pipe = _build_pipeline({**QUANTILE_PARAMS, **params, "quantile": quantile})
    pipe.fit(model_input(train), train[TARGET])
    return pipe


def order_intervals(low, point, high, decimals: int = 1) -> tuple[pd.DataFrame, int]:
    """Publishable low / point / high values and the number of crossed rows.

    Rule: floor all three at 0, then clip low = min(low, point) and high = max(high, point),
    then round with np.round (round half to even, the same as the `.round(1)` used for the point
    forecast), so 0 <= forecast_p10 <= forecast_units <= forecast_p90 on every row and
    forecast_units equals the rounded point forecast. A row counts as crossed when, after the
    floor and before rounding, low > point or high < point.
    """
    lo, pt, hi = (np.asarray(v, dtype=float).ravel() for v in (low, point, high))
    if not len(lo) == len(pt) == len(hi):
        raise ValueError(f"low, point and high must have the same length, got {len(lo)}, {len(pt)}, {len(hi)}")
    lo, pt, hi = np.maximum(lo, 0.0), np.maximum(pt, 0.0), np.maximum(hi, 0.0)
    crossed = int(((lo > pt) | (hi < pt)).sum())
    lo, hi = np.minimum(lo, pt), np.maximum(hi, pt)
    index = point.index if isinstance(point, pd.Series) else None
    out = pd.DataFrame(
        {"forecast_p10": np.round(lo, decimals), "forecast_units": np.round(pt, decimals),
         "forecast_p90": np.round(hi, decimals)},
        index=index,
    )
    return out, crossed


def interval_coverage(actual, low, high) -> dict[str, float]:
    """Share of rows whose actual falls inside [low, high] (boundaries count as inside),
    below low and above high. Unweighted per row; the three shares sum to 1."""
    act, lo, hi = (np.asarray(v, dtype=float).ravel() for v in (actual, low, high))
    if not len(act) == len(lo) == len(hi):
        raise ValueError(f"actual, low and high must have the same length, got {len(act)}, {len(lo)}, {len(hi)}")
    if len(act) == 0:
        raise ValueError("interval_coverage needs at least one row")
    below, above = act < lo, act > hi
    return {
        "coverage": float((~below & ~above).mean()),
        "share_below": float(below.mean()),
        "share_above": float(above.mean()),
    }


def coverage_warning(coverage: float, target: tuple[float, float] = COVERAGE_TARGET) -> str | None:
    """None when coverage is inside the target band (inclusive), otherwise a sentence for the log."""
    if target[0] <= coverage <= target[1]:
        return None
    return (f"Interval coverage {coverage * 100:.1f}% is outside the "
            f"{round(target[0] * 100, 1):g}\u2013{round(target[1] * 100, 1):g}% target")


def model_input(df: pd.DataFrame) -> pd.DataFrame:
    """The exact columns and types the model expects."""
    X = df[FEATURES].copy()
    X[NUMERIC] = X[NUMERIC].astype(float)
    return X


def seasonal_naive(df: pd.DataFrame) -> pd.Series:
    """Baseline: average of the same weekday 4 to 7 weeks earlier."""
    return df[["lag_28", "lag_35", "lag_42", "lag_49"]].mean(axis=1)


def wape(actual, forecast) -> float:
    """Weighted absolute percentage error: sum |error| / sum actual."""
    actual, forecast = np.asarray(actual, float), np.asarray(forecast, float)
    return float(np.abs(actual - forecast).sum() / actual.sum())


def bias(actual, forecast) -> float:
    """Positive = over-forecast."""
    actual, forecast = np.asarray(actual, float), np.asarray(forecast, float)
    return float((forecast - actual).sum() / actual.sum())


def split_backtest(features: pd.DataFrame):
    """Train on everything up to the last HORIZON days of actuals; test on those days."""
    known = features[features[TARGET].notna() & features["lag_49"].notna()]
    cutoff = known["sale_date"].max() - pd.Timedelta(days=HORIZON)
    return known[known["sale_date"] <= cutoff], known[known["sale_date"] > cutoff], cutoff


def accuracy_table(test: pd.DataFrame, pred_col: str = "forecast") -> pd.DataFrame:
    """Backtest error per store and product, worst first: tells planners where to double-check."""
    rows = []
    for (s, p), grp in test.groupby(["store_id", "product_id"]):
        rows.append({
            "store_id": s, "product_id": p, "category": grp["category"].iat[0],
            "actual_units": float(grp[TARGET].sum()), "forecast_units": float(grp[pred_col].sum()),
            "wape": wape(grp[TARGET], grp[pred_col]), "bias": bias(grp[TARGET], grp[pred_col]),
        })
    return pd.DataFrame(rows).sort_values("wape", ascending=False).reset_index(drop=True)


# B2B contracts as known future demand (F5). Won Odoo contracts become daily units per store,
# category and day, added next to the retail model output as separate rows. They are not a model
# input: FEATURES, NUMERIC, CATEGORICAL, DEFAULT_PARAMS and the train_* functions do not see them.
B2B_PRICE_WINDOW_DAYS = 28
DEMAND_RETAIL = "retail"
DEMAND_B2B = "b2b"
# Exclusion reasons in check order; each contract is counted once, under its first failing reason.
B2B_EXCLUSION_REASONS = ("not_won", "after_cutoff", "no_store", "unknown_store", "no_category", "unknown_category",
                         "no_value", "no_price", "end_before_start", "not_in_window")
_B2B_UNIT_COLUMNS = ["sale_date", "store_id", "category", "b2b_units"]
# gold_crm_opportunities columns the B2B step reads -> prepare_contracts input names. b2b_category, active,
# contract_start_date and contract_end_date only exist once the F5 CRM pipeline change is deployed.
B2B_OPPORTUNITY_COLUMNS = {"opportunity_id": "opportunity_id", "store_id": "store_id", "b2b_category": "category",
                           "expected_revenue": "monthly_value", "status": "status", "active": "active",
                           "closed_date": "closed_date", "contract_start_date": "start_date",
                           "contract_end_date": "end_date"}


def _day(value) -> pd.Timestamp:
    return pd.Timestamp(value).normalize()


def _days(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series).dt.normalize()


def b2b_missing_columns(available) -> list[str]:
    """B2B_OPPORTUNITY_COLUMNS keys not in `available` (the CRM gold table's columns), in that order.

    An empty list means the B2B read can go ahead; otherwise the notebook skips the B2B step.
    """
    have = set(available)
    return [c for c in B2B_OPPORTUNITY_COLUMNS if c not in have]


def no_opportunities() -> pd.DataFrame:
    """An empty prepare_contracts input: a skipped B2B step gives zero contracts, zero counts and no B2B rows."""
    return pd.DataFrame(columns=list(B2B_OPPORTUNITY_COLUMNS.values()))


def category_prices(sales: pd.DataFrame, products: pd.DataFrame, price_end,
                    window_days: int = B2B_PRICE_WINDOW_DAYS) -> pd.DataFrame:
    """Average net price per category, used to turn a contract's monthly value into units.

    price = sum(net_revenue) / sum(units_sold) over all stores in the window_days ending on price_end
    (inclusive; later rows are ignored, so a backtest never sees prices after its cutoff). A category
    without a positive realized price falls back to the mean list unit_price of its products; without
    a positive list price either, source is 'missing' and price is NaN. One row per products.category.
    """
    window_end = _day(price_end)
    window_start = window_end - pd.Timedelta(days=window_days - 1)
    s = sales[["sale_date", "product_id", "units_sold", "net_revenue"]].copy()
    s["sale_date"] = _days(s["sale_date"])
    s = s[(s["sale_date"] >= window_start) & (s["sale_date"] <= window_end)]
    s = s.merge(products[["product_id", "category"]], on="product_id")
    sums = s.groupby("category")[["net_revenue", "units_sold"]].sum()
    realized = (sums["net_revenue"] / sums["units_sold"]).where(sums["units_sold"] > 0)
    listed = products.groupby("category")["unit_price"].mean()

    rows = []
    for category in sorted(products["category"].dropna().unique()):
        r, lp = realized.get(category, np.nan), listed.get(category, np.nan)
        if pd.notna(r) and r > 0:
            price, source = float(r), "realized"
        elif pd.notna(lp) and lp > 0:
            price, source = float(lp), "list"
        else:
            price, source = float("nan"), "missing"
        rows.append({"category": category, "price": price, "source": source,
                     "window_start": window_start, "window_end": window_end})
    return pd.DataFrame(rows, columns=["category", "price", "source", "window_start", "window_end"])


def prepare_contracts(opportunities: pd.DataFrame, stores: pd.DataFrame, prices: pd.DataFrame,
                      window_start, window_end, cutoff=None) -> tuple[pd.DataFrame, dict[str, int]]:
    """Usable won contracts for a window, and a count per exclusion reason.

    opportunities: opportunity_id, store_id, category, monthly_value, status, active, closed_date,
    start_date, end_date. prices: the output of category_prices (its categories are the known ones).
    effective_start = max(coalesce(start_date, closed_date), closed_date); effective_end = end_date or
    NaT (open-ended). With a cutoff (backtest), contracts closed after it, or with no close date, are
    'after_cutoff'.
    counts has every B2B_EXCLUSION_REASONS key plus used, start_defaulted and start_clamped (the last
    two only for contracts that contribute); sum(reasons) + used == len(opportunities).
    """
    ws, we = _day(window_start), _day(window_end)
    df = opportunities.reset_index(drop=True).copy()
    for col in ("closed_date", "start_date", "end_date"):
        df[col] = _days(df[col])
    price_of = prices.set_index("category")["price"]
    df["price"] = df["category"].map(price_of).astype(float)

    defaulted = df["start_date"].isna() & df["closed_date"].notna()
    clamped = df["start_date"].notna() & df["closed_date"].notna() & (df["start_date"] < df["closed_date"])
    df["effective_start"] = df["start_date"].fillna(df["closed_date"]).where(~clamped, df["closed_date"])
    df["effective_end"] = df["end_date"]

    value = pd.to_numeric(df["monthly_value"], errors="coerce")
    checks = {
        "not_won": (df["status"] != "won") | df["active"].eq(False),
        # Backtest: only contracts won on or before the cutoff (FR-018). A missing close date gives no
        # evidence of that, so it counts as after_cutoff too (NaT > cutoff alone would be False).
        "after_cutoff": ((df["closed_date"].isna() | (df["closed_date"] > _day(cutoff))) if cutoff is not None
                         else pd.Series(False, index=df.index)),
        "no_store": df["store_id"].isna(),
        "unknown_store": ~df["store_id"].isin(set(stores["store_id"])),
        "no_category": df["category"].isna(),
        "unknown_category": ~df["category"].isin(set(prices["category"])),
        "no_value": value.isna() | (value <= 0),
        "no_price": df["price"].isna() | (df["price"] <= 0),
        "end_before_start": df["end_date"].notna() & (df["end_date"] < df["effective_start"]),
        "not_in_window": df["effective_start"].isna() | (df["effective_start"] > we)
                         | (df["end_date"].notna() & (df["end_date"] < ws)),
    }
    reason = pd.Series(None, index=df.index, dtype=object)
    for name in B2B_EXCLUSION_REASONS:
        reason = reason.where(reason.notna() | ~checks[name].fillna(False).astype(bool), name)
    used = reason.isna()

    counts = {name: int((reason == name).sum()) for name in B2B_EXCLUSION_REASONS}
    counts["used"] = int(used.sum())
    counts["start_defaulted"] = int((used & defaulted).sum())
    counts["start_clamped"] = int((used & clamped).sum())
    out = df[used].assign(monthly_value=value[used]).reset_index(drop=True)
    return out, counts


def b2b_known_units(contracts: pd.DataFrame, window_start, window_end, decimals: int = 1) -> pd.DataFrame:
    """Daily B2B units per store, category and day in [window_start, window_end].

    Each contract adds monthly_value / price / days_in_month(day) on every day from effective_start to
    effective_end (NaT = open-ended). Contracts are summed unrounded per (store, category, day), then
    rounded to `decimals`; rows that round to 0 are dropped. Sorted by store_id, category, sale_date.
    """
    empty = pd.DataFrame({"sale_date": pd.Series(dtype="datetime64[ns]"), "store_id": pd.Series(dtype=object),
                          "category": pd.Series(dtype=object), "b2b_units": pd.Series(dtype=np.float64)})
    days = pd.DataFrame({"sale_date": pd.date_range(_day(window_start), _day(window_end), freq="D")})
    if contracts.empty or days.empty:
        return empty
    c = contracts[["store_id", "category", "monthly_value", "price", "effective_start", "effective_end"]]
    long = c.merge(days, how="cross")
    end = long["effective_end"].fillna(pd.Timestamp.max)
    long = long[(long["sale_date"] >= long["effective_start"]) & (long["sale_date"] <= end)]
    if long.empty:
        return empty
    long = long.assign(b2b_units=long["monthly_value"] / long["price"] / long["sale_date"].dt.days_in_month)
    out = long.groupby(["store_id", "category", "sale_date"], as_index=False)["b2b_units"].sum()
    out["b2b_units"] = np.round(out["b2b_units"].to_numpy(dtype=float), decimals)
    out = out[out["b2b_units"] > 0]
    out = out[_B2B_UNIT_COLUMNS].astype({"sale_date": "datetime64[ns]", "store_id": object, "category": object,
                                         "b2b_units": np.float64})
    return out.sort_values(["store_id", "category", "sale_date"]).reset_index(drop=True)


def b2b_forecast_rows(b2b: pd.DataFrame, stores: pd.DataFrame, retail_columns, run_values: dict) -> pd.DataFrame:
    """B2B units as forecast-table rows with exactly the retail frame's columns, in its order.

    demand_type = 'b2b', product_id None, discount_pct NaN, region from stores, forecast_units =
    b2b_units; forecast_p10 / forecast_p90 (= forecast_units) only if they are in retail_columns.
    Every run_values entry (model versions, run id, created_at) is copied to every row. No customer
    or opportunity column is carried over.
    """
    rows = b2b[["sale_date", "store_id", "category", "b2b_units"]].merge(
        stores[["store_id", "region"]], on="store_id", how="left")
    rows = rows.rename(columns={"b2b_units": "forecast_units"})
    rows["demand_type"] = DEMAND_B2B
    rows["product_id"] = pd.Series([None] * len(rows), index=rows.index, dtype=object)
    rows["discount_pct"] = np.nan
    for col in ("forecast_p10", "forecast_p90"):
        if col in retail_columns:
            rows[col] = rows["forecast_units"]
    for key, value in run_values.items():
        rows[key] = value
    missing = [c for c in retail_columns if c not in rows.columns]
    if missing:
        raise ValueError(f"b2b_forecast_rows has no value for column(s) {', '.join(missing)}: pass them in run_values")
    return rows[list(retail_columns)].reset_index(drop=True)


def validate_b2b_rows(rows: pd.DataFrame, columns) -> None:
    """Raise ValueError if b2b_forecast_rows output breaks the forecast-table rules for B2B rows.

    Checked: columns exactly `columns` in order; demand_type = 'b2b'; product_id and discount_pct
    missing; sale_date, store_id, category and region present; forecast_units finite and > 0;
    forecast_p10 / forecast_p90 (when in `columns`) equal to forecast_units; one row per (sale_date,
    store_id, category). An empty frame with the right columns is valid. The notebook calls this
    before any model registration, so a bad B2B row stops the run with the old table and aliases.
    """
    if list(rows.columns) != list(columns):
        raise ValueError(f"B2B rows have columns {list(rows.columns)}, expected {list(columns)}")
    problems = []
    if (rows["demand_type"] != DEMAND_B2B).any():
        problems.append(f"demand_type other than '{DEMAND_B2B}'")
    for col in ("product_id", "discount_pct"):
        if rows[col].notna().any():
            problems.append(f"{col} not missing")
    for col in ("sale_date", "store_id", "category", "region"):
        if rows[col].isna().any():
            problems.append(f"missing {col}")
    units = pd.to_numeric(rows["forecast_units"], errors="coerce")
    if not (np.isfinite(units) & (units > 0)).all():
        problems.append("forecast_units not a finite number > 0")
    for col in ("forecast_p10", "forecast_p90"):
        if col in rows.columns and not (rows[col] == rows["forecast_units"]).all():
            problems.append(f"{col} != forecast_units")
    if rows.duplicated(["sale_date", "store_id", "category"]).any():
        problems.append("more than one row per sale_date, store_id and category")
    if problems:
        raise ValueError(f"invalid B2B forecast rows: {'; '.join(problems)}")


def b2b_backtest_comparison(test: pd.DataFrame, b2b: pd.DataFrame, pred_col: str = "forecast") -> dict[str, float]:
    """Backtest error with and without B2B units at store x category x day.

    without = sum of pred_col; with = without + B2B units (0 where there is no B2B row). Groups: all,
    with_contracts = stores with at least one row in b2b (rounded B2B units > 0 on a test day), and
    without_contracts = every other store. Keys b2b_wape_{group}_{with|without},
    b2b_bias_{group}_{with|without} and b2b_stores_{group}; a group with no stores keeps only its store
    count. On without_contracts, with == without exactly (B2B units are 0 there).
    """
    keys = ["sale_date", "store_id", "category"]
    t = test[keys + [TARGET, pred_col]].copy()
    t["sale_date"] = _days(t["sale_date"])
    agg = t.groupby(keys, as_index=False)[[TARGET, pred_col]].sum()
    units = b2b[keys + ["b2b_units"]].copy()
    units["sale_date"] = _days(units["sale_date"])
    agg = agg.merge(units, on=keys, how="left")
    agg["b2b_units"] = agg["b2b_units"].fillna(0.0)
    agg["with"] = agg[pred_col] + agg["b2b_units"]

    with_stores = set(units["store_id"])
    groups = {
        "all": agg,
        "with_contracts": agg[agg["store_id"].isin(with_stores)],
        "without_contracts": agg[~agg["store_id"].isin(with_stores)],
    }
    out: dict[str, float] = {}
    for name, g in groups.items():
        out[f"b2b_stores_{name}"] = int(g["store_id"].nunique())
        if g.empty:
            continue
        out[f"b2b_wape_{name}_with"] = wape(g[TARGET], g["with"])
        out[f"b2b_wape_{name}_without"] = wape(g[TARGET], g[pred_col])
        out[f"b2b_bias_{name}_with"] = bias(g[TARGET], g["with"])
        out[f"b2b_bias_{name}_without"] = bias(g[TARGET], g[pred_col])
    return out
