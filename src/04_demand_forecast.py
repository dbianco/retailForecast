# Databricks notebook source
# MAGIC %md
# MAGIC # 04 - Demand forecast
# MAGIC
# MAGIC Forecasts daily units for every store and product over the next 28 days.
# MAGIC
# MAGIC 1. Reads the clean tables the pipeline produced (`silver_sales`, `dim_store`, `dim_product`, `dim_promotion`) and the won B2B contracts in `gold_crm_opportunities`. **B2B known demand** is computed right away, before any training or registration, so a failure there changes nothing: each won contract with a store, a category (`b2b_category`) and contract dates adds monthly value / average category net price (last 28 days, all stores; list price if no sales) / days in the month on every day from its start (never before the close date) to its end date (open-ended if empty). Contracts that cannot be used are counted per reason and printed. If `gold_crm_opportunities` does not have the B2B columns yet (`b2b_category`, `active`, `contract_start_date`, `contract_end_date`, added by the F5 CRM pipeline change), the B2B step is skipped: the run prints and warns the reason, tags both MLflow runs with `b2b_skipped_reason`, logs zero B2B counts and writes retail rows only, with the same values as without F5.
# MAGIC 2. **Backtest**: trains on all history except the last 28 days, forecasts those days and compares with a seasonal-naive baseline. It also compares the error with and without the B2B units (contracts and prices as known at the cutoff) for all stores, stores with contracts and stores without. Next to the point model it trains two quantile models, a low (10th percentile) and a high (90th percentile) estimate, and measures the interval coverage: the share of actual daily units inside the low-high range (target 75-85%; outside it the run warns but does not fail). Metrics go to MLflow and the per store/product error of the point forecast to the `forecast_accuracy` table.
# MAGIC 3. **Final models**: retrains the point, low and high models on all history and registers them in Unity Catalog as `demand_forecast`, `demand_forecast_p10` and `demand_forecast_p90` from one MLflow run. Each version is tagged with that run id (`model_set_run_id`) and its role, and the three `champion` aliases move only after all three are registered.
# MAGIC 4. **Scoring**: writes the next 28 days to `gold_demand_forecast`, ready for the dashboard and Genie. It holds two row types, marked by `demand_type`: `retail` rows per store and product (the model forecast) and `b2b` rows per store and category (known units from won contracts; `product_id` and `discount_pct` are NULL, p10 = p90 = units). Total demand for a store and category is the sum of `forecast_units` over both types. Each retail row has `forecast_units` (point forecast, unchanged), `forecast_p10` and `forecast_p90`, the three model versions and `model_set_run_id`. Separately trained quantile models can cross, so the low and high values are floored at 0 and clipped to the point forecast (low = min(low, point), high = max(high, point)) before rounding to one decimal: 0 <= p10 <= point <= p90 on every row. The backtest uses the same rule.
# MAGIC
# MAGIC Feature and model code lives in `forecast_lib.py` next to this notebook.

# COMMAND ----------

# MAGIC %pip install -q "mlflow>=3" "scikit-learn>=1.4"

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

import warnings
from datetime import datetime, timezone

import mlflow
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from mlflow.models import infer_signature

from forecast_lib import (B2B_EXCLUSION_REASONS, B2B_OPPORTUNITY_COLUMNS, B2B_PRICE_WINDOW_DAYS, COVERAGE_TARGET,
                          DEFAULT_PARAMS, DEMAND_RETAIL, HORIZON, QUANTILE_HIGH, QUANTILE_LOW, QUANTILE_PARAMS, TARGET,
                          accuracy_table, add_features, b2b_backtest_comparison, b2b_forecast_rows,
                          b2b_known_units, b2b_missing_columns, bias, build_panel, category_prices, coverage_warning,
                          interval_coverage, model_input, no_opportunities, order_intervals, prepare_contracts,
                          seasonal_naive, split_backtest, train_model, train_quantile_model, validate_b2b_rows, wape)
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "retail_demo")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")


