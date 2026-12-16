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
