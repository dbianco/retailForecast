-- Lakeflow Spark Declarative Pipeline: raw CSV files -> bronze -> silver -> gold
-- Pipeline settings: catalog = workspace, schema = retail_demo, serverless.
-- Tables below are created in that catalog and schema.
-- Row filters (F7) name functions that src/05_access_control.sql must create before the pipeline runs.

-- ============ BRONZE: raw data as it arrived ============

-- Auto Loader (read_files in a STREAM) picks up only new monthly files on each run.
CREATE OR REFRESH STREAMING TABLE bronze_sales
COMMENT 'Raw daily sales as loaded from CSV files, with the source file and load time'
AS SELECT
  *,
  _metadata.file_path AS source_file,
  current_timestamp() AS ingested_at
FROM STREAM read_files(
  '/Volumes/${catalog}/${schema}/raw/sales/',
  format => 'csv',
  header => true,
  schemaHints => 'sale_date DATE, store_id STRING, product_id STRING, units_sold INT, unit_price DOUBLE, discount_pct DOUBLE, net_revenue DOUBLE'
);

CREATE OR REFRESH STREAMING TABLE bronze_inventory
COMMENT 'Raw daily inventory (closing stock, deliveries, stock-out flag) as loaded from CSV files, with the source file and load time'
AS SELECT
  *,
  _metadata.file_path AS source_file,
  current_timestamp() AS ingested_at
FROM STREAM read_files(
  '/Volumes/${catalog}/${schema}/raw/inventory/',
  format => 'csv',
  header => true,
  schemaHints => 'inventory_date DATE, store_id STRING, product_id STRING, closing_stock INT, units_delivered INT, is_stockout BOOLEAN'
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
FROM STREAM(bronze_sales);

CREATE OR REFRESH STREAMING TABLE silver_inventory (
  CONSTRAINT store_present EXPECT (store_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT product_present EXPECT (product_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT date_present EXPECT (inventory_date IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT stock_not_negative EXPECT (closing_stock >= 0) ON VIOLATION DROP ROW
)
COMMENT 'Daily closing stock per store and product, validated: rows without store, product or date, or with negative stock, are dropped'
AS SELECT
  inventory_date,
  store_id,
  product_id,
  closing_stock,
  units_delivered,
  is_stockout,
  source_file,
  ingested_at
FROM STREAM(bronze_inventory);

CREATE OR REFRESH MATERIALIZED VIEW dim_store
COMMENT 'Stores: location, region, format and size'
WITH ROW FILTER ${catalog}.${schema}.retail_can_see_region ON (region)
AS SELECT
  store_id,
  store_name,
  city,
  region,
  store_format,
  CAST(size_sqm AS INT) AS size_sqm,
  CAST(open_date AS DATE) AS open_date
FROM read_files('/Volumes/${catalog}/${schema}/raw/stores/', format => 'csv', header => true);

CREATE OR REFRESH MATERIALIZED VIEW dim_product
COMMENT 'Products: category, brand, list price and unit cost (USD)'
AS SELECT
  product_id,
  product_name,
  category,
  brand,
  CAST(unit_price AS DOUBLE) AS unit_price,
  CAST(unit_cost AS DOUBLE) AS unit_cost
FROM read_files('/Volumes/${catalog}/${schema}/raw/products/', format => 'csv', header => true);

CREATE OR REFRESH MATERIALIZED VIEW dim_promotion
COMMENT 'Promotions, past and planned. region NULL means chain-wide'
AS SELECT
  promo_id,
  product_id,
  NULLIF(region, '') AS region,
  CAST(start_date AS DATE) AS start_date,
  CAST(end_date AS DATE) AS end_date,
  CAST(discount_pct AS DOUBLE) AS discount_pct
FROM read_files('/Volumes/${catalog}/${schema}/raw/promotions/', format => 'csv', header => true);

-- ============ GOLD: ready for BI, Genie and ML ============

CREATE OR REFRESH MATERIALIZED VIEW gold_daily_sales (
  -- Warn only (rows are kept): a sale whose store or product is missing from the dimensions is visible in the
  -- pipeline's data quality metrics instead of silently disappearing from every dashboard.
  CONSTRAINT store_in_dim_store EXPECT (store_name IS NOT NULL),
  CONSTRAINT product_in_dim_product EXPECT (product_name IS NOT NULL)
)
COMMENT 'One row per day, store and product with revenue, cost and gross margin in USD. Main table for dashboards and Genie'
WITH ROW FILTER ${catalog}.${schema}.retail_can_see_region ON (region)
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
LEFT JOIN dim_store st ON s.store_id = st.store_id
LEFT JOIN dim_product p ON s.product_id = p.product_id;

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
