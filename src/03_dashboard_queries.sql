-- Datasets for the AI/BI dashboard "Retail sales and demand".
-- In the dashboard editor, open the Data tab, add one dataset per query below (Create from SQL),
-- then build the widgets listed in each header comment.
-- Catalog and schema: workspace.retail_demo

-- ---------------------------------------------------------------------------
-- Dataset 1: kpis_last_30_days
-- Widgets: 4 counters (revenue, units, gross margin, margin %), each with the change vs. the previous 30 days
-- ---------------------------------------------------------------------------
WITH bounds AS (SELECT MAX(sale_date) AS last_day FROM workspace.retail_demo.gold_daily_sales),
periods AS (
  SELECT
    CASE WHEN g.sale_date > b.last_day - INTERVAL 30 DAYS THEN 'current' ELSE 'previous' END AS period,
    g.net_revenue, g.units_sold, g.gross_margin
  FROM workspace.retail_demo.gold_daily_sales g CROSS JOIN bounds b
  WHERE g.sale_date > b.last_day - INTERVAL 60 DAYS
)
SELECT
  SUM(CASE WHEN period = 'current' THEN net_revenue END) AS revenue,
  SUM(CASE WHEN period = 'current' THEN units_sold END) AS units_sold,
  SUM(CASE WHEN period = 'current' THEN gross_margin END) AS gross_margin,
  SUM(CASE WHEN period = 'current' THEN gross_margin END) / SUM(CASE WHEN period = 'current' THEN net_revenue END) AS margin_pct,
  SUM(CASE WHEN period = 'current' THEN net_revenue END) / SUM(CASE WHEN period = 'previous' THEN net_revenue END) - 1 AS revenue_change_pct,
  SUM(CASE WHEN period = 'current' THEN units_sold END) / SUM(CASE WHEN period = 'previous' THEN units_sold END) - 1 AS units_change_pct
FROM periods;

-- ---------------------------------------------------------------------------
-- Dataset 2: monthly_revenue_by_category  (uses the metric view)
-- Widget: line chart, x = sale_month, y = revenue, color = category
-- ---------------------------------------------------------------------------
SELECT
  sale_month,
  category,
  MEASURE(revenue) AS revenue,
  MEASURE(gross_margin) AS gross_margin
FROM workspace.retail_demo.sales_metrics
GROUP BY sale_month, category
ORDER BY sale_month, category;

-- ---------------------------------------------------------------------------
-- Dataset 3: store_scorecard  (uses the metric view)
-- Widget: table sorted by revenue, plus a bar chart of revenue by region
-- ---------------------------------------------------------------------------
SELECT
  region,
  store_name,
  store_format,
  MEASURE(revenue) AS revenue,
  MEASURE(units_sold) AS units_sold,
  MEASURE(margin_pct) AS margin_pct,
  MEASURE(promo_revenue_share) AS promo_revenue_share
FROM workspace.retail_demo.sales_metrics
WHERE sale_date >= DATE '2026-01-01'
GROUP BY region, store_name, store_format
ORDER BY revenue DESC;

-- ---------------------------------------------------------------------------
-- Dataset 4: promo_lift_by_category
-- Widget: bar chart, x = discount_pct, y = lift_pct, color = category
-- Note: simple comparison with each store/product's average non-promo day, not adjusted for seasonality.
-- ---------------------------------------------------------------------------
SELECT
  category,
  discount_pct,
  SUM(promo_days) AS promo_days,
  ROUND(SUM(lift_pct * promo_days) / SUM(promo_days), 3) AS lift_pct
FROM workspace.retail_demo.gold_promo_lift
GROUP BY category, discount_pct
ORDER BY category, discount_pct;

-- ---------------------------------------------------------------------------
-- Dataset 5: actual_and_forecast_weekly
-- Widget: line chart, x = week, y = units, color = series (actual vs forecast), filter on category;
--   band from units_p10 to units_p90 on the forecast weeks (widget description: paste the Note below)
-- Note: the band is the weekly sum of daily 10th and 90th percentile estimates. It is wider than a
--   true weekly 80% interval; read it as a cautious range, not as "8 weeks in 10".
-- Needs the demand_type column, which src/04_demand_forecast.py writes from F5 on (also when it skips
--   the B2B step because the CRM B2B columns are not deployed yet). Paste this version into the dashboard
--   only after the forecast job has run once with that notebook; until then keep the previous query.
-- Series: actual = retail sales; forecast = retail forecast (demand_type = 'retail');
--   b2b_contracts = known units from won B2B contracts (demand_type = 'b2b'). Total demand = forecast + b2b_contracts.
-- ---------------------------------------------------------------------------
SELECT
  DATE_TRUNC('WEEK', sale_date) AS week,
  category,
  'actual' AS series,
  SUM(units_sold) AS units,
  CAST(NULL AS DOUBLE) AS units_p10,
  CAST(NULL AS DOUBLE) AS units_p90
FROM workspace.retail_demo.gold_daily_sales
WHERE sale_date > (SELECT MAX(sale_date) FROM workspace.retail_demo.gold_daily_sales) - INTERVAL 12 WEEKS
GROUP BY ALL
UNION ALL
SELECT
  DATE_TRUNC('WEEK', sale_date) AS week,
  category,
  'forecast' AS series,
  SUM(forecast_units) AS units,
  SUM(forecast_p10) AS units_p10,
  SUM(forecast_p90) AS units_p90
