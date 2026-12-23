# Databricks notebook source
# MAGIC %md
# MAGIC # 08c - Refresh the served forecast
# MAGIC
# MAGIC Last task of `retail_daily`. Starts the job tagged `retail_role=serving_refresh` (bundle `serving/`: publish the
# MAGIC features, then update the endpoint) and waits for it, so this run fails when that one does. Without that bundle there
# MAGIC is no such job and the task does nothing. **Not run in a workspace yet.**

# COMMAND ----------

from databricks.sdk import WorkspaceClient

from serving_lib import trigger_serving_refresh

trigger_serving_refresh(WorkspaceClient().jobs)
