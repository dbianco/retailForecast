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

from calendar_constants import HOLIDAYS

HORIZON = 28
LAGS = [28, 35, 42, 49, 364]  # same weekday, 4-7 weeks back, and one year back
CATEGORICAL = ["store_id", "product_id", "category", "region", "store_format"]
NUMERIC = (
    [f"lag_{lag}" for lag in LAGS]
    + ["mean_28_lag28", "mean_7_lag28", "discount_pct", "dow", "month", "day_of_year", "is_holiday", "is_xmas_peak"]
)
FEATURES = CATEGORICAL + NUMERIC
TARGET = "units_sold"


def build_panel(sales: pd.DataFrame, stores: pd.DataFrame, products: pd.DataFrame,
                promotions: pd.DataFrame, end_date: str | None = None) -> pd.DataFrame:
    """Full store x product x day grid from the first sales day to end_date
    (default: last sales day + HORIZON). Days without sales get 0 units;
    days after the last sale keep NaN units (they are the ones to forecast).

    Assumption: a missing store x product x day means nothing was sold, so it becomes a real 0. That is
    wrong in two cases. Days before a store opened (stores.open_date, when that column is present) are
    removed from the panel instead of becoming zeros. Rows the pipeline dropped as invalid (no store,
    negative units) cannot be told apart from days without sales here, so they also count as 0; the
    generator injects such rows on purpose and they are about 0.1% of the rows."""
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
    if "open_date" in stores.columns:
        opened = stores.set_index("store_id")["open_date"].pipe(pd.to_datetime)
        first_day = panel["store_id"].map(opened).fillna(pd.Timestamp.min)
        panel = panel[panel["sale_date"] >= first_day]  # no zeros before the store existed
    panel = panel.merge(products[["product_id", "category"]], on="product_id")
    panel["discount_pct"] = _discounts(panel, promotions)
    return panel.sort_values(["store_id", "product_id", "sale_date"]).reset_index(drop=True)


def _discounts(panel: pd.DataFrame, promotions: pd.DataFrame) -> np.ndarray:
    """Planned discount for each row (promotions are known in advance, so this is a valid future feature).

    Each promotion is expanded to one row per day it runs; the highest discount per (product, [region,] day)
    is then joined to the panel. Same result as testing every promotion against every panel row, without the
    promotions x rows cost."""
    if promotions.empty:
        return np.zeros(len(panel))
    start = pd.to_datetime(promotions["start_date"]).to_numpy("datetime64[D]")
    end = pd.to_datetime(promotions["end_date"]).to_numpy("datetime64[D]")
    days = np.clip((end - start).astype(int) + 1, 0, None)
    owner = np.repeat(np.arange(len(promotions)), days)
    offset = np.arange(days.sum()) - np.repeat(np.cumsum(days) - days, days)
    region = promotions["region"].where(promotions["region"].map(lambda r: isinstance(r, str) and bool(r)), "").to_numpy()
    expanded = pd.DataFrame({
        "product_id": promotions["product_id"].to_numpy()[owner],
        "region": region[owner],
        "sale_date": (start[owner] + offset.astype("timedelta64[D]")).astype("datetime64[ns]"),
        "promo_discount": promotions["discount_pct"].to_numpy(float)[owner],
    })
    keys = {"chain": ["product_id", "sale_date"], "region": ["product_id", "region", "sale_date"]}
    best = np.zeros(len(panel))
    for name, subset in (("chain", expanded[expanded["region"] == ""]), ("region", expanded[expanded["region"] != ""])):
        if subset.empty:
            continue
        top = subset.groupby(keys[name], as_index=False)["promo_discount"].max()
        joined = panel[keys[name]].merge(top, how="left", on=keys[name])["promo_discount"].fillna(0.0).to_numpy()
        best = np.maximum(best, joined)
    return best


def add_features(panel: pd.DataFrame) -> pd.DataFrame:
    df = panel.copy()
    g = df.groupby(["store_id", "product_id"], sort=False)[TARGET]
    for lag in LAGS:
        df[f"lag_{lag}"] = g.shift(lag)
    # Built-in grouped rolling windows (no Python lambda per series); results come back in the panel's row order
    shifted = df.assign(_shifted=g.shift(HORIZON)).groupby(["store_id", "product_id"], sort=False)["_shifted"]
    df["mean_28_lag28"] = shifted.rolling(28, min_periods=7).mean().droplevel([0, 1]).reindex(df.index)
    df["mean_7_lag28"] = shifted.rolling(7, min_periods=3).mean().droplevel([0, 1]).reindex(df.index)

    d = df["sale_date"]
    df["dow"] = d.dt.dayofweek
    df["month"] = d.dt.month
    df["day_of_year"] = d.dt.dayofyear
    df["is_holiday"] = [int((m, x) in HOLIDAYS) for m, x in zip(d.dt.month, d.dt.day)]
    df["is_xmas_peak"] = ((d.dt.month == 12) & d.dt.day.between(15, 24)).astype(int)
    return df


