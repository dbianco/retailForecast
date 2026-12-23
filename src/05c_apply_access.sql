-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 05c - Access control: filters on notebook tables, then grants
-- MAGIC
-- MAGIC Runs as the job task `apply_access`; every statement is safe to repeat. The pipeline tables declare their own
-- MAGIC filters and `gold_stock_cover` filters in its view definition, so only the tables written by the forecast notebook are
-- MAGIC filtered here, plus `gold_forecast_approved` (F9), which is created here if missing so that it has its filter before
-- MAGIC any grant; the job `06_sync_approvals.py` only inserts into it. The feature table and the three logs of F14 are created
-- MAGIC here for the same reason; `08_build_feature_table.py` and `08b_publish_online_features.py` fill them.
-- MAGIC
-- MAGIC A table is unreadable until it is granted here. Grants are made object by object, never on the schema or the volume:
-- MAGIC
-- MAGIC - filtered objects to `account users`: a user in none of the groups can query them and gets no rows
-- MAGIC - chain-wide objects (FR-013: reference data and summaries that span regions, including `dim_promotion` whose `region` column is shown to every recognised group by design) to the seven groups only

-- COMMAND ----------

-- Group names hold hyphens and a space, so they need backticks: sqlfluff's identifier-character rule does not apply here
-- noqa: disable=RF05

CREATE TABLE IF NOT EXISTS workspace.retail_demo.gold_forecast_approved (
  store_id STRING,
  region STRING,
  category STRING,
  week_start DATE,
  model_value DOUBLE,
  forecast_p10 DOUBLE,
  forecast_p90 DOUBLE,
  approved_value BIGINT,
  was_adjusted BOOLEAN,
  latest_reason STRING,
  adjusted_by STRING,
  adjusted_at TIMESTAMP,
  approved_by STRING,
  approved_at TIMESTAMP,
  forecast_run_id STRING,
  synced_at TIMESTAMP
);

-- F14: the model inputs per store, product and date, published to the online store. The primary key is what the publish
-- needs; there is no time series column, because the online lookup is an exact match.
CREATE TABLE IF NOT EXISTS workspace.retail_demo.pos_forecast_features (
  store_id STRING NOT NULL,
  product_id STRING NOT NULL,
  feature_date STRING NOT NULL,
  category STRING,
  region STRING,
  store_format STRING,
  lag_28 DOUBLE,
  lag_35 DOUBLE,
  lag_42 DOUBLE,
  lag_49 DOUBLE,
  lag_364 DOUBLE,
  mean_28_lag28 DOUBLE,
  mean_7_lag28 DOUBLE,
  discount_pct DOUBLE,
  dow BIGINT,
  month BIGINT,
  day_of_year BIGINT,
  is_holiday BIGINT,
  is_xmas_peak BIGINT,
  last_sales_date DATE,
  build_id STRING,
  CONSTRAINT pos_forecast_features_pk PRIMARY KEY (store_id, product_id, feature_date)
);

-- COMMAND ----------

-- F15: the catalog search tables, chain-wide (no region). The notebook 07_catalog_vector_index.py fills them; they are created
-- here so that they can be granted before the first run. The column lists are the notebook's (kept equal by a test), and the
-- change data feed is what a Delta Sync index needs from its source.
CREATE TABLE IF NOT EXISTS workspace.retail_demo.dim_product_catalog (
  product_id STRING,
  product_name STRING,
  category STRING,
  description STRING,
  search_text STRING
) TBLPROPERTIES (delta.enableChangeDataFeed = true);

CREATE TABLE IF NOT EXISTS workspace.retail_demo.dim_product_embedding (
  product_id STRING,
  search_text STRING,
  embedding ARRAY<FLOAT>,
  model STRING,
  built_at TIMESTAMP
);

