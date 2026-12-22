-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 05c - Access control: filters on notebook tables, then grants
-- MAGIC
-- MAGIC Runs last, as the job task `apply_access`; every statement is safe to repeat. The pipeline tables declare their own
-- MAGIC filters and `gold_stock_cover` filters in its view definition, so only the tables written by the forecast notebook are
-- MAGIC filtered here.
-- MAGIC
-- MAGIC A table is unreadable until it is granted here. Grants are made object by object, never on the schema or the volume:
-- MAGIC
-- MAGIC - filtered objects to `account users`: a user in none of the groups can query them and gets no rows
-- MAGIC - chain-wide objects (FR-013: reference data and summaries that span regions, including `dim_promotion` whose `region` column is shown to every recognised group by design) to the seven groups only

-- COMMAND ----------

-- Group names hold hyphens and a space, so they need backticks: sqlfluff's identifier-character rule does not apply here
-- noqa: disable=RF05

ALTER TABLE workspace.retail_demo.gold_demand_forecast
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);
ALTER TABLE workspace.retail_demo.gold_demand_forecast_history
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);
ALTER TABLE workspace.retail_demo.forecast_accuracy
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);
ALTER TABLE workspace.retail_demo.gold_b2b_known_units
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);

-- COMMAND ----------

-- Completeness: stop before granting if a refresh ran as an identity outside retail-hq and built partial tables
SELECT assert_true(
  (SELECT count(DISTINCT store_id) FROM workspace.retail_demo.gold_store_b2b_monthly)
  = (SELECT count(DISTINCT store_id) FROM workspace.retail_demo.silver_sales),
  'gold_store_b2b_monthly is missing stores: is the pipeline owner in retail-hq?'
);

-- Each row of gold_store_b2b_monthly is rounded to cents, so allow one cent per row
SELECT assert_true(
  abs(
    (SELECT sum(retail_revenue) FROM workspace.retail_demo.gold_store_b2b_monthly)
    - (SELECT sum(net_revenue) FROM workspace.retail_demo.gold_daily_sales)
  ) <= 0.01 * (SELECT count(*) FROM workspace.retail_demo.gold_store_b2b_monthly),
  'gold_store_b2b_monthly retail revenue differs from gold_daily_sales: is the pipeline owner in retail-hq?'
);

SELECT assert_true(
  (
    SELECT count(*)
    FROM workspace.retail_demo.gold_daily_sales
    WHERE store_id IS NOT NULL AND region IS NULL
  )
  + (
    SELECT count(*)
    FROM workspace.retail_demo.gold_crm_opportunities
    WHERE store_id IS NOT NULL AND region IS NULL
  ) = 0,
  'Rows with a store have no region: is the pipeline owner in retail-hq?'
);

-- COMMAND ----------

GRANT USE CATALOG ON CATALOG workspace TO `account users`;
GRANT USE SCHEMA ON SCHEMA workspace.retail_demo TO `account users`;

-- COMMAND ----------

-- Filtered objects
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_store TO `account users`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_daily_sales TO `account users`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_crm_opportunities TO `account users`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_store_b2b_monthly TO `account users`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_b2b_contracts TO `account users`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_crm_customer TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_demand_forecast TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_demand_forecast_history TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.forecast_accuracy TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_known_units TO `account users`;
GRANT SELECT ON VIEW workspace.retail_demo.gold_stock_cover TO `account users`;
GRANT SELECT ON VIEW workspace.retail_demo.sales_metrics TO `account users`;

-- COMMAND ----------

-- Chain-wide objects: members of a recognised group only
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_product TO `retail-hq`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_product TO `retail-region-amba`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_product TO `retail-region-centro`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_product TO `retail-region-cuyo`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_product TO `retail-region-noa`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_product TO `retail-region-patagonia`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_product TO `retail-region-costa`;

GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_promotion TO `retail-hq`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_promotion TO `retail-region-amba`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_promotion TO `retail-region-centro`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_promotion TO `retail-region-cuyo`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_promotion TO `retail-region-noa`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_promotion TO `retail-region-patagonia`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_promotion TO `retail-region-costa`;

GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_promo_lift TO `retail-hq`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_promo_lift TO `retail-region-amba`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_promo_lift TO `retail-region-centro`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_promo_lift TO `retail-region-cuyo`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_promo_lift TO `retail-region-noa`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_promo_lift TO `retail-region-patagonia`;
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_promo_lift TO `retail-region-costa`;

GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_quality TO `retail-hq`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_quality TO `retail-region-amba`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_quality TO `retail-region-centro`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_quality TO `retail-region-cuyo`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_quality TO `retail-region-noa`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_quality TO `retail-region-patagonia`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_quality TO `retail-region-costa`;

GRANT SELECT ON VIEW workspace.retail_demo.replenishment_params TO `retail-hq`;
GRANT SELECT ON VIEW workspace.retail_demo.replenishment_params TO `retail-region-amba`;
GRANT SELECT ON VIEW workspace.retail_demo.replenishment_params TO `retail-region-centro`;
GRANT SELECT ON VIEW workspace.retail_demo.replenishment_params TO `retail-region-cuyo`;
GRANT SELECT ON VIEW workspace.retail_demo.replenishment_params TO `retail-region-noa`;
GRANT SELECT ON VIEW workspace.retail_demo.replenishment_params TO `retail-region-patagonia`;
GRANT SELECT ON VIEW workspace.retail_demo.replenishment_params TO `retail-region-costa`;
