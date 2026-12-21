-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 00 - Setup
-- MAGIC
-- MAGIC Creates the schema and the volume for the raw files. Run once.
-- MAGIC Free Edition already has a catalog called `workspace`. On a full workspace, change it to a catalog you can write to
-- MAGIC (and update the same name in the pipeline settings and the other notebooks).

-- COMMAND ----------

CREATE SCHEMA IF NOT EXISTS workspace.retail_demo
COMMENT 'Retail sales demo: synthetic data, Lakeflow pipeline, dashboard, Genie and demand forecast';

-- COMMAND ----------

CREATE VOLUME IF NOT EXISTS workspace.retail_demo.raw
COMMENT 'Landing zone for raw CSV files (stores, products, promotions, sales)';

-- COMMAND ----------

-- Check: the volume is ready (empty until you run 01_generate_data or upload the CSV files)
LIST '/Volumes/workspace/retail_demo/raw/';


-- COMMAND ----------
CREATE OR REPLACE FUNCTION workspace.retail_demo.region_allowed (r STRING)
RETURNS BOOLEAN RETURN is_account_group_member('retail-hq')
OR (lower(r) = 'amba' AND is_account_group_member('retail-region-amba'))
OR (lower(r) = 'centro' AND is_account_group_member('retail-region-centro'))
OR (lower(r) = 'cuyo' AND is_account_group_member('retail-region-cuyo'))
OR (lower(r) = 'noa' AND is_account_group_member('retail-region-noa'))
OR (lower(r) = 'patagonia' AND is_account_group_member('retail-region-patagonia'))
OR (lower(r) = 'costa' AND is_account_group_member('retail-region-costa'));

-- COMMAND ----------
CREATE OR REPLACE FUNCTION workspace.retail_demo.email_mask (address STRING)
RETURNS STRING RETURN IF(is_account_group_member('retail-hq'), address, NULL);
