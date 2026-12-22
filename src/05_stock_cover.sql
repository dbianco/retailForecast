-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 05 - Stock cover and suggested orders
-- MAGIC
-- MAGIC Runs as the job task `stock_cover`, after the demand forecast (`gold_demand_forecast` is written by notebook 04, so a
-- MAGIC pipeline object could not read it on a fresh workspace). Creates two views in `workspace.retail_demo`:
-- MAGIC
-- MAGIC - `replenishment_params`: the only place with the cover horizon, the supplier lead time and the low-cover threshold.
-- MAGIC - `gold_stock_cover`: one row per store and product at the latest inventory date. Cover is the stock divided by the
-- MAGIC   average daily retail forecast over the horizon. The suggested order covers the lead-time demand plus a safety stock
-- MAGIC   (p90 forecast minus the point forecast over the lead time), minus the stock on hand. B2B units are not included.
-- MAGIC   Each user sees the stores of their own regions only (`retail_can_see_region`, from `05_access_control.sql`).

-- COMMAND ----------

CREATE OR REPLACE VIEW workspace.retail_demo.replenishment_params
COMMENT 'Replenishment parameters in days: cover horizon, supplier lead time and the cover below which a pair is at risk'
AS SELECT
  7 AS cover_horizon_days,
  7 AS lead_time_days,
  3 AS low_cover_threshold_days;

-- COMMAND ----------

CREATE OR REPLACE VIEW workspace.retail_demo.gold_stock_cover
COMMENT 'Stock cover per store and product at the latest inventory date: days of cover against the retail forecast, suggested order and at-risk flag'
AS WITH latest AS (
  SELECT MAX(inventory_date) AS inventory_date FROM workspace.retail_demo.silver_inventory
),
stock AS (
  SELECT i.inventory_date, i.store_id, i.product_id, i.closing_stock AS stock_on_hand
  FROM workspace.retail_demo.silver_inventory i
  JOIN latest l ON i.inventory_date = l.inventory_date
  QUALIFY ROW_NUMBER() OVER (PARTITION BY i.store_id, i.product_id ORDER BY i.ingested_at DESC) = 1
),
forecast_days AS (
  SELECT
    s.inventory_date, s.store_id, s.product_id, s.stock_on_hand,
    f.forecast_units, f.forecast_p90,
    DATEDIFF(CAST(f.sale_date AS DATE), CAST(s.inventory_date AS DATE)) AS day_offset
  FROM stock s
  JOIN workspace.retail_demo.gold_demand_forecast f ON f.store_id = s.store_id AND f.product_id = s.product_id
),
windowed AS (
  SELECT
    d.inventory_date, d.store_id, d.product_id, d.stock_on_hand,
    p.lead_time_days, p.low_cover_threshold_days,
    COUNT_IF(d.day_offset BETWEEN 1 AND p.cover_horizon_days) AS days_used,
    SUM(CASE WHEN d.day_offset BETWEEN 1 AND p.cover_horizon_days THEN d.forecast_units END) AS forecast_units_window,
    SUM(CASE WHEN d.day_offset BETWEEN 1 AND p.lead_time_days THEN d.forecast_units END) AS lead_units,
    SUM(CASE WHEN d.day_offset BETWEEN 1 AND p.lead_time_days THEN d.forecast_p90 END) AS lead_p90
  FROM forecast_days d
  CROSS JOIN workspace.retail_demo.replenishment_params p
  GROUP BY d.inventory_date, d.store_id, d.product_id, d.stock_on_hand, p.lead_time_days, p.low_cover_threshold_days
  HAVING COUNT_IF(d.day_offset BETWEEN 1 AND p.cover_horizon_days) > 0
),
measured AS (
  SELECT
    w.*,
    w.forecast_units_window / w.days_used AS avg_daily_forecast,
    COALESCE(w.lead_units, 0) AS lead_time_demand_raw,
    GREATEST(0, COALESCE(w.lead_p90, 0) - COALESCE(w.lead_units, 0)) AS safety_stock_raw
  FROM windowed w
)
SELECT
  m.inventory_date,
  m.store_id,
  st.store_name,
  m.product_id,
  pr.product_name,
  pr.category,
  m.stock_on_hand,
  m.forecast_units_window,
  m.days_used,
  m.avg_daily_forecast,
  m.stock_on_hand / NULLIF(m.avg_daily_forecast, 0) AS cover_days,
  m.lead_time_days,
  CAST(ROUND(m.lead_time_demand_raw, 0) AS INT) AS lead_time_demand,
  CAST(ROUND(m.safety_stock_raw, 0) AS INT) AS safety_stock,
  CAST(GREATEST(0, CEIL(m.lead_time_demand_raw + m.safety_stock_raw - m.stock_on_hand)) AS INT) AS suggested_order_units,
  COALESCE(m.stock_on_hand / NULLIF(m.avg_daily_forecast, 0) < m.low_cover_threshold_days, FALSE) AS at_risk
FROM measured m
LEFT JOIN workspace.retail_demo.dim_store st ON st.store_id = m.store_id
LEFT JOIN workspace.retail_demo.dim_product pr ON pr.product_id = m.product_id
-- Region-based access (F7): a view cannot carry a row filter, so the asker's regions are checked here
WHERE workspace.retail_demo.retail_can_see_region(st.region);
