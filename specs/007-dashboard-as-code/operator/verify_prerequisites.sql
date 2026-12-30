-- F8 operator check for steps B1, D6-D8 and V2 (run in a SQL editor of the workspace).
-- Read only. Lists the nine objects the ten datasets read (data-model.md Part A) and whether each
-- is visible, plus the row counts that decide which dashboard pages can be verified.
-- Replace workspace/retail_demo if the bundle variables catalog/schema were overridden.
-- Record only the outcome in the checklist, never workspace URLs, users or ids.

WITH required_objects AS (
  SELECT object_name, needed_for
  FROM VALUES
    ('gold_daily_sales', 'datasets 1, 5 (pipeline)'),
    ('sales_metrics', 'datasets 2, 3 (02_metric_view.sql)'),
    ('gold_promo_lift', 'dataset 4 (pipeline)'),
    ('gold_demand_forecast', 'datasets 5, 6 (forecast run)'),
    ('forecast_accuracy', 'dataset 6 (forecast run)'),
    ('dim_store', 'dataset 6 (pipeline)'),
    ('dim_product', 'dataset 6 (pipeline)'),
    ('gold_crm_opportunities', 'datasets 7, 9, 10 (pipeline + CRM files)'),
    ('gold_store_b2b_monthly', 'dataset 8 (pipeline)') AS t (object_name, needed_for)
)

SELECT
  r.object_name,
  r.needed_for,
  CASE WHEN t.table_name IS NULL THEN 'missing' ELSE 'visible' END AS status
FROM required_objects AS r
LEFT JOIN workspace.information_schema.tables AS t
  ON t.table_schema = 'retail_demo' AND t.table_name = r.object_name
ORDER BY status, r.object_name;

-- B2B evidence (V2): datasets 7, 9 and 10 need rows here. Zero B2B values in
-- gold_store_b2b_monthly (dataset 8) are not evidence, because that view fills them with 0.
SELECT
  COUNT(*) AS crm_opportunities,
  COUNT_IF(status = 'pending') AS open_opportunities,
  COUNT_IF(status = 'lost') AS lost_opportunities
FROM workspace.retail_demo.gold_crm_opportunities;

-- Forecast evidence (D8): both counts above zero once the forecast has run.
SELECT
  (SELECT COUNT(*) FROM workspace.retail_demo.gold_demand_forecast) AS forecast_rows,
  (SELECT COUNT(*) FROM workspace.retail_demo.forecast_accuracy) AS accuracy_rows;
