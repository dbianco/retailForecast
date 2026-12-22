# Databricks notebook source
# MAGIC %md
# MAGIC # 04 - Demand forecast
# MAGIC
# MAGIC Forecasts daily units for every store and product over the next 28 days.
# MAGIC
# MAGIC 1. Reads the clean tables the pipeline produced (`silver_sales`, `dim_store`, `dim_product`, `dim_promotion`).
# MAGIC 2. **Backtest**: trains on all history except the last 28 days, forecasts those days and compares with a seasonal-naive baseline. Metrics go to MLflow and the per store/product error to the `forecast_accuracy` table.
# MAGIC    Two more models (10th and 90th percentile, quantile loss) give a low and a high estimate; the backtest records how often actuals fall inside that range (`interval_coverage`, target 75% to 85%).
# MAGIC 3. **Final models**: retrains three models on all history (expected value, 10th and 90th percentile) and registers them in Unity Catalog as `demand_forecast`, `demand_forecast_p10` and `demand_forecast_p90`. The new versions get the alias `champion` together, only if the point model's backtest WAPE is not worse than the current champion's (within a small tolerance), and only after the tables below are written.
# MAGIC 4. **Scoring**: writes the next 28 days to `gold_demand_forecast` (latest run only) with the champion models, including `forecast_p10` and `forecast_p90` (always `0 <= p10 <= forecast_units <= p90`), ready for the dashboard and Genie, and appends the same rows with their `run_id` and `created_at` to `gold_demand_forecast_history`.
# MAGIC
# MAGIC 5. **Known B2B demand**: won B2B contracts from the CRM (`gold_b2b_contracts`) become daily units (`monthly value / average category price / days in month`, from the start date). They are written to `gold_b2b_known_units` and added to the forecast as a separate line: `b2b_units` and `forecast_total = forecast_units + b2b_units`. The retail models, `forecast_units`, `forecast_p10` and `forecast_p90` do not change. `gold_b2b_quality` counts contracts per data-quality reason. The backtest logs the WAPE with and without the B2B line, split by stores with and without contracts.
# MAGIC
# MAGIC Feature and model code lives in `forecast_lib.py` next to this notebook.

# COMMAND ----------

# MAGIC %pip install -q "mlflow>=3.1,<4" "scikit-learn==1.6.1"  # scikit-learn: same version as requirements-test.txt, so tests run what the notebook runs

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

from datetime import datetime, timezone

import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.models import infer_signature

from forecast_lib import (
    DEFAULT_PARAMS,
    HORIZON,
    QUANTILES,
    TARGET,
    accuracy_table,
    add_features,
    append_b2b_columns,
    b2b_daily_units,
    backtest_b2b_metrics,
    bias,
    build_panel,
    category_avg_price,
    classify_contracts,
    contract_quality,
    contracts_known_at,
    enforce_interval,
    finite_metrics,
    interval_coverage,
    model_input,
    no_contract_violations,
    seasonal_naive,
    should_promote,
    split_backtest,
    split_to_products,
    train_model,
    wape,
)

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "retail_demo")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")


