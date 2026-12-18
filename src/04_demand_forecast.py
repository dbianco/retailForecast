# Databricks notebook source
# MAGIC %md
# MAGIC # 04 - Demand forecast
# MAGIC
# MAGIC Forecasts daily units for every store and product over the next 28 days.
# MAGIC
# MAGIC 1. Reads the clean tables the pipeline produced (`silver_sales`, `dim_store`, `dim_product`, `dim_promotion`).
# MAGIC 2. **Backtest**: trains on all history except the last 28 days, forecasts those days and compares with a seasonal-naive baseline. Metrics go to MLflow and the per store/product error to the `forecast_accuracy` table.
# MAGIC 3. **Final model**: retrains on all history and registers it in Unity Catalog as `demand_forecast`. The new version gets the alias `champion` only if its backtest WAPE is not worse than the current champion's (within a small tolerance), and only after the tables below are written.
# MAGIC 4. **Scoring**: writes the next 28 days to `gold_demand_forecast` (latest run only) with the champion model, ready for the dashboard and Genie, and appends the same rows with their `run_id` and `created_at` to `gold_demand_forecast_history`.
# MAGIC
# MAGIC Feature and model code lives in `forecast_lib.py` next to this notebook.

# COMMAND ----------

# MAGIC %pip install -q "mlflow>=3.1,<4" "scikit-learn==1.6.1"  # scikit-learn: same version as requirements-test.txt, so tests run what the notebook runs

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

from datetime import datetime, timezone

import mlflow
from mlflow import MlflowClient
from mlflow.models import infer_signature

from forecast_lib import (
    DEFAULT_PARAMS,
    HORIZON,
    TARGET,
    accuracy_table,
    add_features,
    bias,
    build_panel,
    finite_metrics,
    model_input,
    seasonal_naive,
    should_promote,
    split_backtest,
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
user = spark.sql("SELECT current_user()").first()[0]
mlflow.set_experiment(f"/Users/{user}/retail-demand-forecast")
mlflow.set_registry_uri("databricks-uc")

# COMMAND ----------

# MAGIC %md ## 1. Load clean data and build features

# COMMAND ----------

sales = spark.table(fq("silver_sales")).select("sale_date", "store_id", "product_id", "units_sold").toPandas()
stores = spark.table(fq("dim_store")).toPandas()
products = spark.table(fq("dim_product")).toPandas()
promotions = spark.table(fq("dim_promotion")).toPandas()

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
    mlflow.log_metrics(finite_metrics(metrics))  # undefined (NaN) metrics are skipped, not logged
    accuracy = accuracy_table(test)
    mlflow.log_table(accuracy, "accuracy_by_store_product.json")

print({k: round(v, 3) for k, v in metrics.items()})

(spark.createDataFrame(accuracy)
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(fq("forecast_accuracy")))
display(accuracy.head(10))

# COMMAND ----------

# MAGIC %md ## 3. Final model on all history, registered in Unity Catalog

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
# Score with the model that will be champion, so the table never comes from a rejected candidate
scoring_model = final_model if promote else mlflow.sklearn.load_model(f"models:/{MODEL_NAME}@champion")
scoring_version = version if promote else champion.version

# COMMAND ----------

# MAGIC %md ## 4. Score the next 28 days

# COMMAND ----------

future["forecast_units"] = scoring_model.predict(model_input(future)).round(1)
forecast = future[["sale_date", "store_id", "product_id", "category", "region", "discount_pct", "forecast_units"]].copy()
forecast["sale_date"] = forecast["sale_date"].dt.date
forecast["model_version"] = int(scoring_version)
forecast["created_at"] = datetime.now(timezone.utc)
forecast["run_id"] = run.info.run_id  # MLflow run of the final training: ties every forecast row to its run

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
display(spark.table(fq("gold_demand_forecast")).groupBy("category").sum("forecast_units"))

# COMMAND ----------

# MAGIC %md ## 5. Promote the candidate
# MAGIC The alias moves last, after `forecast_accuracy` and `gold_demand_forecast` are written, so a failed run never leaves a new champion without its tables.

# COMMAND ----------

if promote:
    client.set_registered_model_alias(MODEL_NAME, "champion", version)
    print(f"{MODEL_NAME} version {version} is now @champion")
else:
    print(f"{MODEL_NAME} version {version} registered but not promoted; @champion stays on version {scoring_version}")