-- One row per build, per verified publish and per verified deploy (read by v_feature_freshness)
CREATE TABLE IF NOT EXISTS workspace.retail_demo.feature_build_log (
  build_id STRING,
  last_sales_date DATE,
  row_count BIGINT,
  built_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS workspace.retail_demo.feature_publish_log (
  build_id STRING,
  last_sales_date DATE,
  first_feature_date STRING,
  last_feature_date STRING,
  row_count BIGINT,
  published_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS workspace.retail_demo.feature_deploy_log (
  build_id STRING,
  action STRING,
  model_version STRING,
  point_version STRING,
  p10_version STRING,
  p90_version STRING,
  first_date STRING,
  last_date STRING,
  code_hash STRING,
  deployed_at TIMESTAMP
);

ALTER TABLE workspace.retail_demo.gold_demand_forecast
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);
ALTER TABLE workspace.retail_demo.gold_demand_forecast_history
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);
ALTER TABLE workspace.retail_demo.forecast_accuracy
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);
ALTER TABLE workspace.retail_demo.gold_b2b_known_units
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);
ALTER TABLE workspace.retail_demo.gold_forecast_approved
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);
ALTER TABLE workspace.retail_demo.pos_forecast_features
SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region);

-- COMMAND ----------

-- F14: is the forecast endpoint serving the latest sales? One row. The offline day is silver_sales as the reader sees it.
-- It reports the window the endpoint serves, not the champion: the model registry cannot be read from SQL.
CREATE OR REPLACE VIEW workspace.retail_demo.v_feature_freshness AS
WITH published AS (
  SELECT p.build_id, p.last_sales_date, b.built_at
  FROM workspace.retail_demo.feature_publish_log AS p
  LEFT JOIN workspace.retail_demo.feature_build_log AS b ON p.build_id = b.build_id
  ORDER BY p.published_at DESC
  LIMIT 1
),

deployed AS (
  SELECT build_id
  FROM workspace.retail_demo.feature_deploy_log
  ORDER BY deployed_at DESC
  LIMIT 1
),

pending AS (
  SELECT count(*) AS unpublished_builds
  FROM workspace.retail_demo.feature_build_log AS b
  LEFT JOIN published AS p ON TRUE
  WHERE p.built_at IS NULL OR b.built_at > p.built_at
),

offline AS (
  SELECT max(sale_date) AS offline_sales_date
  FROM workspace.retail_demo.silver_sales
)

SELECT
  p.last_sales_date AS online_sales_date,
  o.offline_sales_date,
  DATEDIFF(CAST(o.offline_sales_date AS DATE), CAST(p.last_sales_date AS DATE)) AS lag_days,
  n.unpublished_builds,
  d.build_id AS endpoint_build_id,
  coalesce(d.build_id = p.build_id, FALSE) AS endpoint_matches_online,
  coalesce(o.offline_sales_date = p.last_sales_date AND n.unpublished_builds = 0 AND d.build_id = p.build_id, FALSE) AS is_current
FROM offline AS o
CROSS JOIN pending AS n
LEFT JOIN published AS p ON TRUE
LEFT JOIN deployed AS d ON TRUE;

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

-- F15 tables are chain-wide and empty until notebook 07_catalog_vector_index.py runs, so empty is fine; a partial build is not
SELECT assert_true(
  (SELECT count(*) FROM workspace.retail_demo.dim_product_catalog) = 0
  OR (
    -- same count, no duplicate id, and no product on one side only
    (SELECT count(*) FROM workspace.retail_demo.dim_product_catalog)
      = (SELECT count(DISTINCT product_id) FROM workspace.retail_demo.dim_product_catalog)
    AND (
      SELECT count(*)
      FROM workspace.retail_demo.dim_product p
      FULL OUTER JOIN workspace.retail_demo.dim_product_catalog c ON p.product_id = c.product_id
      WHERE p.product_id IS NULL OR c.product_id IS NULL
    ) = 0
  ),
  'dim_product_catalog does not cover dim_product: rerun notebook 07_catalog_vector_index.py'
);