def fq(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{table}"


MODEL_NAME = fq("demand_forecast")
QUANTILE_MODEL_NAMES = {q: fq(f"demand_forecast_p{round(q * 100)}") for q in QUANTILES}
P10_NAME, P90_NAME = (QUANTILE_MODEL_NAMES[q] for q in QUANTILES)
user = spark.sql("SELECT current_user()").first()[0]
mlflow.set_experiment(f"/Users/{user}/retail-demand-forecast")
mlflow.set_registry_uri("databricks-uc")

# COMMAND ----------

# MAGIC %md ## 1. Load clean data and build features

# COMMAND ----------

sales = spark.table(fq("silver_sales")).select("sale_date", "store_id", "product_id", "units_sold", "net_revenue").toPandas()
stores = spark.table(fq("dim_store")).toPandas()
products = spark.table(fq("dim_product")).toPandas()
promotions = spark.table(fq("dim_promotion")).toPandas()

# Won B2B contracts from the CRM pipeline (one row per contract; a contract value is never added to retail revenue)
contracts = spark.table(fq("gold_b2b_contracts")).toPandas()
sales_by_category = sales.merge(products[["product_id", "category"]], on="product_id")

panel = build_panel(sales, stores, products, promotions)
features = add_features(panel)
print(f"{len(features):,} rows; history {panel['sale_date'].min().date()} to {sales['sale_date'].max()}")

# COMMAND ----------

# MAGIC %md ## 2. Backtest: last 28 days held out

# COMMAND ----------

train, test, cutoff = split_backtest(features)

with mlflow.start_run(run_name="backtest"):
    model = train_model(train)
    test = test.copy()
    test["forecast"] = model.predict(model_input(test))
    test["naive"] = seasonal_naive(test)
    low_model = train_model(train, quantile=QUANTILES[0])
    high_model = train_model(train, quantile=QUANTILES[1])
    test["p10"], test["p90"] = enforce_interval(
        test["forecast"], low_model.predict(model_input(test)), high_model.predict(model_input(test)))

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

    metrics["interval_coverage"] = interval_coverage(test[TARGET], test["p10"], test["p90"])
    metrics["interval_width_mean"] = float((test["p90"] - test["p10"]).mean())
    with_sales = test[test[TARGET] > 0]
    coverage_with_sales = interval_coverage(with_sales[TARGET], with_sales["p10"], with_sales["p90"])  # diagnostic: zeros are easy to cover

    # Known B2B demand at the cutoff: only contracts won by then, priced with sales before the cutoff
    backtest_days = sorted(test["sale_date"].unique())
    backtest_contracts = contracts_known_at(contracts, cutoff)
    backtest_price = category_avg_price(sales_by_category, products, as_of=cutoff)
    backtest_known = b2b_daily_units(backtest_contracts, backtest_price, backtest_days)
    backtest_products = split_to_products(backtest_known, sales, stores, products, as_of=cutoff)
    backtest_contract_stores = classify_contracts(backtest_contracts, backtest_price).query("contributes")["store_id"].unique()
    b2b_metrics = backtest_b2b_metrics(test, backtest_products, backtest_contract_stores)
    # Stores without contracts must not change: the total equals the retail forecast for every one of their rows
    guard = append_b2b_columns(test.rename(columns={"forecast": "forecast_units"}), backtest_products)
    assert no_contract_violations(guard, backtest_contract_stores) == 0, "a store without contracts got B2B units"
    metrics.update(b2b_metrics)

    mlflow.log_params({**DEFAULT_PARAMS, "horizon_days": HORIZON, "cutoff": str(cutoff.date()),
                       "quantiles": ",".join(str(q) for q in QUANTILES)})
    mlflow.log_metrics(finite_metrics(metrics))  # undefined (NaN) metrics are skipped, not logged
    accuracy = accuracy_table(test, p10_col="p10", p90_col="p90")
    mlflow.log_table(accuracy, "accuracy_by_store_product.json")

print({k: round(v, 3) for k, v in metrics.items()})
print(f"Interval coverage on rows with actual > 0: {coverage_with_sales:.3f}")
if not 0.75 <= metrics["interval_coverage"] <= 0.85:
    print(f"WARNING: interval coverage {metrics['interval_coverage']:.3f} is outside the 0.75 to 0.85 target; "
          "tune the quantile models in forecast_lib.py")

# The region column carries the row filter of 05c_apply_access.sql (region-based access)
accuracy = accuracy.merge(stores[["store_id", "region"]], on="store_id", how="left")
(spark.createDataFrame(accuracy)
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(fq("forecast_accuracy")))
display(accuracy.head(10))

# COMMAND ----------

# MAGIC %md ## 3. Final models on all history, registered in Unity Catalog
# MAGIC Three models: expected value (`demand_forecast`) and the 10th and 90th percentile (`demand_forecast_p10`, `demand_forecast_p90`). They are promoted together.

# COMMAND ----------

known = features[features[TARGET].notna() & features["lag_49"].notna()]
future = features[features[TARGET].isna()].copy()

with mlflow.start_run(run_name="final") as run:
    final_model = train_model(known)
    sample = model_input(known.sample(min(1000, len(known)), random_state=1))
    info = mlflow.sklearn.log_model(
        final_model,
        name="model",
        signature=infer_signature(sample, final_model.predict(sample)),
        input_example=sample.head(5),
        registered_model_name=MODEL_NAME,
        serialization_format="cloudpickle",  # model built by this notebook, so a pickle format is safe
    )
    mlflow.log_params({**DEFAULT_PARAMS, "horizon_days": HORIZON, "trained_through": str(known["sale_date"].max().date())})

    quantile_models, quantile_versions = {}, {}
    for q, name in QUANTILE_MODEL_NAMES.items():
        quantile_models[q] = train_model(known, quantile=q)
        q_info = mlflow.sklearn.log_model(
            quantile_models[q],
            name=f"model_p{round(q * 100)}",
            signature=infer_signature(sample, quantile_models[q].predict(sample)),
            input_example=sample.head(5),
            registered_model_name=name,
            serialization_format="cloudpickle",
        )
        quantile_versions[q] = q_info.registered_model_version

version = info.registered_model_version
client = MlflowClient()
# The champion's own backtest WAPE is stored as a model version tag when it is promoted (see section 4).
client.set_model_version_tag(MODEL_NAME, version, "backtest_wape", f"{metrics['wape']:.6f}")
try:
    champion = client.get_model_version_by_alias(MODEL_NAME, "champion")
except mlflow.exceptions.MlflowException:  # no champion yet
    champion = None
champion_wape = float(champion.tags["backtest_wape"]) if champion is not None and "backtest_wape" in champion.tags else None
promote = should_promote(metrics["wape"], champion_wape)
print(f"Registered {MODEL_NAME} version {version}: backtest WAPE {metrics['wape']:.4f} vs champion {champion_wape} -> "
      f"{'promote' if promote else 'keep current champion'}")
for q, name in QUANTILE_MODEL_NAMES.items():
    client.set_model_version_tag(name, quantile_versions[q], "quantile", str(q))
    client.set_model_version_tag(name, quantile_versions[q], "paired_point_version", str(version))

def load_champion(name):
    """The champion model of a registered name, or None when it has no champion yet."""
    try:
        return mlflow.sklearn.load_model(f"models:/{name}@champion")
    except mlflow.exceptions.MlflowException:
        return None

# Score with the models that will be champion, so the table never comes from a rejected candidate
if promote:
    scoring_model, scoring_low, scoring_high = final_model, quantile_models[QUANTILES[0]], quantile_models[QUANTILES[1]]
    scoring_version = version
else:
    scoring_model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}@champion")
    scoring_low, scoring_high = load_champion(P10_NAME), load_champion(P90_NAME)
    scoring_version = champion.version
    if scoring_low is None or scoring_high is None:
        # The champion predates the quantile models (first run after F4): no range to keep, so the whole trio is promoted
        print("No quantile champion yet: promoting the new trio so the forecast has ranges")
        promote = True
        scoring_model, scoring_low, scoring_high = final_model, quantile_models[QUANTILES[0]], quantile_models[QUANTILES[1]]
        scoring_version = version

