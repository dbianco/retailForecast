# Databricks notebook source
# MAGIC %md
# MAGIC # Export job state and stream lag to Datadog (F13b)
# MAGIC
# MAGIC Run by its own paused job `retail_metrics_export`; no task of `retail_daily` depends on it. NOT RUN in a workspace.
# MAGIC The key is read from secret scope `retail_observability`, key `dd_api_key`. Without it the run succeeds and sends
# MAGIC nothing. It only reads: the last run of the daily job and the view `v_sales_stream_status`.

# COMMAND ----------

from databricks.sdk import WorkspaceClient

import metrics_export_lib as export_lib

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "retail_demo")
dbutils.widgets.text("dd_site", "datadoghq.com")
dbutils.widgets.text("daily_job_id", "")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
dd_site = dbutils.widgets.get("dd_site")
daily_job_id = dbutils.widgets.get("daily_job_id")

# COMMAND ----------


def api_key():
    try:
        return dbutils.secrets.get(scope="retail_observability", key="dd_api_key")
    except Exception:  # no scope or no key: not configured
        return None


def daily_run():
    """The last ended run of the daily job."""
    runs = WorkspaceClient().jobs.list_runs(job_id=int(daily_job_id), completed_only=True, limit=1)
    return export_lib.last_run(runs)


def newest_record():
    """The newest record the stream stored."""
    return export_lib.newest_record(spark, f"`{catalog}`.`{schema}`.v_sales_stream_status")


# COMMAND ----------

export_lib.export(dd_site, api_key(), daily_run, newest_record)
