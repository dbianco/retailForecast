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


def train_model(train: pd.DataFrame, **params) -> Pipeline:
    """A scikit-learn Pipeline (encoder + gradient boosting). It uses only sklearn classes,
    so MLflow can log it, Unity Catalog can register it and Model Serving can serve it as is."""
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


def accuracy_table(test: pd.DataFrame, pred_col: str = "forecast") -> pd.DataFrame:
    """Backtest error per store and product, worst first: tells planners where to double-check."""
    rows = []
    for (s, p), grp in test.groupby(["store_id", "product_id"]):
        rows.append({
            "store_id": s, "product_id": p, "category": grp["category"].iat[0],
            "actual_units": float(grp[TARGET].sum()), "forecast_units": float(grp[pred_col].sum()),
            "wape": wape(grp[TARGET], grp[pred_col]), "bias": bias(grp[TARGET], grp[pred_col]),
        })
    # Series with no actual units have no defined error (NaN): sorted last here, and filtered out of the watchlist query.
    return pd.DataFrame(rows).sort_values("wape", ascending=False, na_position="last").reset_index(drop=True)
