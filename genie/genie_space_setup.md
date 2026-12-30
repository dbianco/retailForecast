# Genie space: "Retail sales assistant"

Create it from **Genie** in the workspace sidebar, then **New**. Paste the parts below into the matching settings.

## Data

Add these objects (all in `workspace.retail_demo`):

| Object | Why |
| --- | --- |
| `sales_metrics` | Metric view with the official KPI definitions. Genie should prefer it for revenue, margin and units |
| `gold_daily_sales` | Detail per day, store and product |
| `gold_promo_lift` | Promotion effect by product and discount |
| `gold_demand_forecast` | Next 28 days of forecast units: retail per store and product (demand_type = 'retail') and known B2B contract demand per store and category (demand_type = 'b2b'), with a low (p10) and high (p90) estimate on retail rows |
| `forecast_accuracy` | Backtest error per store and product |
| `dim_store`, `dim_product`, `dim_promotion` | Reference data, including planned promotions |
| `gold_crm_opportunities` | B2B opportunities from Odoo CRM, with industry, store, region, stage and status |
| `gold_store_b2b_monthly` | Per store and month: retail revenue next to B2B contracts won and lost |
| `silver_inventory` | Daily stock per store and product: opening, received, sold, closing, stock-out flag |
| `gold_stock_cover` | Latest stock per store and product with days of cover against the next 7 days of forecast and a suggested order |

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
- Forecasts are daily units in gold_demand_forecast: forecast_units is the point forecast, forecast_p10 the low
  estimate (demand falls below it on about 1 day in 10) and forecast_p90 the high estimate (demand exceeds it on
  about 1 day in 10). For worst case, high case, safety stock or "how much could we sell", use forecast_p90;
  for a low case use forecast_p10; describe the pair as the likely range (about 8 days in 10 fall inside).
  Summing forecast_p10 or forecast_p90 over several days gives a wider range than a true multi-day 80% interval;
  say so when you show weekly or multi-day ranges.
  When asked how reliable a forecast is, use forecast_accuracy (wape: lower is better; bias > 0 means the model
  over-forecasts).
- gold_demand_forecast has two kinds of rows. demand_type = 'retail' rows are the model forecast per store and
  product. demand_type = 'b2b' rows are units from won B2B contracts per store and category (product_id is NULL):
  monthly contract value / average category price / days in the month, from the contract start date. They hold no
  customer names. For "total demand" of a store or category, sum forecast_units over both kinds of rows; this is
  allowed because both are units (unlike retail revenue and B2B contract value, which must never be added).
  For product-level questions use only demand_type = 'retail'. Say "including business contracts" when B2B rows
  are included. On b2b rows forecast_p10 = forecast_p90 = forecast_units; summed forecast_p10 / forecast_p90 is a
  conservative band, not a percentile of the total.
- B2B data comes from Odoo CRM. expected_revenue on an opportunity is the expected MONTHLY contract value in USD,
  not a one-off sale. status is won, lost or pending (pending = still open).
  weighted_revenue = expected_revenue x probability. Win rate = won / (won + lost), using closed_date for the period.
- Retail revenue (point of sale) and B2B contract value are different measures: never add them together;
  show them side by side.
- Stock: gold_stock_cover has cover and suggested orders only for the latest stock date (one row per store and
  product). days_of_cover = closing_stock / (next 7 days of forecast / 7); suggested_order_qty is a suggestion,
  not an order. When days_of_cover is NULL, undefined_reason says why; no_p90_forecast means the cover is valid but
  no order is suggested yet. "Running out" or "low stock" means below_threshold = true (less than 3 days of cover,
  as shown, rounded to 2 decimals). A stock-out day is is_stockout = true in silver_inventory, not a day with zero
  sales.
- Round money to whole dollars and percentages to one decimal.
```

## Sample questions (shown to users)

- What was revenue by region last month, and how does it compare with the same month last year?
- Which 5 products grew the most in the last 3 months?
- How much do 20% discounts lift sales of Snacks compared with Beverages?
- What is the forecast for Cola 2.25L at Cordoba Shopping over the next two weeks?
- What is the likely range of daily demand for Cola 2.25L at Cordoba Shopping next week, and what is the worst case?
- How much Household demand does Cordoba Shopping have next week, including business contracts?
- Which stores have the least reliable forecast for Dairy products?
- Which promotions are planned for December?
- What is the open B2B pipeline by region, and how much of it is in the Proposition stage?
- Which industries have the best B2B win rate, and why do we lose deals?
- Which stores won the most B2B contract value this year compared with their retail revenue?
- Which products will run out first at Palermo, and how much should we order?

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
