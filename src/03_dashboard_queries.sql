-- Datasets for the AI/BI dashboard "Retail sales and demand".
-- The deployed definition is src/dashboards/retail_sales_demand.lvdash.json (bundle resource retail_dashboard).
-- This file is documentation kept in sync with that file: tests/test_dashboard_definition.py fails in CI when a
-- dataset name or query differs. Edit both together.
-- Table names are unqualified: the bundle sets the default catalog and schema (variables catalog and schema).

-- ---------------------------------------------------------------------------
-- Dataset 1: kpis_last_30_days
-- Widgets: 6 counters (revenue, units, gross margin, margin %, revenue change and units change vs. the previous 30 days)
-- ---------------------------------------------------------------------------
WITH bounds AS (SELECT MAX(sale_date) AS last_day FROM gold_daily_sales),
periods AS (
  SELECT
    CASE WHEN g.sale_date > b.last_day - INTERVAL 30 DAYS THEN 'current' ELSE 'previous' END AS period,
    g.net_revenue, g.units_sold, g.gross_margin
  FROM gold_daily_sales g CROSS JOIN bounds b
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
FROM sales_metrics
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
FROM sales_metrics
-- Year to date, derived from the data instead of a hard-coded date
WHERE sale_date >= (SELECT DATE_TRUNC('YEAR', MAX(sale_date)) FROM gold_daily_sales)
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
FROM gold_promo_lift
GROUP BY category, discount_pct
ORDER BY category, discount_pct;

-- ---------------------------------------------------------------------------
-- Dataset 5: actual_and_forecast_weekly
-- Widget: line chart, x = week, y = units, color = series (actual vs forecast), filter on category.
-- units_low and units_high draw the band around the forecast line (NULL for actual).
-- They are weekly sums of the daily 10th and 90th percentiles, so the band is wider than
-- the true 80% range of the weekly total (conservative).
-- The series 'b2b contracts' is the known units of won B2B contracts (b2b_units), a separate line next to the retail
-- forecast. Draw it stacked on top of 'forecast' for the total. It is units only: no contract revenue is added to retail revenue.
-- ---------------------------------------------------------------------------
SELECT
  DATE_TRUNC('WEEK', sale_date) AS week,
  category,
  'actual' AS series,
  SUM(units_sold) AS units,
  CAST(NULL AS DOUBLE) AS units_low,
  CAST(NULL AS DOUBLE) AS units_high
FROM gold_daily_sales
-- 12 whole weeks (Monday start, like DATE_TRUNC('WEEK')) ending with the week of the last sale, so the first week is not partial
WHERE sale_date >= DATE_TRUNC('WEEK', (SELECT MAX(sale_date) FROM gold_daily_sales)) - INTERVAL 11 WEEKS
GROUP BY ALL
UNION ALL
SELECT
  DATE_TRUNC('WEEK', sale_date) AS week,
  category,
  'forecast' AS series,
  SUM(forecast_units) AS units,
  SUM(forecast_p10) AS units_low,
  SUM(forecast_p90) AS units_high
FROM gold_demand_forecast
GROUP BY ALL
UNION ALL
SELECT
  DATE_TRUNC('WEEK', sale_date) AS week,
  category,
  'b2b contracts' AS series,
  SUM(b2b_units) AS units,
  CAST(NULL AS DOUBLE) AS units_low,
  CAST(NULL AS DOUBLE) AS units_high
FROM gold_demand_forecast
GROUP BY ALL
ORDER BY week, category, series;

-- ---------------------------------------------------------------------------
-- Dataset 6: forecast_watchlist
-- Widget: table of the 20 store/product pairs with the largest backtest error
-- ---------------------------------------------------------------------------
SELECT
  st.store_name,
  p.product_name,
  a.category,
  ROUND(a.wape, 3) AS backtest_wape,
  ROUND(a.bias, 3) AS backtest_bias,
  ROUND(f.next_28d_units, 0) AS forecast_next_28_days
FROM forecast_accuracy a
JOIN dim_store st ON a.store_id = st.store_id
JOIN dim_product p ON a.product_id = p.product_id
JOIN (
  SELECT store_id, product_id, SUM(forecast_units) AS next_28d_units
  FROM gold_demand_forecast
  GROUP BY store_id, product_id
) f ON a.store_id = f.store_id AND a.product_id = f.product_id
WHERE a.wape IS NOT NULL AND NOT isnan(a.wape)  -- pairs with no actual units have no defined error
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
FROM gold_crm_opportunities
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
FROM gold_store_b2b_monthly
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
FROM gold_crm_opportunities
GROUP BY industry, region
ORDER BY win_rate DESC;

-- ---------------------------------------------------------------------------
-- Dataset 10: b2b_lost_reasons
-- Widget: bar chart, x = lost_reason, y = deals
-- ---------------------------------------------------------------------------
SELECT lost_reason, COUNT(*) AS deals, SUM(expected_revenue) AS lost_monthly_value
FROM gold_crm_opportunities
WHERE status = 'lost'
GROUP BY lost_reason
ORDER BY deals DESC;

-- ---------------------------------------------------------------------------
-- Dataset 11: stock_cover
-- Widget: table, lowest cover first (cover_days NULL = no forecast demand, listed last). Highlight rows where at_risk is true
-- ---------------------------------------------------------------------------
SELECT
  st.store_name,
  p.product_name,
  p.category,
  c.stock_on_hand,
  c.cover_days,
  c.days_used,
  c.suggested_order_units,
  c.at_risk
FROM gold_stock_cover c
JOIN dim_store st ON c.store_id = st.store_id
JOIN dim_product p ON c.product_id = p.product_id
ORDER BY c.cover_days ASC NULLS LAST, st.store_name ASC, p.product_name ASC;

-- ---------------------------------------------------------------------------
-- Dataset 12: crm_opportunity_sentiment
-- Widget: table, one row per opportunity the viewer may see, newest opened first. Empty labels read 'no label' (F16)
-- ---------------------------------------------------------------------------
SELECT
  opportunity_name,
  customer_name,
  region,
  stage,
  status,
  sentiment
FROM gold_opportunity_sentiment
ORDER BY opened_date DESC, opportunity_id ASC;

-- ---------------------------------------------------------------------------
-- Dataset 13: crm_at_risk_digest
-- Widget: table, one row per region: this week's digest, 'Nothing at risk.' or 'No digest for this week yet.' (F16)
-- ---------------------------------------------------------------------------
SELECT
  region,
  week_start,
  message,
  customers
FROM gold_weekly_at_risk_digest
ORDER BY region;
