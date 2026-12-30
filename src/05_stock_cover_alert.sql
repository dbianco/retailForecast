-- Stock-out alert (F6): store and product pairs with less than 3 days of cover on the latest stock date.
--
-- The query returns one row per pair whose below_threshold is TRUE in gold_stock_cover, lowest cover first.
-- An empty result means every pair has at least 3 days of cover, or its cover is undefined (see undefined_reason
-- in gold_stock_cover: undefined cover never fires).
--
-- Threshold: 3 days, applied to days_of_cover as shown, rounded to 2 decimals. A pair shown at 3.00 days does not
-- fire, even if its unrounded cover is just below 3. The value lives in stock_cover_settings in
-- src/pipeline/retail_pipeline.sql (cover_threshold_days), not in this query.
--
-- How to create the alert (Databricks SQL):
--   1. SQL editor: save this query (catalog workspace, schema retail_demo) on the workspace SQL warehouse
--      (on Free Edition, the single 2X-Small warehouse).
--   2. Alerts > Create alert on the saved query. Trigger: value of pairs_below_threshold (first row) > 0.
--      If the query result is empty, the state is OK.
--   3. Schedule: daily after the retail_daily job, for example 07:00 America/Argentina/Cordoba (the job runs
--      at 06:00). Notification: the default destination is the user who creates the alert; use the query result
--      table in the body so each low pair is listed. Configure any other destination (email list, Slack) in the
--      workspace; never put a destination, address or secret in this repository.
--
-- Free Edition: the Free Edition limitations page does not exclude Databricks SQL alerts. Whether an alert can be
-- created and evaluated on Free Edition is pending the operator check (quickstart section 6.1); the README Alert
-- section records the outcome. If alerts are not available there, create the same alert on a full workspace.

SELECT
  store_id,
  store_name,
  product_id,
  product_name,
  closing_stock,
  days_of_cover,
  suggested_order_qty,
  stock_date,
  COUNT(*) OVER () AS pairs_below_threshold
FROM workspace.retail_demo.gold_stock_cover
WHERE below_threshold
ORDER BY days_of_cover, store_id, product_id;