SELECT assert_true(
  (SELECT count(*) FROM workspace.retail_demo.dim_product_embedding) = 0
  OR (
    SELECT count(*) FROM workspace.retail_demo.dim_product_embedding e
    LEFT JOIN workspace.retail_demo.dim_product_catalog c ON e.product_id = c.product_id
    WHERE c.product_id IS NULL
  ) = 0,
  'dim_product_embedding has products that are not in dim_product_catalog: rerun notebook 07_catalog_vector_index.py'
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
GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_customer_health TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_demand_forecast TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_demand_forecast_history TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.forecast_accuracy TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_b2b_known_units TO `account users`;
GRANT SELECT ON TABLE workspace.retail_demo.gold_forecast_approved TO `account users`;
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

-- F14: the feature table (filtered) and its logs, to members of a recognised group only
GRANT SELECT ON TABLE workspace.retail_demo.pos_forecast_features TO `retail-hq`;
GRANT SELECT ON TABLE workspace.retail_demo.pos_forecast_features TO `retail-region-amba`;
GRANT SELECT ON TABLE workspace.retail_demo.pos_forecast_features TO `retail-region-centro`;
GRANT SELECT ON TABLE workspace.retail_demo.pos_forecast_features TO `retail-region-cuyo`;
GRANT SELECT ON TABLE workspace.retail_demo.pos_forecast_features TO `retail-region-noa`;
GRANT SELECT ON TABLE workspace.retail_demo.pos_forecast_features TO `retail-region-patagonia`;
GRANT SELECT ON TABLE workspace.retail_demo.pos_forecast_features TO `retail-region-costa`;

GRANT SELECT ON TABLE workspace.retail_demo.feature_build_log TO `retail-hq`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_build_log TO `retail-region-amba`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_build_log TO `retail-region-centro`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_build_log TO `retail-region-cuyo`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_build_log TO `retail-region-noa`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_build_log TO `retail-region-patagonia`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_build_log TO `retail-region-costa`;

GRANT SELECT ON TABLE workspace.retail_demo.feature_publish_log TO `retail-hq`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_publish_log TO `retail-region-amba`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_publish_log TO `retail-region-centro`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_publish_log TO `retail-region-cuyo`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_publish_log TO `retail-region-noa`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_publish_log TO `retail-region-patagonia`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_publish_log TO `retail-region-costa`;

GRANT SELECT ON TABLE workspace.retail_demo.feature_deploy_log TO `retail-hq`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_deploy_log TO `retail-region-amba`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_deploy_log TO `retail-region-centro`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_deploy_log TO `retail-region-cuyo`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_deploy_log TO `retail-region-noa`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_deploy_log TO `retail-region-patagonia`;
GRANT SELECT ON TABLE workspace.retail_demo.feature_deploy_log TO `retail-region-costa`;

GRANT SELECT ON VIEW workspace.retail_demo.v_feature_freshness TO `retail-hq`;
GRANT SELECT ON VIEW workspace.retail_demo.v_feature_freshness TO `retail-region-amba`;
GRANT SELECT ON VIEW workspace.retail_demo.v_feature_freshness TO `retail-region-centro`;
GRANT SELECT ON VIEW workspace.retail_demo.v_feature_freshness TO `retail-region-cuyo`;
GRANT SELECT ON VIEW workspace.retail_demo.v_feature_freshness TO `retail-region-noa`;
GRANT SELECT ON VIEW workspace.retail_demo.v_feature_freshness TO `retail-region-patagonia`;
GRANT SELECT ON VIEW workspace.retail_demo.v_feature_freshness TO `retail-region-costa`;

-- COMMAND ----------

-- F15: the catalog search tables, chain-wide, to members of a recognised group only
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_catalog TO `retail-hq`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_catalog TO `retail-region-amba`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_catalog TO `retail-region-centro`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_catalog TO `retail-region-cuyo`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_catalog TO `retail-region-noa`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_catalog TO `retail-region-patagonia`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_catalog TO `retail-region-costa`;

GRANT SELECT ON TABLE workspace.retail_demo.dim_product_embedding TO `retail-hq`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_embedding TO `retail-region-amba`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_embedding TO `retail-region-centro`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_embedding TO `retail-region-cuyo`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_embedding TO `retail-region-noa`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_embedding TO `retail-region-patagonia`;
GRANT SELECT ON TABLE workspace.retail_demo.dim_product_embedding TO `retail-region-costa`;
