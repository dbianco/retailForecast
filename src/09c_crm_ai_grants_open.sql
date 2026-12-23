-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 09c - AI on CRM notes: grants, OPEN mode (F16)
-- MAGIC
-- MAGIC **Warning: there is no regional access control in this mode.** Every workspace user sees every opportunity label and
-- MAGIC every region's digest. Use it for demos and tutorials only.
-- MAGIC
-- MAGIC Runs as the job task `crm_ai_grants_open` when the bundle variable `access_mode` is `open` (F7b).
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

GRANT SELECT ON TABLE workspace.retail_demo.crm_ai_run_log TO `account users`;
