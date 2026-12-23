# Databricks notebook source
# MAGIC %md
# MAGIC # 09b - AI on CRM notes: fill the caches (F16)
# MAGIC
# MAGIC Job task `crm_ai`, also runnable by hand once the job has run. It is the **only** F16 step that calls AI, and only for
# MAGIC what is not stored yet: one `ai_query` per distinct opportunity text without a label, and one per region whose at-risk
# MAGIC rows have no digest this week. All rules are in `crm_ai_lib.py` (`run_fill`). It stops before changing anything when the
# MAGIC identity does not see every region, and fails only when every attempted call failed.
# MAGIC
# MAGIC The descriptions are sent to the hosted model. Each run appends one row to `crm_ai_run_log`. No widgets: F16 works only
# MAGIC in `workspace.retail_demo`. **Never run in a workspace** (`specs/017-ai-functions-crm-notes/gates.md`).

# COMMAND ----------

import os
from pathlib import Path

from crm_ai_lib import build_request_sql, run_fill

ITEMS_VIEW = "crm_ai_items"

# COMMAND ----------


def query(sql, args=None):
    return spark.sql(sql, args=args or {}).collect()


def call(items, settings):
    """One ``ai_query`` per item. The texts go in a temporary view, so they are data and never part of the statement."""
    if not settings.model_pin:
        raise ValueError("a request needs a settings identifier (model_pin)")
    rows = [(input_hash, input_text) for input_hash, input_text, _ in items]
    spark.createDataFrame(rows, "input_hash STRING, input_text STRING").createOrReplaceTempView(ITEMS_VIEW)
    # Collected once, and the struct is read here, so no expression evaluates ai_query twice
    answers = spark.sql(build_request_sql(settings, items[0][2], ITEMS_VIEW)).collect()
    return [(row["input_hash"], row["answer"]["response"], row["answer"]["errorMessage"]) for row in answers]


# COMMAND ----------

SETUP_SQL = Path(os.getcwd()) / "09_crm_ai_setup.sql"
run_fill(query, call, SETUP_SQL.read_text())
