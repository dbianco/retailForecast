# Databricks notebook source
# MAGIC %md
# MAGIC # 06 - Copy approved forecasts to the lakehouse
# MAGIC
# MAGIC Inserts the lines approved in the forecast review app into `gold_forecast_approved` (created by `05c_apply_access.sql`).
# MAGIC Safe to repeat. Run it as a member of `retail-hq`. On a workspace deployed with `access_mode=open` (F7b, no regional
# MAGIC access control) set the widget `access_mode` to `open`, which skips that check. Never do it on an enforced deployment: rows hidden by the filters would be inserted again. The registered Lakebase catalog holds
# MAGIC unfiltered records and has no grants. Not verified in a workspace (see `specs/009-forecast-review-app/gates.md`).

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "retail_demo")
dbutils.widgets.text("review_catalog", "retail_review")
dbutils.widgets.text("access_mode", "enforced")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
review_catalog = dbutils.widgets.get("review_catalog")
access_mode = dbutils.widgets.get("access_mode")

# COMMAND ----------

import approval_sync_lib


def query(sql):
    return spark.sql(sql).collect()


# Unity Catalog caches Lakebase metadata, so a new view may not be visible yet. No documented statement refreshes a
# registered Lakebase catalog: this is the one of foreign catalogs, and whether it applies is unverified (gate G3).
if approval_sync_lib.IDENTIFIER.match(review_catalog):
    try:
        query(f"REFRESH FOREIGN CATALOG {review_catalog}")
    except Exception as error:
        print(f"Could not refresh the metadata of {review_catalog}: {type(error).__name__}")

# COMMAND ----------

approval_sync_lib.sync(query, catalog, schema, review_catalog, access_mode=access_mode)
