-- Lakeflow Spark Declarative Pipeline: raw CSV files -> bronze -> silver -> gold
-- Pipeline settings: catalog = workspace, schema = retail_demo, serverless.
-- Tables below are created in that catalog and schema.

-- ============ BRONZE: raw data as it arrived ============

-- Auto Loader (read_files in a STREAM) picks up only new monthly files on each run.
CREATE OR REFRESH STREAMING TABLE bronze_sales
COMMENT 'Raw daily sales as loaded from CSV files, with the source file and load time'
AS SELECT
  *,
  _metadata.file_path AS source_file,
  current_timestamp() AS ingested_at
FROM STREAM read_files(
  '/Volumes/workspace/retail_demo/raw/sales/',
  format => 'csv',
  header => true,
  schemaHints => 'sale_date DATE, store_id STRING, product_id STRING, units_sold INT, unit_price DOUBLE, discount_pct DOUBLE, net_revenue DOUBLE'
);

-- Daily stock per store and product (F6), gzip CSV files written by 01_generate_data next to the sales files.
-- On a workspace that already runs the job, run the F6 generator into the volume before deploying this file:
-- a missing inventory/ folder fails the update (README "Upgrading an existing workspace").
CREATE OR REFRESH STREAMING TABLE bronze_inventory
COMMENT 'Raw daily inventory as loaded from the gzip CSV files, with the source file and load time'
AS SELECT
  *,
  _metadata.file_path AS source_file,
  current_timestamp() AS ingested_at
FROM STREAM read_files(
  '/Volumes/workspace/retail_demo/raw/inventory/',
  format => 'csv',
  header => true,
  schemaHints => 'stock_date DATE, store_id STRING, product_id STRING, opening_stock INT, units_received INT, units_sold INT, closing_stock INT, is_stockout INT'
);

-- ============ SILVER: validated and typed ============