# COMMAND ----------

# MAGIC %md ## 4. Score the next 28 days

# COMMAND ----------

future_input = model_input(future)
future["forecast_units"] = scoring_model.predict(future_input).round(1)
future["forecast_p10"], future["forecast_p90"] = enforce_interval(
    future["forecast_units"], scoring_low.predict(future_input), scoring_high.predict(future_input))
forecast = future[["sale_date", "store_id", "product_id", "category", "region", "discount_pct",
                   "forecast_units", "forecast_p10", "forecast_p90"]].copy()
forecast["sale_date"] = forecast["sale_date"].dt.date

# Known B2B demand: a separate line next to the retail forecast (retail columns are not touched)
last_sale_day = pd.Timestamp(sales["sale_date"].max())
live_price = category_avg_price(sales_by_category, products, as_of=last_sale_day)
live_known = b2b_daily_units(contracts, live_price, sorted(future["sale_date"].unique()))
forecast = append_b2b_columns(forecast, split_to_products(live_known, sales, stores, products, as_of=last_sale_day))
forecast["model_version"] = int(scoring_version)
forecast["created_at"] = datetime.now(timezone.utc)
forecast["run_id"] = run.info.run_id  # MLflow run of the final training: ties every forecast row to its run

# Known units per store, category and day: the next 28 days (all contracts today) and the 28 backtest days (contracts known at the cutoff)
KNOWN_UNITS_SCHEMA = ("store_id STRING, category STRING, sale_date DATE, b2b_units DOUBLE, contract_count INT, run_id STRING, "
                      "region STRING")
