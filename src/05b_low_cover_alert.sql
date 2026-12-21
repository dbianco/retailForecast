-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 05b - Low-cover alert query
-- MAGIC
-- MAGIC Returns the store and product pairs whose stock cover is below the threshold in `replenishment_params`
-- MAGIC (the threshold is applied by `gold_stock_cover.at_risk`, never repeated here). Use it as a SQL alert with the
-- MAGIC condition "row count greater than 0", scheduled after the daily job. See the README section "Low-cover alert".

-- COMMAND ----------

SELECT store_name, product_name, stock_on_hand, cover_days
FROM workspace.retail_demo.gold_stock_cover
WHERE at_risk
ORDER BY cover_days;
