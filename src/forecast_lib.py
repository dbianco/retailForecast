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


def train_bounds(history):
    return {key: train_model(history, loss="quantile", quantile=q)
            for key, q in [("p10", .1), ("p90", .9)]}


def predict_bounds(models, rows, point):
    inputs = model_input(rows)
    low = np.maximum(0, models["p10"].predict(inputs))
    high = models["p90"].predict(inputs)
    return np.minimum(point, low), np.maximum(point, high)


def contract_units(rows, contracts, products, as_of):
    """Share each recurring contract equally across the category's SKUs."""
    result = np.zeros(len(rows))
    categories = products.groupby("category").unit_price.agg(["mean", "size"])
    for c in contracts.itertuples():
        if c.category not in categories.index or pd.isna(c.start_date):
            continue
        start = pd.Timestamp(c.start_date)
        if pd.Timestamp(c.known_date) > pd.Timestamp(as_of) or pd.isna(c.known_date):
            continue
        match = (rows.store_id == c.store_id) & (rows.category == c.category) & (rows.sale_date >= start)
        denom = categories.loc[c.category, "mean"] * categories.loc[c.category, "size"]
        if denom > 0:
            result[match.to_numpy()] += c.expected_revenue / denom / rows.loc[match, "sale_date"].dt.days_in_month.to_numpy()
    return result