DEFAULT_PARAMS = dict(loss="poisson", learning_rate=0.08, max_iter=400, max_leaf_nodes=63,
                      min_samples_leaf=40, l2_regularization=1.0, random_state=42)


QUANTILES = (0.1, 0.9)  # low and high estimate: an 80% range


def train_model(train: pd.DataFrame, loss: str | None = None, quantile: float | None = None, **params) -> Pipeline:
    """A scikit-learn Pipeline (encoder + gradient boosting). It uses only sklearn classes,
    so MLflow can log it, Unity Catalog can register it and Model Serving can serve it as is.

    Default is the Poisson point model. Pass quantile=q (loss defaults to "quantile") to train a model
    for that percentile with the same features, encoder and parameters."""
    if quantile is not None:
        loss = loss or "quantile"
        params["quantile"] = quantile
    if loss is not None:
        params["loss"] = loss
    encoder = ColumnTransformer(
        [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan), CATEGORICAL),
         ("num", "passthrough", NUMERIC)]
    )
    model = HistGradientBoostingRegressor(
        categorical_features=list(range(len(CATEGORICAL))), **{**DEFAULT_PARAMS, **params}
    )
    pipe = Pipeline([("encode", encoder), ("model", model)])
    pipe.fit(model_input(train), train[TARGET])
    return pipe


def enforce_interval(forecast, p10, p90):
    """Round to one decimal, then clip the bounds around the point forecast so that
    0 <= p10 <= forecast <= p90. The point forecast is never modified. Returns (p10, p90)."""
    f = np.round(np.asarray(forecast, float), 1)
    low = np.minimum(np.maximum(np.round(np.asarray(p10, float), 1), 0.0), f)
    high = np.maximum(np.round(np.asarray(p90, float), 1), f)
    return low, high


def interval_coverage(actual, p10, p90) -> float:
    """Share of rows with p10 <= actual <= p90 (bounds inclusive). NaN for empty input."""
    actual, p10, p90 = (np.asarray(x, float) for x in (actual, p10, p90))
    if actual.size == 0:
        return float("nan")
    return float(np.mean((actual >= p10) & (actual <= p90)))


def model_input(df: pd.DataFrame) -> pd.DataFrame:
    """The exact columns and types the model expects."""
    X = df[FEATURES].copy()
    X[NUMERIC] = X[NUMERIC].astype(float)
    return X


def seasonal_naive(df: pd.DataFrame) -> pd.Series:
    """Baseline: average of the same weekday 4 to 7 weeks earlier."""
    return df[["lag_28", "lag_35", "lag_42", "lag_49"]].mean(axis=1)


def wape(actual, forecast) -> float:
    """Weighted absolute percentage error: sum |error| / sum actual. NaN when total actual is zero
    (the ratio is undefined; NaN is explicit, a number such as 0 would look like a perfect forecast)."""
    actual, forecast = np.asarray(actual, float), np.asarray(forecast, float)
    total = actual.sum()
    if total == 0:
        return float("nan")
    return float(np.abs(actual - forecast).sum() / total)


def bias(actual, forecast) -> float:
    """Positive = over-forecast. NaN when total actual is zero."""
    actual, forecast = np.asarray(actual, float), np.asarray(forecast, float)
    total = actual.sum()
    if total == 0:
        return float("nan")
    return float((forecast - actual).sum() / total)


def finite_metrics(metrics: dict) -> dict:
    """Only the metrics that have a value: MLflow should not receive NaN."""
    return {k: v for k, v in metrics.items() if np.isfinite(v)}


PROMOTION_TOLERANCE = 0.02  # a candidate may be this much (relative) worse than the champion and still replace it


def should_promote(candidate_wape: float, champion_wape: float | None, tolerance: float = PROMOTION_TOLERANCE) -> bool:
    """Champion gate: promote when there is no champion yet (or its backtest WAPE is unknown), or when the
    candidate's backtest WAPE is not worse than the champion's by more than the relative tolerance.
    A candidate without a usable WAPE is never promoted."""
    if candidate_wape is None or not np.isfinite(candidate_wape):
        return False
    if champion_wape is None or not np.isfinite(champion_wape):
        return True
    return candidate_wape <= champion_wape * (1 + tolerance)


