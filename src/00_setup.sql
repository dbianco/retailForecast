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

-- Empty placeholder so the pipeline's gold_stock_cover can resolve the forecast table before the forecast
-- notebook has ever run (F6). 04_demand_forecast.py overwrites it (mode overwrite, overwriteSchema).
-- IF NOT EXISTS: an existing forecast table is never touched.
CREATE TABLE IF NOT EXISTS workspace.retail_demo.gold_demand_forecast (
  sale_date DATE, store_id STRING, product_id STRING, category STRING, region STRING, discount_pct DOUBLE,
  forecast_units DOUBLE, forecast_p10 DOUBLE, forecast_p90 DOUBLE,
  model_version BIGINT, model_version_p10 BIGINT, model_version_p90 BIGINT,
  model_set_run_id STRING, created_at TIMESTAMP
) COMMENT 'Placeholder until 04_demand_forecast.py writes the forecast';

-- COMMAND ----------

-- Check: the volume is ready (empty until you run 01_generate_data or upload the CSV files)
LIST '/Volumes/workspace/retail_demo/raw/';
