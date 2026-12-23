# Databricks notebook source
# MAGIC %md
# MAGIC # 08 - Serving feature table
# MAGIC
# MAGIC Writes the inputs of the demand forecast, per store, product and date, for the last 28 days with sales and the 28 days
# MAGIC after them, to `pos_forecast_features`. The values come from `forecast_lib.py`, the code training uses.
# MAGIC
# MAGIC The table is created by `05c_apply_access.sql` (with its primary key and row filter); this notebook only replaces its
# MAGIC rows, then records the build in `feature_build_log`. **Not run in a workspace yet.**

# COMMAND ----------

from uuid import uuid4

import pandas as pd

from forecast_lib import add_features, build_panel
from serving_lib import FEATURE_COLUMNS, feature_window

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "retail_demo")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")


def fq(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{table}"


TABLE = fq("pos_forecast_features")

# COMMAND ----------

sales = spark.table(fq("silver_sales")).select("sale_date", "store_id", "product_id", "units_sold", "net_revenue").toPandas()
stores = spark.table(fq("dim_store")).toPandas()
products = spark.table(fq("dim_product")).toPandas()
promotions = spark.table(fq("dim_promotion")).toPandas()

last_sales_date = pd.Timestamp(sales["sale_date"].max())
build_id = uuid4().hex
window = feature_window(add_features(build_panel(sales, stores, products, promotions)), last_sales_date, build_id)
print(f"build {build_id}: {len(window):,} rows, {window['feature_date'].min()} to {window['feature_date'].max()}, "
      f"last sales day {last_sales_date.date()}")

# COMMAND ----------

# The target's own types; a NaN (no history for a lag) is stored as NULL
target = spark.table(TABLE).select(*FEATURE_COLUMNS)
spark.createDataFrame(window, schema=target.schema).createOrReplaceTempView("feature_window_rows")
doubles = {name for name, kind in target.dtypes if kind == "double"}
values = ", ".join(f"CASE WHEN isnan({name}) THEN NULL ELSE {name} END" if name in doubles else name
                   for name in FEATURE_COLUMNS)
# Never an overwrite of the schema: that would drop the primary key and with it the online publish (research R1)
spark.sql(f"INSERT OVERWRITE {TABLE} ({', '.join(FEATURE_COLUMNS)}) SELECT {values} FROM feature_window_rows")

spark.sql(f"INSERT INTO {fq('feature_build_log')} VALUES (:build_id, :last_sales_date, :row_count, current_timestamp())",
          args={"build_id": build_id, "last_sales_date": last_sales_date.date(), "row_count": len(window)})