def split_backtest(features: pd.DataFrame):
    """Train on everything up to the last HORIZON days of actuals; test on those days."""
    known = features[features[TARGET].notna() & features["lag_49"].notna()]
    cutoff = known["sale_date"].max() - pd.Timedelta(days=HORIZON)
    return known[known["sale_date"] <= cutoff], known[known["sale_date"] > cutoff], cutoff


def accuracy_table(test: pd.DataFrame, pred_col: str = "forecast",
                   p10_col: str | None = None, p90_col: str | None = None) -> pd.DataFrame:
    """Backtest error per store and product, worst first: tells planners where to double-check.
    With p10_col and p90_col it also reports interval_coverage and mean_interval_width per pair."""
    rows = []
    for (s, p), grp in test.groupby(["store_id", "product_id"]):
        row = {
            "store_id": s, "product_id": p, "category": grp["category"].iat[0],
            "actual_units": float(grp[TARGET].sum()), "forecast_units": float(grp[pred_col].sum()),
            "wape": wape(grp[TARGET], grp[pred_col]), "bias": bias(grp[TARGET], grp[pred_col]),
        }
        if p10_col and p90_col:
            row["interval_coverage"] = interval_coverage(grp[TARGET], grp[p10_col], grp[p90_col])
            row["mean_interval_width"] = float((grp[p90_col] - grp[p10_col]).mean())
        rows.append(row)
    # Series with no actual units have no defined error (NaN): sorted last here, and filtered out of the watchlist query.
    return pd.DataFrame(rows).sort_values("wape", ascending=False, na_position="last").reset_index(drop=True)


# ---------------------------------------------------------------------------------------------------------------------
# B2B contracts as known future demand (F5). An additive line next to the retail forecast: the retail models never see it.
# ---------------------------------------------------------------------------------------------------------------------

PRICE_WINDOW_DAYS = 90   # window of the average category price and of the product mix
CONTRACT_REASONS = [     # blocking reasons first (zero units), then the non-blocking one (the contract still contributes)
    "no_store", "no_category", "no_price", "non_positive_value", "no_start_date_and_no_close_date",
    "multiple_store_tags", "multiple_category_tags", "start_date_fallback",
]
KNOWN_UNITS_COLUMNS = ["store_id", "category", "sale_date", "b2b_units", "contract_count"]


def category_avg_price(sales: pd.DataFrame, products: pd.DataFrame, as_of=None, days: int = PRICE_WINDOW_DAYS) -> pd.Series:
    """Average net price per category (USD per unit), chain-wide.

    Units-weighted over the last ``days`` days up to ``as_of`` (default: last sale day): SUM(net_revenue) / SUM(units_sold),
    so discounts are included. A category with no sales in the window falls back to the mean list ``unit_price`` of its
    products. A category with neither is absent from the result: its contracts have no price.
    ``sales`` needs sale_date, category, units_sold, net_revenue; ``products`` needs category, unit_price."""
    dates = pd.to_datetime(sales["sale_date"])
    end = pd.Timestamp(as_of) if as_of is not None else dates.max()
    recent = sales[(dates > end - pd.Timedelta(days=days)) & (dates <= end)]
    totals = recent.groupby("category")[["net_revenue", "units_sold"]].sum()
    totals = totals[totals["units_sold"] > 0]
    weighted = totals["net_revenue"] / totals["units_sold"]
    listed = products.groupby("category")["unit_price"].mean()
    price = weighted.combine_first(listed)
    return price[price > 0].rename("avg_price")


