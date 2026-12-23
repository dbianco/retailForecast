-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 09c - AI on CRM notes: grants (F16)
-- MAGIC
-- MAGIC Runs as the job task `crm_ai_grants` in the `enforced` access mode. The two display views filter by region, so they go to
-- MAGIC `account users`; the run log holds chain-wide counts and goes to the seven groups only.
-- MAGIC
-- MAGIC Grants only, object by object, on what `09_crm_ai_setup.sql` created. The caches, the input views and `crm_ai_settings`
-- MAGIC are granted to no one. `USE CATALOG` and `USE SCHEMA` come from the `05c` notebooks. Every statement is safe to repeat.
-- MAGIC A test keeps the two `09c` notebooks identical outside this header and the `SWAPPED` cell, so change them together.

-- COMMAND ----------

-- SWAPPED: grant list
-- Group names hold hyphens and a space, so they need backticks: sqlfluff's identifier-character rule does not apply here
-- noqa: disable=RF05

GRANT SELECT ON VIEW workspace.retail_demo.gold_opportunity_sentiment TO `account users`;
GRANT SELECT ON VIEW workspace.retail_demo.gold_weekly_at_risk_digest TO `account users`;

GRANT SELECT ON TABLE workspace.retail_demo.crm_ai_run_log TO `retail-hq`;
GRANT SELECT ON TABLE workspace.retail_demo.crm_ai_run_log TO `retail-region-amba`;
GRANT SELECT ON TABLE workspace.retail_demo.crm_ai_run_log TO `retail-region-centro`;
GRANT SELECT ON TABLE workspace.retail_demo.crm_ai_run_log TO `retail-region-cuyo`;
GRANT SELECT ON TABLE workspace.retail_demo.crm_ai_run_log TO `retail-region-noa`;
GRANT SELECT ON TABLE workspace.retail_demo.crm_ai_run_log TO `retail-region-patagonia`;
GRANT SELECT ON TABLE workspace.retail_demo.crm_ai_run_log TO `retail-region-costa`;