def fq(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{table}"


MODEL_NAME = fq("demand_forecast")
# Point, low and high models: role -> (MLflow artifact name, Unity Catalog model name)
MODELS = {"point": ("model", MODEL_NAME), "p10": ("model_p10", f"{MODEL_NAME}_p10"), "p90": ("model_p90", f"{MODEL_NAME}_p90")}
INTERVAL_PARAMS = {
    "quantile_low": QUANTILE_LOW, "quantile_high": QUANTILE_HIGH,
    "coverage_target_min": COVERAGE_TARGET[0], "coverage_target_max": COVERAGE_TARGET[1],
    **{f"quantile_model_{k}": v for k, v in QUANTILE_PARAMS.items()},
}
# gold_demand_forecast columns before the run values (model versions, run id, created_at), in table order.
FORECAST_DATA_COLUMNS = ["sale_date", "store_id", "product_id", "category", "region", "demand_type", "discount_pct",
                         "forecast_units", "forecast_p10", "forecast_p90"]
B2B_ACTUALS_NOTE = ("Actuals are retail sales only; B2B deliveries are not in the history, so error with B2B for "
                    "stores with contracts includes the B2B units as over-forecast by construction.")
user = spark.sql("SELECT current_user()").first()[0]
mlflow.set_experiment(f"/Users/{user}/retail-demand-forecast")
mlflow.set_registry_uri("databricks-uc")

# COMMAND ----------

# MAGIC %md ## 1. Load clean data and build features

# COMMAND ----------

sales = spark.table(fq("silver_sales")).select("sale_date", "store_id", "product_id", "units_sold", "net_revenue").toPandas()
stores = spark.table(fq("dim_store")).toPandas()
products = spark.table(fq("dim_product")).toPandas()  # includes unit_price (B2B list-price fallback)
promotions = spark.table(fq("dim_promotion")).toPandas()
# Won B2B contracts (one row per opportunity). Opportunity ids stay in memory for the counts and are
# never written to a table. Until the F5 CRM pipeline change is deployed, gold_crm_opportunities has no
# B2B columns: the B2B step is then skipped with a logged reason and the run writes retail rows only.
CRM_TABLE = fq("gold_crm_opportunities")
b2b_missing = b2b_missing_columns(spark.table(CRM_TABLE).columns if spark.catalog.tableExists(CRM_TABLE) else [])
if not b2b_missing:
    B2B_SKIPPED_REASON = None
    opportunities = (spark.table(CRM_TABLE)
                     .select(*[F.col(src).alias(dst) for src, dst in B2B_OPPORTUNITY_COLUMNS.items()])
                     .toPandas())
else:
    B2B_SKIPPED_REASON = (f"B2B known demand skipped: {CRM_TABLE} has no column(s) {', '.join(b2b_missing)} "
                          "(the F5 CRM pipeline change is not deployed); retail rows only")
    print(f"WARNING: {B2B_SKIPPED_REASON}")
    warnings.warn(B2B_SKIPPED_REASON)
    opportunities = no_opportunities()

panel = build_panel(sales, stores, products, promotions)
features = add_features(panel)
print(f"{len(features):,} rows; history {panel['sale_date'].min().date()} to {sales['sale_date'].max()}")

# COMMAND ----------

# MAGIC %md ### B2B contracts as known demand for the next 28 days
# MAGIC
# MAGIC Computed before the backtest and before any model is registered, including the B2B rows for `gold_demand_forecast`, which are built and checked here (`validate_b2b_rows`); only the run values are added after registration. If this step fails the notebook stops with no registry change and no table write. An empty result (no contract active in the window) is not a failure; the table then holds only retail rows.

# COMMAND ----------


def b2b_price_params(prices: pd.DataFrame) -> dict:
    """MLflow params for the category prices used to convert contract values into units."""
    params = {"b2b_price_window_days": B2B_PRICE_WINDOW_DAYS,
              "b2b_price_window_start": str(prices["window_start"].iat[0].date()),
              "b2b_price_window_end": str(prices["window_end"].iat[0].date())}
    for row in prices.itertuples():
        key = row.category.lower().replace(" ", "_")
        params[f"b2b_price_{key}"] = round(row.price, 2)
        params[f"b2b_price_source_{key}"] = row.source
    return params


def b2b_count_metrics(counts: dict) -> dict:
    """MLflow metrics for the contracts used and excluded per reason."""
    return {"b2b_contracts_used": counts["used"],
            **{f"b2b_contracts_excluded_{r}": counts[r] for r in B2B_EXCLUSION_REASONS},
            "b2b_contracts_start_defaulted": counts["start_defaulted"],
            "b2b_contracts_start_clamped": counts["start_clamped"]}


def print_b2b_counts(label: str, counts: dict) -> None:
    """One line per non-zero exclusion reason, so contracts to fix in Odoo show in the job log."""
    print(f"B2B {label}: {counts['used']} contracts used "
          f"({counts['start_defaulted']} start defaulted to the close date, {counts['start_clamped']} start clamped)")
    for r in B2B_EXCLUSION_REASONS:
        if counts[r]:
            print(f"  excluded {r}: {counts[r]}")


last_sales_day = pd.Timestamp(sales["sale_date"].max())
forecast_start, forecast_end = last_sales_day + pd.Timedelta(days=1), last_sales_day + pd.Timedelta(days=HORIZON)
prices_final = category_prices(sales, products, price_end=last_sales_day)
contracts_final, counts_final = prepare_contracts(opportunities, stores, prices_final, forecast_start, forecast_end)
b2b_final = b2b_known_units(contracts_final, forecast_start, forecast_end)
print_b2b_counts(f"forecast window {forecast_start.date()} to {forecast_end.date()}", counts_final)
print(f"{len(b2b_final):,} B2B rows, {b2b_final['b2b_units'].sum():,.1f} units")
display(prices_final)
# The B2B table rows are built and validated here too, before any registration or alias move (FR-016).
# Only the run values (model versions, run id, created_at) are added after registration, in section 4.
b2b_rows = b2b_forecast_rows(b2b_final, stores, FORECAST_DATA_COLUMNS, {})
validate_b2b_rows(b2b_rows, FORECAST_DATA_COLUMNS)

# COMMAND ----------

# MAGIC %md ## 2. Backtest: last 28 days held out

# COMMAND ----------

train, test, cutoff = split_backtest(features)

with mlflow.start_run(run_name="backtest"):
    model = train_model(train)
    model_p10 = train_quantile_model(train, QUANTILE_LOW)
    model_p90 = train_quantile_model(train, QUANTILE_HIGH)
    test = test.copy()
    test["forecast"] = model.predict(model_input(test))
    test["naive"] = seasonal_naive(test)

    metrics = {
        "wape": wape(test[TARGET], test["forecast"]),
        "bias": bias(test[TARGET], test["forecast"]),
        "naive_wape": wape(test[TARGET], test["naive"]),
        "naive_bias": bias(test[TARGET], test["naive"]),
    }
    weekly = test.assign(week=test["sale_date"].dt.to_period("W")).groupby(["week", "store_id", "product_id"])[[TARGET, "forecast"]].sum()
    metrics["weekly_wape"] = wape(weekly[TARGET], weekly["forecast"])
    promo = test[test["discount_pct"] > 0]
    metrics["promo_days_wape"] = wape(promo[TARGET], promo["forecast"])
    metrics["promo_days_naive_wape"] = wape(promo[TARGET], promo["naive"])

    mlflow.log_params({**DEFAULT_PARAMS, "horizon_days": HORIZON, "cutoff": str(cutoff.date())})
    mlflow.log_metrics(metrics)
    accuracy = accuracy_table(test)
    mlflow.log_table(accuracy, "accuracy_by_store_product.json")

    # Prediction intervals. test["forecast"] stays the raw point prediction, so the metrics above and
    # forecast_accuracy do not change. Every interval number below uses the ordered and rounded values,
    # the same rule as the published forecast.
    X_test = model_input(test)
    bands, crossed = order_intervals(model_p10.predict(X_test), test["forecast"], model_p90.predict(X_test))
    cov = interval_coverage(test[TARGET], bands["forecast_p10"], bands["forecast_p90"])
    is_promo = test["discount_pct"] > 0
    promo_cov = (interval_coverage(test.loc[is_promo, TARGET], bands.loc[is_promo, "forecast_p10"],
                                   bands.loc[is_promo, "forecast_p90"])["coverage"] if is_promo.any() else float("nan"))
    interval_metrics = {
        "interval_coverage": cov["coverage"],
        "interval_share_below_p10": cov["share_below"],
        "interval_share_above_p90": cov["share_above"],
        "promo_days_interval_coverage": promo_cov,
        "interval_crossed_rows_backtest": crossed,
        "interval_crossed_rows_backtest_share": crossed / len(test),
    }

    # Relative interval width versus backtest error (WAPE) per store x product. WAPE is a proxy:
    # it measures forecast error, not day-to-day demand variability. Informational, no warning.
    pair_sums = (bands.join(test[["store_id", "product_id"]])
                 .groupby(["store_id", "product_id"])[["forecast_p10", "forecast_units", "forecast_p90"]].sum())
    relative_width = ((pair_sums["forecast_p90"] - pair_sums["forecast_p10"]) / pair_sums["forecast_units"]).rename("relative_width")
    width_vs_error = (accuracy.join(relative_width, on=["store_id", "product_id"])[["wape", "relative_width"]]
                      .replace([np.inf, -np.inf], np.nan).dropna().sort_values("wape", kind="mergesort"))
    decile = max(1, len(width_vs_error) // 10)
    bottom_width = width_vs_error["relative_width"].head(decile).mean()
    interval_metrics["interval_width_wape_spearman"] = float(width_vs_error["relative_width"].corr(width_vs_error["wape"], method="spearman"))
    interval_metrics["interval_width_ratio_top_vs_bottom_decile"] = (
        float(width_vs_error["relative_width"].tail(decile).mean() / bottom_width) if bottom_width > 0 else float("nan"))

    mlflow.log_params(INTERVAL_PARAMS)
    mlflow.log_metrics(interval_metrics)
    coverage_text = coverage_warning(cov["coverage"])
    mlflow.set_tag("coverage_in_target", "false" if coverage_text else "true")

    # B2B comparison: contracts and prices as known at the cutoff (no leakage), store x category x day.
    # The retail metrics above keep their names and values.
    bt_start, bt_end = cutoff + pd.Timedelta(days=1), cutoff + pd.Timedelta(days=HORIZON)
    prices_bt = category_prices(sales, products, price_end=cutoff)
    contracts_bt, counts_bt = prepare_contracts(opportunities, stores, prices_bt, bt_start, bt_end, cutoff=cutoff)
    b2b_bt = b2b_known_units(contracts_bt, bt_start, bt_end)
    b2b_metrics = {**b2b_backtest_comparison(test, b2b_bt), **b2b_count_metrics(counts_bt),
                   "b2b_units_backtest_total": float(b2b_bt["b2b_units"].sum())}
    mlflow.log_params(b2b_price_params(prices_bt))
    mlflow.log_metrics(b2b_metrics)
    mlflow.set_tag("b2b_actuals_note", B2B_ACTUALS_NOTE)
    if B2B_SKIPPED_REASON:
        mlflow.set_tag("b2b_skipped_reason", B2B_SKIPPED_REASON)

print({k: round(v, 3) for k, v in metrics.items()})
print({k: round(v, 3) for k, v in interval_metrics.items()})
print(f"Relative interval width vs backtest error (WAPE), per store x product (a proxy for error, not demand variability): "
      f"Spearman {interval_metrics['interval_width_wape_spearman']:.3f}, "
      f"mean width of the top WAPE decile / bottom decile {interval_metrics['interval_width_ratio_top_vs_bottom_decile']:.2f}")
if coverage_text:
    print(f"WARNING: {coverage_text}")
    warnings.warn(coverage_text)

print_b2b_counts(f"backtest window {bt_start.date()} to {bt_end.date()}", counts_bt)
print("with_contracts = stores with at least one B2B units row in the test window; contracts that are active "
      "but excluded, or round to 0 units, count as without.")
display(pd.DataFrame([
    {"group": g, "stores": b2b_metrics[f"b2b_stores_{g}"],
     "wape_without_b2b": b2b_metrics.get(f"b2b_wape_{g}_without"), "wape_with_b2b": b2b_metrics.get(f"b2b_wape_{g}_with"),
     "bias_without_b2b": b2b_metrics.get(f"b2b_bias_{g}_without"), "bias_with_b2b": b2b_metrics.get(f"b2b_bias_{g}_with")}
    for g in ("all", "with_contracts", "without_contracts")]))
print(B2B_ACTUALS_NOTE)

(spark.createDataFrame(accuracy)
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(fq("forecast_accuracy")))
display(accuracy.head(10))

# COMMAND ----------

# MAGIC %md ## 3. Final models on all history, registered in Unity Catalog
# MAGIC
# MAGIC The point, low (p10) and high (p90) models are logged in one MLflow run and registered as `demand_forecast`, `demand_forecast_p10` and `demand_forecast_p90`. Each new version gets the tags `model_set_run_id` (that run id) and `model_role` (`point`, `p10` or `p90`). The three `champion` aliases move only after all three versions are registered and tagged, and the table in section 4 is written only after that, so a failure leaves the previous table and aliases in place.
# MAGIC
# MAGIC **Recovery note.** If the run stops between two alias moves, the aliases point to a mixed set (their `model_set_run_id` tags differ) while `gold_demand_forecast` still holds the previous set. Either re-run this notebook, or point each `champion` alias back to the version whose `model_set_run_id` tag equals the `model_set_run_id` column of `gold_demand_forecast`. Consumers that load the three models should check that the three tags are equal.

# COMMAND ----------

known = features[features[TARGET].notna() & features["lag_49"].notna()]
future = features[features[TARGET].isna()].copy()

with mlflow.start_run(run_name="final") as run:
    final_models = {
        "point": train_model(known),
        "p10": train_quantile_model(known, QUANTILE_LOW),
        "p90": train_quantile_model(known, QUANTILE_HIGH),
    }
    sample = model_input(known.sample(1000, random_state=1))
    infos = {}
    for role, (artifact, registered_name) in MODELS.items():
        infos[role] = mlflow.sklearn.log_model(
            final_models[role],
            name=artifact,
            signature=infer_signature(sample, final_models[role].predict(sample)),
            input_example=sample.head(5),
            registered_model_name=registered_name,
            serialization_format="cloudpickle",  # model built by this notebook, so a pickle format is safe
        )
    mlflow.log_params({**DEFAULT_PARAMS, "horizon_days": HORIZON, "trained_through": str(known["sale_date"].max().date())})
    mlflow.log_params(INTERVAL_PARAMS)
    mlflow.log_params(b2b_price_params(prices_final))
    mlflow.log_metrics({**b2b_count_metrics(counts_final), "b2b_rows_forecast": len(b2b_final),
                        "b2b_units_forecast_total": float(b2b_final["b2b_units"].sum())})
    if B2B_SKIPPED_REASON:
        mlflow.set_tag("b2b_skipped_reason", B2B_SKIPPED_REASON)

final_model = final_models["point"]
run_id = run.info.run_id
versions = {role: info.registered_model_version for role, info in infos.items()}
version = versions["point"]
client = MlflowClient()
for role, (_, registered_name) in MODELS.items():
    client.set_model_version_tag(registered_name, versions[role], "model_set_run_id", run_id)
    client.set_model_version_tag(registered_name, versions[role], "model_role", role)
# Aliases last: all three versions are registered and tagged at this point.
for role, (_, registered_name) in MODELS.items():
    client.set_registered_model_alias(registered_name, "champion", versions[role])
    print(f"Registered {registered_name} version {versions[role]} as @champion")

# COMMAND ----------

# MAGIC %md ## 4. Score the next 28 days

# COMMAND ----------

X_future = model_input(future)
bands, crossed = order_intervals(final_models["p10"].predict(X_future),
                                 pd.Series(final_model.predict(X_future), index=future.index),
                                 final_models["p90"].predict(X_future))
future[["forecast_p10", "forecast_units", "forecast_p90"]] = bands
with mlflow.start_run(run_id=run_id):  # reopen the final run to log the scoring counts
    mlflow.log_metrics({"interval_crossed_rows_forecast": crossed,
                        "interval_crossed_rows_forecast_share": crossed / len(future)})

retail = future[[c for c in FORECAST_DATA_COLUMNS if c != "demand_type"]].copy()
retail.insert(retail.columns.get_loc("region") + 1, "demand_type", DEMAND_RETAIL)
run_values = {"model_version": int(version), "model_version_p10": int(versions["p10"]),
              "model_version_p90": int(versions["p90"]), "model_set_run_id": run_id,
              "created_at": datetime.now(timezone.utc)}
# B2B rows were built and validated in section 1, before registration; here both row types only get the
# same run values. One overwrite of both row types, so readers never see one without the other. An empty
# B2B frame writes retail rows only.
for frame in (retail, b2b_rows):
    for key, value in run_values.items():
        frame[key] = value
forecast = pd.concat([retail, b2b_rows], ignore_index=True) if len(b2b_rows) else retail
forecast["sale_date"] = pd.to_datetime(forecast["sale_date"]).dt.date

(spark.createDataFrame(forecast)
    # B2B rows: discount_pct is NULL, not NaN
    .withColumn("discount_pct", F.when(F.isnan("discount_pct"), F.lit(None).cast("double")).otherwise(F.col("discount_pct")))
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(fq("gold_demand_forecast")))

spark.sql(f"COMMENT ON TABLE {fq('gold_demand_forecast')} IS "
          f"'Daily unit forecast for the next {HORIZON} days. demand_type = retail: one row per store and product "
          f"(model forecast; forecast_p10 / forecast_p90 = 10th / 90th percentile of daily units, about 8 days in 10 "
          f"fall between them; do not sum them over several days as an 80% interval). demand_type = b2b: one row per "
          f"store and category with units from won Odoo B2B contracts (monthly value / average category price / days "
          f"in month); product_id and discount_pct are NULL and p10 = p90 = forecast_units. Total demand for a store "
          f"and category = SUM(forecast_units) over both types. Summed forecast_p10 / forecast_p90 over products or "
          f"row types give a conservative band, not the 10th/90th percentile of the total. Models: {MODEL_NAME} "
          f"v{version}, {MODEL_NAME}_p10 v{versions['p10']}, {MODEL_NAME}_p90 v{versions['p90']}; MLflow run {run_id}.'")
display(spark.table(fq("gold_demand_forecast")).groupBy("demand_type", "category")
        .sum("forecast_units", "forecast_p10", "forecast_p90").orderBy("demand_type", "category"))
