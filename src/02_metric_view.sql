-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 02 - Metric view: one definition of each KPI
-- MAGIC
-- MAGIC A Unity Catalog metric view defines revenue, margin and the rest once, so the dashboard,
-- MAGIC Genie and ad hoc SQL all compute them the same way. Run after the pipeline has created `gold_daily_sales`.
-- MAGIC
-- MAGIC If your workspace rejects `version: 1.1`, change it to `version: 0.1`.

-- COMMAND ----------

CREATE OR REPLACE VIEW workspace.retail_demo.sales_metrics
WITH METRICS
LANGUAGE YAML
COMMENT 'Retail sales KPIs: revenue, units, gross margin, margin %, average selling price, promotion share'
AS $$
version: 1.1
source: workspace.retail_demo.gold_daily_sales
dimensions:
  - name: sale_date
    expr: sale_date
  - name: sale_week
    expr: DATE_TRUNC('WEEK', sale_date)
  - name: sale_month
    expr: DATE_TRUNC('MONTH', sale_date)
  - name: region
    expr: region
  - name: city
    expr: city
  - name: store_name
    expr: store_name
  - name: store_format
    expr: store_format
  - name: category
    expr: category
  - name: brand
    expr: brand
  - name: product_name
    expr: product_name
  - name: on_promotion
    expr: on_promotion
measures:
  - name: revenue
    expr: SUM(net_revenue)
  - name: units_sold
    expr: SUM(units_sold)
  - name: gross_margin
    expr: SUM(gross_margin)
  - name: margin_pct
    expr: SUM(gross_margin) / NULLIF(SUM(net_revenue), 0)
  - name: avg_selling_price
    expr: SUM(net_revenue) / NULLIF(SUM(units_sold), 0)
  - name: promo_revenue_share
    expr: SUM(CASE WHEN on_promotion THEN net_revenue ELSE 0 END) / NULLIF(SUM(net_revenue), 0)
$$;

-- COMMAND ----------

-- Try it: revenue and margin by region, for the latest month with data
SELECT
  region,
  MEASURE(revenue) AS revenue,
  MEASURE(gross_margin) AS gross_margin,
  MEASURE(margin_pct) AS margin_pct
FROM workspace.retail_demo.sales_metrics
WHERE sale_month = (SELECT DATE_TRUNC('MONTH', MAX(sale_date)) FROM workspace.retail_demo.gold_daily_sales)
GROUP BY region
ORDER BY revenue DESC;