def classify_contracts(contracts: pd.DataFrame, avg_price: pd.Series) -> pd.DataFrame:
    """Add ``reason`` (the blocking reason, else None), ``contributes`` (bool) and ``start_date_fallback`` (bool).

    Input: rows of gold_b2b_contracts (store_id, category, monthly_value, start_date and, when present, usable,
    unusable_reason, start_date_source). Reasons decided by the pipeline are kept; ``no_price`` is added here because it
    depends on the sales mix. A usable contract that starts on its close date is flagged ``start_date_fallback``: it still
    contributes, the flag is only for visibility."""
    c = contracts.copy().reset_index(drop=True)
    reason = c["unusable_reason"] if "unusable_reason" in c else pd.Series([None] * len(c), dtype=object)
    reason = reason.astype(object).where(reason.notna(), None)
    if "usable" in c:
        reason = reason.where(c["usable"].astype(bool) | reason.notna(), "no_store")  # unusable without a reason: never silent
    price = c["category"].map(avg_price) if len(c) else pd.Series(dtype=float)
    reason = reason.where(reason.notna() | price.fillna(0).gt(0), "no_price")
    start = pd.to_datetime(c["start_date"]) if len(c) else pd.Series(dtype="datetime64[ns]")
    reason = reason.where(reason.notna() | start.notna(), "no_start_date_and_no_close_date")
    c["reason"] = reason
    c["contributes"] = reason.isna()
    source = c["start_date_source"] if "start_date_source" in c else pd.Series(["field"] * len(c), index=c.index)
    c["start_date_fallback"] = c["contributes"] & source.eq("close_date")
    return c


def contract_quality(classified: pd.DataFrame) -> pd.DataFrame:
    """Contracts per reason (columns reason, contracts), every reason listed, zeros included: the data-quality table."""
    counts = classified["reason"].value_counts()
    rows = [{"reason": r, "contracts": int(counts.get(r, 0))} for r in CONTRACT_REASONS if r != "start_date_fallback"]
    rows.append({"reason": "start_date_fallback", "contracts": int(classified["start_date_fallback"].sum())})
    return pd.DataFrame(rows)


def contracts_known_at(contracts: pd.DataFrame, cutoff) -> pd.DataFrame:
    """Contracts that were won on or before ``cutoff`` (closed_date <= cutoff): what was known at that time."""
    closed = pd.to_datetime(contracts["closed_date"])
    return contracts[closed.notna() & (closed <= pd.Timestamp(cutoff))]


def b2b_daily_units(contracts: pd.DataFrame, avg_price: pd.Series, days) -> pd.DataFrame:
    """Known B2B units per store, category and day.

    For each contributing contract and each day from its start date onward (no end date):
        daily_units = monthly_value / avg_price(category) / days_in_month(day)
    where ``days_in_month`` is the length of the month the day falls in. Contracts of one store and category add up.
    Days before a start date and contracts that do not contribute produce no row. Columns: store_id, category, sale_date,
    b2b_units (>= 0), contract_count."""
    day_index = pd.DatetimeIndex(pd.to_datetime(list(days))).normalize()
    c = classify_contracts(contracts, avg_price)
    c = c[c["contributes"]]
    if c.empty or len(day_index) == 0:
        return pd.DataFrame(columns=KNOWN_UNITS_COLUMNS).astype(
            {"b2b_units": float, "contract_count": int, "sale_date": "datetime64[ns]"})
    c = c.assign(start=pd.to_datetime(c["start_date"]).dt.normalize(), price=c["category"].map(avg_price).astype(float))
    days_frame = pd.DataFrame({"sale_date": day_index})
    grid = c[["store_id", "category", "monthly_value", "start", "price"]].merge(days_frame, how="cross")
    grid = grid[grid["sale_date"] >= grid["start"]]
    grid["b2b_units"] = grid["monthly_value"].astype(float) / grid["price"] / grid["sale_date"].dt.days_in_month
    out = grid.groupby(["store_id", "category", "sale_date"], as_index=False).agg(
        b2b_units=("b2b_units", "sum"), contract_count=("b2b_units", "size"))
    return out.sort_values(["store_id", "category", "sale_date"]).reset_index(drop=True)[KNOWN_UNITS_COLUMNS]