known_units = pd.concat([backtest_known, live_known], ignore_index=True)
known_units["sale_date"] = known_units["sale_date"].dt.date
known_units["contract_count"] = known_units["contract_count"].astype("int32")
known_units["run_id"] = run.info.run_id
known_units = known_units.merge(stores[["store_id", "region"]], on="store_id", how="left")  # for the row filter
known_columns = ["store_id", "category", "sale_date", "b2b_units", "contract_count", "run_id", "region"]
(spark.createDataFrame(known_units[known_columns], schema=KNOWN_UNITS_SCHEMA)
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(fq("gold_b2b_known_units")))

# Contracts per data-quality reason, blocking or not (zero units for a blocked contract)
quality = contract_quality(classify_contracts(contracts, live_price))
quality["contracts"] = quality["contracts"].astype("int32")
quality["run_id"] = run.info.run_id
quality["created_at"] = datetime.now(timezone.utc)
(spark.createDataFrame(quality, schema="reason STRING, contracts INT, run_id STRING, created_at TIMESTAMP")
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(fq("gold_b2b_quality")))
display(spark.table(fq("gold_b2b_quality")))

# Latest forecast only: this is the table the dashboard and Genie read.
(spark.createDataFrame(forecast)
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(fq("gold_demand_forecast")))
# Every run is kept here (append), so past forecasts can be compared with actuals later.
(spark.createDataFrame(forecast)
    .write.mode("append").option("mergeSchema", "true")
    .saveAsTable(fq("gold_demand_forecast_history")))

spark.sql(f"COMMENT ON TABLE {fq('gold_demand_forecast')} IS "
          f"'Daily unit forecast per store and product for the next {HORIZON} days, from model {MODEL_NAME} version {scoring_version}'")
display(spark.table(fq("gold_demand_forecast")).groupBy("category").sum("forecast_units", "b2b_units", "forecast_total"))

# COMMAND ----------

# MAGIC %md ## 5. Promote the candidates
# MAGIC The three aliases move together, last, after `forecast_accuracy` and `gold_demand_forecast` are written, so a failed run never leaves a new champion without its tables.

# COMMAND ----------

# MlflowClient().set_registered_model_alias was observed to report
# success from a Free-Edition serverless job while leaving the alias
# unset (F4 T026 dry-run on 2026-12-21: the three tables and the
# backtest completed, backtest_wape and paired_point_version tags were
# written, but no @champion alias stuck on any of the three models and
# no exception reached the notebook). Call the UC REST API directly and
# verify, so a silent regression surfaces instead of writing a forecast
# table that the dashboard cannot resolve via @champion.
from databricks.sdk import WorkspaceClient

_workspace = WorkspaceClient()


def set_champion(name: str, model_version: int) -> None:
    _workspace.api_client.do(
        "PUT",
        f"/api/2.1/unity-catalog/models/{name}/aliases/champion",
        body={"version_num": int(model_version)},
    )
    resolved = _workspace.api_client.do(
        "GET", f"/api/2.1/unity-catalog/models/{name}/aliases/champion"
    )
    actual = int(resolved.get("version"))
    if actual != int(model_version):
        raise RuntimeError(
            f"Expected {name}@champion -> v{model_version}, got v{actual} after PUT"
        )


if promote:
    set_champion(MODEL_NAME, version)
    for q, name in QUANTILE_MODEL_NAMES.items():
        set_champion(name, quantile_versions[q])
    print(f"{MODEL_NAME} version {version} and its p10/p90 models are now @champion")
else:
    print(f"{MODEL_NAME} version {version} registered but not promoted; @champion stays on version {scoring_version}")
