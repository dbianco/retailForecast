# Genie space: "Retail sales assistant"

Create it from **Genie** in the workspace sidebar, then **New**. Paste the parts below into the matching settings.

## Data

Add these objects (all in `workspace.retail_demo`):

| Object | Why |
| --- | --- |
| `sales_metrics` | Metric view with the official KPI definitions. Genie should prefer it for revenue, margin and units |
| `gold_daily_sales` | Detail per day, store and product |
| `gold_promo_lift` | Promotion effect by product and discount |
| `gold_demand_forecast` | Next 28 days of forecast units per store and product, with a low (`forecast_p10`) and high (`forecast_p90`) estimate |
| `gold_stock_cover` | Per store and product at the latest inventory date: stock, days of cover against the 7-day retail forecast, suggested order and an at-risk flag |
| `gold_b2b_known_units` | Known daily units from won B2B contracts per store, category and day (next 28 days and the 28 backtest days) |
| `gold_b2b_contracts` | Won, active B2B contracts with store, category, monthly value, start date and whether they are usable |
| `gold_b2b_quality` | Contracts per data-quality reason (for example no_category, no_price, start_date_fallback) |
| `forecast_accuracy` | Backtest error per store and product, plus how often actuals fell inside the range (`interval_coverage`) and the mean range width (`mean_interval_width`) |
| `dim_store`, `dim_product`, `dim_promotion` | Reference data, including planned promotions |
| `gold_crm_opportunities` | B2B opportunities from Odoo CRM, with industry, store, region, stage and status |
| `gold_store_b2b_monthly` | Per store and month: retail revenue next to B2B contracts won and lost |
| `gold_customer_health` | Per B2B company with opportunities: health level (`low` means at risk) and the figures behind it. Amounts are monthly contract values, never added to retail revenue |

## General instructions

```
You answer questions about a fictional retail chain with 12 stores in Argentina.
- Money is in USD. Revenue means net revenue after discounts (net_revenue).
- Gross margin = net revenue minus units sold x unit cost. Margin % = gross margin / revenue.
- Use the sales_metrics metric view for revenue, units, gross margin, margin %, average selling price
  and promotion share; use MEASURE(<name>) for its measures.
- "Last month" means the last complete calendar month in the data. The data ends on the latest sale_date in gold_daily_sales.
- Summer is December to February (Southern Hemisphere).
- A product is "on promotion" when discount_pct > 0. Planned promotions are in dim_promotion; region NULL means all stores.
- Forecasts are daily units in gold_demand_forecast. When asked how reliable a forecast is, use forecast_accuracy
  (wape: lower is better; bias > 0 means the model over-forecasts).
- forecast_p10 and forecast_p90 are the 10th and 90th percentile of daily units (an 80% range): forecast_p10 <= forecast_units
  <= forecast_p90. For "likely range" questions, sum forecast_p10 and forecast_p90 over the period next to forecast_units and
  say they are the 10th and 90th percentile. A weekly sum of the daily bounds is wider than the true weekly range.
  interval_coverage in forecast_accuracy is the share of backtest days inside the range (about 0.8 is well calibrated);
  mean_interval_width shows how wide the range is per product.
- gold_stock_cover.cover_days is stock divided by the average daily retail forecast (no B2B units). at_risk means cover below the threshold. A NULL cover_days means the forecast is zero, not a risk.
- b2b_units in gold_demand_forecast is the known daily demand of won B2B contracts, kept apart from the retail forecast.
  forecast_total = forecast_units + b2b_units. forecast_units, forecast_p10 and forecast_p90 are retail only, so the range
  does not include b2b_units. For "how much will we need" questions use forecast_total and say how much is B2B.
  Old rows of gold_demand_forecast_history have NULL b2b_units and forecast_total.
- B2B data comes from Odoo CRM. expected_revenue on an opportunity is the expected MONTHLY contract value in USD,
  not a one-off sale. status is won, lost or pending (pending = still open).
  weighted_revenue = expected_revenue x probability. Win rate = won / (won + lost), using closed_date for the period.
- gold_customer_health.health_level is high, medium or low; low means the B2B account is at risk. Its amounts are expected
  monthly contract values over all the company's opportunities, including those in other regions.
- Retail revenue (point of sale) and B2B contract value are different measures: never add them together;
  show them side by side.
- Round money to whole dollars and percentages to one decimal.
- Results are limited to the regions of the person asking (stores, sales, forecasts, stock and B2B records). An empty or
  partial result can mean that they have no access to that region, not that there is no data: say so, and never present a
  total over the visible rows as the total of the whole chain. Promotions, promotion lift, products and B2B data-quality
  counts cover the whole chain.
```

The F16 views (`gold_opportunity_sentiment`, `gold_weekly_at_risk_digest`) and `crm_ai_run_log` are **not** added to the
space: they hold AI output for the dashboard, not figures to ask questions about.

## Sharing and region-based access

Set this up after the row filters and grants are in place (job task `apply_access`; see the README, "Access control"). Genie
runs each query with the asker's permissions, so the filters apply per user. None of this has been run in a workspace yet.

1. **Share the space** with the seven groups: `retail-hq`, `retail-region-amba`, `retail-region-centro`,
   `retail-region-cuyo`, `retail-region-noa`, `retail-region-patagonia` and `retail-region-costa`. A user in none of them
   gets no access to the space.
2. **Turn prompt matching off** where it could show another region's values. Its sample values are read with the *author's*
   permissions and shared with everyone who uses the space. In **Configure > Sources**, open a table, click the pencil next
   to a column, then **Advanced**, and turn **Format assistance** off (this also turns entity matching off). Do it for every
   column of `gold_stock_cover` and `sales_metrics`: per the
   [knowledge store documentation](https://docs.databricks.com/aws/en/genie/knowledge-store), Genie does not exclude views
   over filtered tables by itself. Tables with a row filter are excluded automatically; check that no column of one of them
   still shows Format assistance or Entity matching.
3. **Recreate a space that was set up before the filters**, so that no value sampled earlier stays in it.

## Sample questions (shown to users)

- What was revenue by region last month, and how does it compare with the same month last year?
- Which 5 products grew the most in the last 3 months?
- How much do 20% discounts lift sales of Snacks compared with Beverages?
- What is the forecast for Cola 2.25L at Cordoba Shopping over the next two weeks?
- What is the likely range for Cola 2.25L at Cordoba Shopping next week?
- Which stores have the least reliable forecast for Dairy products?
- Which promotions are planned for December?
- What is the open B2B pipeline by region, and how much of it is in the Proposition stage?
- Which industries have the best B2B win rate, and why do we lose deals?
- Which stores won the most B2B contract value this year compared with their retail revenue?
- Which store and product pairs have less than 3 days of stock cover, and how much should we order?

## Trusted SQL example (add under "SQL queries")

Question: *Revenue and margin by region for a given month*

```sql
SELECT
  region,
  MEASURE(revenue) AS revenue,
  MEASURE(margin_pct) AS margin_pct
FROM workspace.retail_demo.sales_metrics
WHERE sale_month = :month_start
GROUP BY region
ORDER BY revenue DESC
```
