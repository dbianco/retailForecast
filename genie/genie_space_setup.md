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
| `gold_opportunity_sentiment` | F16: one row per opportunity with the sentiment of its description (positive, neutral, negative or `no label`), estimated by an AI model |
| `gold_weekly_at_risk_digest` | F16: one row per region and week with an AI-written summary of at most five at-risk customers. Not a count of all of them |

## General instructions

The text lives in [`instructions.txt`](instructions.txt), the single source tracked in the repository (a test checks it against
the code). Paste the whole file into **Instructions > General instructions**. It was written for the open access mode
(`access_mode=open`, see the README), where everyone sees every region.

**Only in enforced mode**, append this bullet to the file's text before pasting:

```
- Results are limited to the regions of the person asking (stores, sales, forecasts, stock and B2B records). An empty or
  partial result can mean that they have no access to that region, not that there is no data: say so, and never present a
  total over the visible rows as the total of the whole chain. Promotions, promotion lift, products and B2B data-quality
  counts cover the whole chain.
```

When you change the instructions, edit `instructions.txt` first, then paste it into the space.

The two F16 views are in the space; `crm_ai_run_log` is not (it is an audit table, not figures to ask about). Their text is
written by an AI model: see the last two bullets of the instructions.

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
