-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 05 - Access mode check
-- MAGIC
-- MAGIC Runs as the job task `access_mode_check`, before the job chooses between the two sets of access notebooks (F7b). It stops
-- MAGIC the run on any value of the bundle variable `access_mode` other than `enforced` or `open`, an empty one included. There
-- MAGIC is no fallback.

-- COMMAND ----------

-- The quotes of the message are built with chr(39): quote escaping differs between SQL engines
SELECT assert_true(
  coalesce(:access_mode IN ('enforced', 'open'), false),
  concat('access_mode must be ', chr(39), 'enforced', chr(39), ' or ', chr(39), 'open', chr(39))
);
