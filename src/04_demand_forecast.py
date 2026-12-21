# Databricks notebook source
# MAGIC %md
# MAGIC # 04 - Demand forecast
# MAGIC
# MAGIC Forecasts daily units for every store and product over the next 28 days.
# MAGIC
# MAGIC 1. Reads the clean tables the pipeline produced (`silver_sales`, `dim_store`, `dim_product`, `dim_promotion`).
# MAGIC 2. **Backtest**: trains on all history except the last 28 days, forecasts those days and compares with a seasonal-naive baseline. Metrics go to MLflow and the per store/product error to the `forecast_accuracy` table.
# MAGIC 3. **Final model**: retrains on all history and registers it in Unity Catalog as `demand_forecast`, alias `champion`.
# MAGIC 4. **Scoring**: writes the next 28 days to `gold_demand_forecast`, ready for the dashboard and Genie.
# MAGIC
# MAGIC Feature and model code lives in `forecast_lib.py` next to this notebook.

# COMMAND ----------

# MAGIC %pip install -q "mlflow>=3" "scikit-learn>=1.4"

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

from datetime import datetime, timezone

import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.models import infer_signature

from forecast_lib import train_bounds, predict_bounds, contract_units
from forecast_lib import (DEFAULT_PARAMS, HORIZON, TARGET, accuracy_table, add_features, bias, build_panel,
                          model_input, seasonal_naive, split_backtest, train_model, wape)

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

contracts = spark.table(fq("gold_crm_opportunities")).where("status = 'won'").selectExpr(
    "store_id", "contract_category as category", "closed_date as start_date",
    "closed_date as known_date", "expected_revenue").toPandas()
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
    lo, hi = predict_bounds(train_bounds(train), test, test["forecast"].to_numpy())
    metrics["interval_coverage"] = float(test[TARGET].between(lo, hi).mean())
    extra = contract_units(test, contracts, products, cutoff)
    metrics["wape_with_contracts"] = wape(test[TARGET], test["forecast"] + extra)
    mlflow.log_metrics(metrics)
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
    sample = model_input(known.sample(1000, random_state=1))
    bounds = train_bounds(known)
    for label, estimator in bounds.items():
        registry = MODEL_NAME + "_" + label
        logged = mlflow.sklearn.log_model(estimator, name=label,
            signature=infer_signature(sample, estimator.predict(sample)),
            registered_model_name=registry, serialization_format="cloudpickle")
        MlflowClient().set_registered_model_alias(registry, "champion", logged.registered_model_version)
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
MlflowClient().set_registered_model_alias(MODEL_NAME, "champion", version)
print(f"Registered {MODEL_NAME} version {version} as @champion")

# COMMAND ----------

# MAGIC %md ## 4. Score the next 28 days

# COMMAND ----------

future["forecast_units"] = final_model.predict(model_input(future)).round(1)
lo, hi = predict_bounds(bounds, future, future.forecast_units.to_numpy())
extra = contract_units(future, contracts, products, known.sale_date.max())
future["b2b_known_units"] = extra
future["forecast_units"] += extra
future["forecast_p10"] = lo + extra
future["forecast_p90"] = hi + extra
forecast = future[["forecast_p10", "forecast_p90", "b2b_known_units", "sale_date", "store_id", "product_id", "category", "region", "discount_pct", "forecast_units"]].copy()
forecast["sale_date"] = forecast["sale_date"].dt.date
forecast["model_version"] = int(version)
forecast["created_at"] = datetime.now(timezone.utc)

(spark.createDataFrame(forecast)
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(fq("gold_demand_forecast")))

spark.sql(f"COMMENT ON TABLE {fq('gold_demand_forecast')} IS "
          f"'Daily unit forecast per store and product for the next {HORIZON} days, from model {MODEL_NAME} version {version}'")
display(spark.table(fq("gold_demand_forecast")).groupBy("category").sum("forecast_units"))


# COMMAND ----------
# Recompute after scoring so coverage never uses yesterday's forecast.
spark.sql(f"""
CREATE OR REPLACE TABLE {fq('gold_stock_cover')} AS
WITH latest AS (
  SELECT * FROM {fq('silver_inventory')}
  QUALIFY row_number() OVER (PARTITION BY store_id, product_id ORDER BY sale_date DESC) = 1
)
SELECT i.store_id, i.product_id, i.sale_date, i.closing_stock,
       try_divide(i.closing_stock, avg(f.forecast_units)) AS cover_days,
       greatest(0, ceil(sum(f.forecast_p90) - i.closing_stock)) AS suggested_order
FROM latest i JOIN {fq('gold_demand_forecast')} f
  ON i.store_id = f.store_id AND i.product_id = f.product_id
  AND datediff(f.sale_date, i.sale_date) BETWEEN 1 AND 7
GROUP BY ALL
""")