def split_to_products(known_units: pd.DataFrame, history: pd.DataFrame, stores: pd.DataFrame, products: pd.DataFrame,
                      as_of=None, days: int = PRICE_WINDOW_DAYS) -> pd.DataFrame:
    """Spread each store x category x day figure over the category's products.

    Share of a product = its units in that store and category over the last ``days`` days before ``as_of`` (default: last
    sale day) divided by the store's units in the category. A store with no sales in the category uses the chain-wide mix;
    a category with no sales at all is split equally. Shares sum to 1 per store and category, so the product rows add up
    to the category figure (before rounding). ``history`` needs sale_date, store_id, product_id, units_sold;
    ``products`` needs product_id, category. Columns: store_id, product_id, category, sale_date, b2b_units."""
    if known_units.empty:
        return pd.DataFrame(columns=["store_id", "product_id", "category", "sale_date", "b2b_units"]).astype({"b2b_units": float})
    dates = pd.to_datetime(history["sale_date"])
    end = pd.Timestamp(as_of) if as_of is not None else dates.max()
    recent = history[(dates > end - pd.Timedelta(days=days)) & (dates <= end)]
    recent = recent.merge(products[["product_id", "category"]], on="product_id")
    by_store = recent.groupby(["store_id", "product_id"], as_index=False)["units_sold"].sum()
    chain = recent.groupby("product_id", as_index=False)["units_sold"].sum().rename(columns={"units_sold": "chain_units"})

    grid = stores[["store_id"]].merge(products[["product_id", "category"]], how="cross")
    grid = grid.merge(by_store, how="left", on=["store_id", "product_id"]).merge(chain, how="left", on="product_id")
    grid[["units_sold", "chain_units"]] = grid[["units_sold", "chain_units"]].fillna(0.0)
    key = ["store_id", "category"]
    store_total = grid.groupby(key)["units_sold"].transform("sum")
    chain_total = grid.groupby(key)["chain_units"].transform("sum")
    count = grid.groupby(key)["product_id"].transform("size")
    chain_share = np.where(chain_total > 0, grid["chain_units"] / chain_total.where(chain_total > 0, 1.0), 1.0 / count)
    grid["share"] = np.where(store_total > 0, grid["units_sold"] / store_total.where(store_total > 0, 1.0), chain_share)
    out = known_units[["store_id", "category", "sale_date", "b2b_units"]].merge(
        grid[["store_id", "product_id", "category", "share"]], on=key)
    out["b2b_units"] = out["b2b_units"] * out["share"]
    return out.drop(columns="share").sort_values(["store_id", "product_id", "sale_date"]).reset_index(drop=True)


def append_b2b_columns(forecast: pd.DataFrame, product_units: pd.DataFrame) -> pd.DataFrame:
    """Add ``b2b_units`` (>= 0, one decimal, 0 without contracts) and ``forecast_total`` (= forecast_units + b2b_units) to a
    forecast frame with store_id, product_id and sale_date. Every existing column keeps its values: the point forecast and
    the interval are never touched. ``product_units`` is the output of split_to_products."""
    out = forecast.copy()
    if product_units.empty:
        out["b2b_units"] = 0.0
    else:
        extra = product_units[["store_id", "product_id", "sale_date", "b2b_units"]].copy()
        extra["sale_date"] = pd.to_datetime(extra["sale_date"])
        extra = extra.groupby(["store_id", "product_id", "sale_date"], as_index=False)["b2b_units"].sum()
        keys = out[["store_id", "product_id"]].assign(sale_date=pd.to_datetime(out["sale_date"]))
        joined = keys.merge(extra, how="left", on=["store_id", "product_id", "sale_date"])
        out["b2b_units"] = joined["b2b_units"].fillna(0.0).to_numpy()
    out["b2b_units"] = np.round(np.maximum(out["b2b_units"].to_numpy(float), 0.0), 1)
    out["forecast_total"] = np.round(out["forecast_units"].to_numpy(float) + out["b2b_units"], 1)
    return out


def backtest_b2b_metrics(test: pd.DataFrame, product_units: pd.DataFrame, contract_stores, pred_col: str = "forecast") -> dict:
    """WAPE of the retail forecast alone and with the known B2B units added, overall and for stores without and with contracts.

    ``test`` has store_id, product_id, sale_date, units_sold and ``pred_col``. Keys: wape_retail_only, wape_with_b2b and the
    same two with the suffix _no_contract_stores or _contract_stores. For stores without contracts the two values are equal
    by construction. A group with no rows or no actual units gives NaN (drop it with finite_metrics)."""
    frame = test.rename(columns={pred_col: "forecast_units"})
    frame = append_b2b_columns(frame, product_units)
    in_group = frame["store_id"].isin(set(contract_stores))
    metrics = {}
    for suffix, mask in (("", np.ones(len(frame), bool)), ("_no_contract_stores", ~in_group), ("_contract_stores", in_group)):
        part = frame[mask]
        metrics[f"wape_retail_only{suffix}"] = wape(part[TARGET], part["forecast_units"])
        metrics[f"wape_with_b2b{suffix}"] = wape(part[TARGET], part["forecast_total"])
    return metrics


def no_contract_violations(frame: pd.DataFrame, contract_stores) -> int:
    """Regression guard: rows of stores without contracts where forecast_total differs from forecast_units. Must be 0."""
    free = frame[~frame["store_id"].isin(set(contract_stores))]
    return int((~np.isclose(free["forecast_total"], free["forecast_units"], rtol=0, atol=1e-9)).sum())