FROM workspace.retail_demo.gold_demand_forecast
WHERE demand_type = 'retail'
GROUP BY ALL
UNION ALL
SELECT
  DATE_TRUNC('WEEK', sale_date) AS week,
  category,
  'b2b_contracts' AS series,
  SUM(forecast_units) AS units,
  SUM(forecast_p10) AS units_p10,
  SUM(forecast_p90) AS units_p90
FROM workspace.retail_demo.gold_demand_forecast
WHERE demand_type = 'b2b'
GROUP BY ALL
ORDER BY week, category, series;

-- ---------------------------------------------------------------------------
-- Dataset 6: forecast_watchlist
-- Widget: table of the 20 store/product pairs with the largest backtest error
-- Needs the demand_type column, which src/04_demand_forecast.py writes from F5 on (also when it skips
--   the B2B step because the CRM B2B columns are not deployed yet). Paste this version into the dashboard
--   only after the forecast job has run once with that notebook; until then keep the previous query.
-- Retail forecast only (demand_type = 'retail'): B2B rows have no product.
-- ---------------------------------------------------------------------------
SELECT
  st.store_name,
  p.product_name,
  a.category,
  ROUND(a.wape, 3) AS backtest_wape,
  ROUND(a.bias, 3) AS backtest_bias,
  ROUND(f.next_28d_units, 0) AS forecast_next_28_days
FROM workspace.retail_demo.forecast_accuracy a
JOIN workspace.retail_demo.dim_store st ON a.store_id = st.store_id
JOIN workspace.retail_demo.dim_product p ON a.product_id = p.product_id
JOIN (
  SELECT store_id, product_id, SUM(forecast_units) AS next_28d_units
  FROM workspace.retail_demo.gold_demand_forecast
  WHERE demand_type = 'retail'
  GROUP BY store_id, product_id
) f ON a.store_id = f.store_id AND a.product_id = f.product_id
ORDER BY a.wape DESC
LIMIT 20;

-- ===========================================================================
-- B2B page (Odoo CRM). Requires the CRM tables from src/pipeline/crm_pipeline.sql
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- Dataset 7: b2b_open_pipeline
-- Widgets: counter (open pipeline value, weighted value) and a bar chart of weighted_value by region and stage
-- ---------------------------------------------------------------------------
SELECT
  region,
  stage,
  COUNT(*) AS open_opportunities,
  SUM(expected_revenue) AS pipeline_value,
  SUM(weighted_revenue) AS weighted_value
FROM workspace.retail_demo.gold_crm_opportunities
WHERE status = 'pending'
GROUP BY region, stage
ORDER BY region, stage;

-- ---------------------------------------------------------------------------
-- Dataset 8: retail_vs_b2b_by_quarter
-- Widget: combo chart, x = quarter, bars = retail_revenue, line = b2b_new_monthly_contract_value, filter on region
-- ---------------------------------------------------------------------------
SELECT
  DATE_TRUNC('QUARTER', month) AS quarter,
  region,
  SUM(retail_revenue) AS retail_revenue,
  SUM(b2b_new_monthly_contract_value) AS b2b_new_monthly_contract_value,
  SUM(b2b_deals_won) AS b2b_deals_won
FROM workspace.retail_demo.gold_store_b2b_monthly
GROUP BY ALL
ORDER BY quarter, region;

-- ---------------------------------------------------------------------------
-- Dataset 9: b2b_win_rate
-- Widgets: bar chart of win_rate by industry, and a table of lost reasons
-- ---------------------------------------------------------------------------
SELECT
  industry,
  region,
  COUNT_IF(status = 'won') AS won,
  COUNT_IF(status = 'lost') AS lost,
  COUNT_IF(status = 'won') / NULLIF(COUNT_IF(status IN ('won', 'lost')), 0) AS win_rate,
  ROUND(AVG(CASE WHEN status = 'won' THEN days_to_close END), 0) AS avg_days_to_win
FROM workspace.retail_demo.gold_crm_opportunities
GROUP BY industry, region
ORDER BY win_rate DESC;

-- ---------------------------------------------------------------------------
-- Dataset 10: b2b_lost_reasons
-- Widget: bar chart, x = lost_reason, y = deals
-- ---------------------------------------------------------------------------
SELECT lost_reason, COUNT(*) AS deals, SUM(expected_revenue) AS lost_monthly_value
FROM workspace.retail_demo.gold_crm_opportunities
WHERE status = 'lost'
GROUP BY lost_reason
ORDER BY deals DESC;

-- ===========================================================================
-- Stock page. Requires silver_inventory and gold_stock_cover from src/pipeline/retail_pipeline.sql
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- Dataset 11: stock_cover_watchlist
-- Widgets: table of pairs by days of cover (lowest first, undefined last), and a counter of pairs below 3 days
-- Cover = closing stock / (next 7 days of retail forecast / 7); order = lead-time forecast + p90 margin - stock.
-- ---------------------------------------------------------------------------
SELECT
  store_name,
  product_name,
  category,
  closing_stock,
  days_of_cover,
  suggested_order_qty,
  below_threshold,
  undefined_reason,
  stock_date,
  store_id,
  product_id
FROM workspace.retail_demo.gold_stock_cover
ORDER BY days_of_cover IS NULL, days_of_cover, store_id, product_id;