-- Expectations drop bad rows and record how many were dropped in the pipeline's event log.
CREATE OR REFRESH STREAMING TABLE silver_sales (
  CONSTRAINT store_present EXPECT (store_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT units_not_negative EXPECT (units_sold >= 0) ON VIOLATION DROP ROW,
  CONSTRAINT date_present EXPECT (sale_date IS NOT NULL) ON VIOLATION DROP ROW
)
COMMENT 'Daily sales per store and product, validated: rows without a store or with negative units are dropped'
AS SELECT
  sale_date,
  store_id,
  product_id,
  units_sold,
  unit_price,
  discount_pct,
  net_revenue,
  source_file,
  ingested_at
FROM STREAM (bronze_sales);

-- Rows without a key or with negative stock are dropped; a balance mismatch is kept and only counted (warn).
CREATE OR REFRESH STREAMING TABLE silver_inventory (
  CONSTRAINT store_present EXPECT (store_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT product_present EXPECT (product_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT date_present EXPECT (stock_date IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT stock_not_negative EXPECT (closing_stock >= 0) ON VIOLATION DROP ROW,
  CONSTRAINT stock_balance_holds EXPECT (opening_stock + units_received - units_sold = closing_stock)
)
COMMENT 'Daily stock per store and product, validated: rows without a store, product or date or with negative closing stock are dropped; closing_stock = opening_stock + units_received - units_sold (warn-only check). is_stockout marks a recorded stock-out day'
AS SELECT
  stock_date,
  store_id,
  product_id,
  opening_stock,
  units_received,
  units_sold,
  closing_stock,
  is_stockout = 1 AS is_stockout,
  source_file,
  ingested_at
FROM STREAM (bronze_inventory);

CREATE OR REFRESH MATERIALIZED VIEW dim_store
COMMENT 'Stores: location, region, format and size'
AS SELECT
  store_id,
  store_name,
  city,
  region,
  store_format,
  CAST(size_sqm AS INT) AS size_sqm,
  CAST(open_date AS DATE) AS open_date
FROM read_files('/Volumes/workspace/retail_demo/raw/stores/', format => 'csv', header => true);

CREATE OR REFRESH MATERIALIZED VIEW dim_product
COMMENT 'Products: category, brand, list price and unit cost (USD)'
AS SELECT
  product_id,
  product_name,
  category,
  brand,
  CAST(unit_price AS DOUBLE) AS unit_price,
  CAST(unit_cost AS DOUBLE) AS unit_cost
FROM read_files('/Volumes/workspace/retail_demo/raw/products/', format => 'csv', header => true);

CREATE OR REFRESH MATERIALIZED VIEW dim_promotion
COMMENT 'Promotions, past and planned. region NULL means chain-wide'
AS SELECT
  promo_id,
  product_id,
  NULLIF(region, '') AS region,
  CAST(start_date AS DATE) AS start_date,
  CAST(end_date AS DATE) AS end_date,
  CAST(discount_pct AS DOUBLE) AS discount_pct
FROM read_files('/Volumes/workspace/retail_demo/raw/promotions/', format => 'csv', header => true);

-- ============ GOLD: ready for BI, Genie and ML ============

CREATE OR REFRESH MATERIALIZED VIEW gold_daily_sales
COMMENT 'One row per day, store and product with revenue, cost and gross margin in USD. Main table for dashboards and Genie'
AS SELECT
  s.sale_date,
  s.store_id,
  st.store_name,
  st.city,
  st.region,
  st.store_format,
  s.product_id,
  p.product_name,
  p.category,
  p.brand,
  s.units_sold,
  s.discount_pct,
  s.discount_pct > 0 AS on_promotion,
  s.net_revenue,
  ROUND(s.units_sold * p.unit_cost, 2) AS cost,
  ROUND(s.net_revenue - s.units_sold * p.unit_cost, 2) AS gross_margin
FROM silver_sales s
JOIN dim_store st ON s.store_id = st.store_id
JOIN dim_product p ON s.product_id = p.product_id;

CREATE OR REFRESH MATERIALIZED VIEW gold_promo_lift
COMMENT 'Average daily units on promotion vs. without promotion, per product and discount level'
AS WITH base AS (
  SELECT store_id, product_id, AVG(units_sold) AS avg_units_no_promo
  FROM silver_sales
  WHERE discount_pct = 0
  GROUP BY store_id, product_id
)
SELECT
  p.category,
  p.product_name,
  s.discount_pct,
  COUNT(*) AS promo_days,
  ROUND(AVG(s.units_sold), 1) AS avg_units_on_promo,
  ROUND(AVG(b.avg_units_no_promo), 1) AS avg_units_no_promo,
  ROUND(AVG(s.units_sold) / AVG(b.avg_units_no_promo) - 1, 3) AS lift_pct
FROM silver_sales s
JOIN base b ON s.store_id = b.store_id AND s.product_id = b.product_id
JOIN dim_product p ON s.product_id = p.product_id
WHERE s.discount_pct > 0
GROUP BY p.category, p.product_name, s.discount_pct;

-- ============ STOCK COVER (F6): days of cover and suggested orders ============

-- Edit a value here and refresh the pipeline: lead_time_days (1-28 days) and the alert threshold
-- cover_threshold_days (days of cover). The 7-day horizon is fixed by the spec. An out-of-range lead time
-- fails the update, so it can never be published.
CREATE OR REFRESH MATERIALIZED VIEW stock_cover_settings (
  CONSTRAINT lead_time_in_range EXPECT (lead_time_days BETWEEN 1 AND 28) ON VIOLATION FAIL UPDATE
)
COMMENT 'Stock cover settings, one row. To change the lead time (1-28 days) or the alert threshold (days of cover), edit this view in src/pipeline/retail_pipeline.sql and refresh the pipeline; the horizon is fixed at 7 days'
AS SELECT
  3 AS lead_time_days,
  CAST(3.0 AS DOUBLE) AS cover_threshold_days,
  7 AS cover_horizon_days;

-- The only reader of the forecast table. forecast_p90 and model_set_run_id are F4 columns: they are read
-- through to_json, so a table written before F4 (without them) gives NULL instead of failing the update.
-- Do not name those two columns directly anywhere in this file. product_id IS NOT NULL keeps the retail rows:
-- it equals demand_type = 'retail' (F5) and also works before F5.
CREATE TEMPORARY VIEW retail_forecast_input AS
SELECT
  sale_date,
  store_id,
  product_id,
  forecast_units,
  model_version,
  CAST(get_json_object(f4_json, '$.forecast_p90') AS DOUBLE) AS forecast_p90,
  get_json_object(f4_json, '$.model_set_run_id') AS model_set_run_id
FROM (
  SELECT
    f.sale_date,
    f.store_id,
    f.product_id,
    f.forecast_units,
    f.model_version,
    to_json(struct(f.*)) AS f4_json
  FROM gold_demand_forecast AS f
  WHERE f.product_id IS NOT NULL
) AS fj;

-- One row per store and product for the latest stock date. Every forecast problem is a value with a reason
-- (undefined_reason, first match wins), never an error. Sums are exact one-decimal values, so CEIL is not pushed
-- up by binary rounding, and days_of_cover is computed from the 7-day sum, rounded once to 2 decimals. The 7-day
-- sum and average are shown whenever all 7 window days are present, whatever the reason (data-model section 6).
CREATE OR REFRESH MATERIALIZED VIEW gold_stock_cover
COMMENT 'One row per store and product for the latest stock date: stock on hand, days of cover = closing stock / (next 7 days of retail point forecast / 7), below_threshold = cover < 3 days on the cover as shown, rounded to 2 decimals, suggested order = lead-time point forecast + sum of (p90 - point) over the lead time - stock, at least 0, rounded up; the summed p90 margin is a conservative buffer, not an 80% interval; undefined_reason explains NULL cover or a NULL order (no_p90_forecast: forecast without the F4 high estimate, cover valid, no order yet). Settings in stock_cover_settings'
AS WITH latest AS (
  SELECT MAX(stock_date) AS stock_date
  FROM silver_inventory
),
pairs AS (
  SELECT DISTINCT
    store_id,
    product_id
  FROM silver_inventory
),
stock AS (
  -- One stock row per pair even if the same store, product and date was loaded more than once (a re-delivered
  -- or renamed file): the most recent load wins (ingested_at, then source_file), and on a full tie the lower
  -- closing stock, so a repeated load never adds a row or a second alert for the pair.
  SELECT
    store_id,
    product_id,
    closing_stock
  FROM (
    SELECT
      i.store_id,
      i.product_id,
      i.closing_stock,
      ROW_NUMBER() OVER (
        PARTITION BY i.store_id, i.product_id
        ORDER BY i.ingested_at DESC, i.source_file DESC, i.closing_stock ASC
      ) AS load_rank
    FROM silver_inventory AS i
    INNER JOIN latest AS l ON i.stock_date = l.stock_date
  ) AS ranked
  WHERE load_rank = 1
),
forecast_run AS (
  SELECT
    COUNT(*) AS forecast_rows,
    MIN(sale_date) AS forecast_start_date,
    MAX(model_version) AS model_version,
    MAX(model_set_run_id) AS model_set_run_id
  FROM retail_forecast_input
),
windows AS (
  SELECT
    f.store_id,
    f.product_id,
    COUNT(DISTINCT CASE WHEN f.sale_date <= l.stock_date + s.cover_horizon_days THEN f.sale_date END) AS cover_days,
    SUM(CASE WHEN f.sale_date <= l.stock_date + s.cover_horizon_days THEN CAST(f.forecast_units AS DECIMAL(18, 1)) END) AS cover_units,
    COUNT(DISTINCT CASE WHEN f.sale_date <= l.stock_date + s.lead_time_days THEN f.sale_date END) AS lead_days,
    COUNT(DISTINCT CASE WHEN f.sale_date <= l.stock_date + s.lead_time_days AND f.forecast_p90 IS NOT NULL THEN f.sale_date END) AS lead_p90_days,
    SUM(CASE WHEN f.sale_date <= l.stock_date + s.lead_time_days THEN CAST(f.forecast_units AS DECIMAL(18, 1)) END) AS lead_units,
    SUM(CASE WHEN f.sale_date <= l.stock_date + s.lead_time_days THEN CAST(f.forecast_p90 AS DECIMAL(18, 1)) - CAST(f.forecast_units AS DECIMAL(18, 1)) END) AS safety_units
  FROM retail_forecast_input AS f
  CROSS JOIN latest AS l
  CROSS JOIN stock_cover_settings AS s
  WHERE
    f.sale_date > l.stock_date
    AND f.sale_date <= l.stock_date + GREATEST(s.cover_horizon_days, s.lead_time_days)
  GROUP BY f.store_id, f.product_id
),
assessed AS (
  SELECT
    p.store_id,
    p.product_id,
    k.closing_stock,
    w.cover_units,
    w.lead_units,
    w.safety_units,
    COALESCE(w.cover_days, 0) >= s.cover_horizon_days AS cover_window_complete,
    CASE
      WHEN r.forecast_rows = 0 THEN 'forecast_missing'
      WHEN r.forecast_start_date != l.stock_date + 1 THEN 'forecast_stale'
      WHEN k.store_id IS NULL THEN 'no_stock_on_latest_date'
      WHEN COALESCE(w.cover_days, 0) < s.cover_horizon_days OR COALESCE(w.lead_days, 0) < s.lead_time_days THEN 'no_forecast_for_pair'
      WHEN w.cover_units = 0 THEN 'zero_forecast'
      WHEN w.lead_p90_days < s.lead_time_days THEN 'no_p90_forecast'
    END AS undefined_reason
  FROM pairs AS p
  CROSS JOIN latest AS l
  CROSS JOIN stock_cover_settings AS s
  CROSS JOIN forecast_run AS r
  LEFT JOIN stock AS k ON p.store_id = k.store_id AND p.product_id = k.product_id
  LEFT JOIN windows AS w ON p.store_id = w.store_id AND p.product_id = w.product_id
),
covered AS (
  SELECT
    a.*,
    CASE
      WHEN a.undefined_reason IS NULL OR a.undefined_reason = 'no_p90_forecast'
        THEN CAST(ROUND(CAST(a.closing_stock AS DECIMAL(18, 0)) * s.cover_horizon_days / NULLIF(a.cover_units, 0), 2) AS DECIMAL(18, 2))
    END AS days_of_cover,
    a.cover_window_complete AS show_window
  FROM assessed AS a
  CROSS JOIN stock_cover_settings AS s
)
SELECT
  l.stock_date,
  c.store_id,
  st.store_name,
  c.product_id,
  pr.product_name,
  pr.category,
  c.closing_stock,
  r.forecast_start_date,
  CAST(CASE WHEN c.show_window THEN c.cover_units END AS DECIMAL(18, 1)) AS forecast_7d_units,
  CAST(CASE WHEN c.show_window THEN c.cover_units / s.cover_horizon_days END AS DECIMAL(18, 4)) AS avg_daily_forecast_units,
  c.days_of_cover,
  s.cover_threshold_days,
  COALESCE(c.days_of_cover < s.cover_threshold_days, FALSE) AS below_threshold,
  s.lead_time_days,
  CAST(CASE WHEN c.undefined_reason IS NULL OR c.undefined_reason = 'no_p90_forecast' THEN c.lead_units END AS DECIMAL(18, 1)) AS lead_time_demand_units,
  CAST(CASE WHEN c.undefined_reason IS NULL THEN c.safety_units END AS DECIMAL(18, 1)) AS safety_stock_units,
  CAST(CASE WHEN c.undefined_reason IS NULL THEN CEIL(GREATEST(c.lead_units + c.safety_units - CAST(c.closing_stock AS DECIMAL(18, 0)), 0)) END AS INT) AS suggested_order_qty,
  r.model_version,
  r.model_set_run_id,
  c.undefined_reason
FROM covered AS c
CROSS JOIN latest AS l
CROSS JOIN stock_cover_settings AS s
CROSS JOIN forecast_run AS r
LEFT JOIN dim_store AS st ON c.store_id = st.store_id
LEFT JOIN dim_product AS pr ON c.product_id = pr.product_id;
