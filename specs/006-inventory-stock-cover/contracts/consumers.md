# Contract: dashboard dataset, README and Genie (F6)

## Dashboard — `src/03_dashboard_queries.sql`

Datasets 1–10 are byte-unchanged (FR-019). A new section is appended at the end:

```
-- ===========================================================================
-- Stock page. Requires silver_inventory and gold_stock_cover from src/pipeline/retail_pipeline.sql
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- Dataset 11: stock_cover_watchlist
-- Widgets: table of pairs by days of cover (lowest first, undefined last), and a counter of pairs below 3 days
-- Cover = closing stock / (next 7 days of retail forecast / 7); order = lead-time forecast + p90 margin - stock.
-- ---------------------------------------------------------------------------
```

Query columns: `store_name`, `product_name`, `category`, `closing_stock`, `days_of_cover`, `suggested_order_qty`, `below_threshold`, `undefined_reason`, `stock_date` (plus `store_id`, `product_id` for tie-breaks). Order: `days_of_cover IS NULL, days_of_cover, store_id, product_id`. No `LIMIT` (the table widget shows the top rows; SC-005: the 10 riskiest pairs are the first 10 rows).

## README (`README.md`)

- **Data model**: a source-file row `inventory_YYYY_MM.csv.gz (23 files) | 335,520 | stock_date, store_id, product_id, opening_stock, units_received, units_sold, closing_stock, is_stockout`; a bullet "**Stock and stock-outs**": deliveries every 2–7 days per product and store, about 1% recorded stock-out days with zero stock and sales, the sell-out day before each, recovery delivery after; zero-sales days from noise are not stock-outs.
- **Pipeline table**: rows for `bronze_inventory`, `silver_inventory` (expectations), `stock_cover_settings`, `gold_stock_cover`.
- **New paragraph "Stock cover and suggested orders"**: formulas (cover, lead-time demand, safety stock, order), threshold 3 days applied to the cover as shown, rounded to 2 decimals (so 3.00 shown is not below the threshold), lead time 3 days and where to change both (`stock_cover_settings`), the undefined reasons (including `no_p90_forecast`: cover is shown but the order waits until the forecast has F4's high estimate), the caveat that summing daily p90 over the lead time is a conservative buffer and not an 80% interval (F4 warning), and that the job refreshes the pipeline again after the forecast (FR-015).
- **Alert**: how to create it from `src/05_stock_cover_alert.sql` and the Free Edition outcome (FR-018).
- **How to run it**: step 3 mentions the empty forecast placeholder; step 4 mentions inventory files; step 10 adds "then run the pipeline again"; step 11 "eleven datasets"; a new optional step for the alert; step 13 mentions the third job task.
- **Upgrading an existing workspace** (new short note next to "How to run it"; plan review warning, research R6): a workspace that already runs `retail_daily` has no `inventory/` folder in its volume, and the F6 pipeline's `bronze_inventory` fails on a missing folder. So, in this order: (1) re-run `01_generate_data.py` (the F6 version) into `/Volumes/workspace/retail_demo/raw`, which creates `inventory/` and rewrites the existing files with identical bytes that Auto Loader does not load again; (2) then deploy the F6 pipeline SQL and the job (`databricks bundle deploy`, or the README's manual pipeline steps); (3) run `retail_daily`. If the pipeline was deployed first and the refresh failed, run the generator and then the job again. The job never runs the generator, so this is a one-time step per workspace. Checked in quickstart §6.7.
- **Files table**: `src/05_stock_cover_alert.sql`; `data/` mentions inventory files; `src/03_dashboard_queries.sql` "Eleven dashboard datasets".
- **Architecture paragraph**: "A daily job runs the pipeline, then the forecast, then the pipeline again for stock cover".

## Genie (`genie/genie_space_setup.md`)

- Data table rows: `silver_inventory` — "Daily stock per store and product: opening, received, sold, closing, stock-out flag"; `gold_stock_cover` — "Latest stock per store and product with days of cover against the next 7 days of forecast and a suggested order".
- One instruction bullet: cover and suggested orders exist only for the latest stock date; NULL cover has an `undefined_reason`, and `no_p90_forecast` means cover is valid but no order is suggested yet; "running out" means `below_threshold`; a stock-out day is `is_stockout`, not a zero-sales day.
- One sample question: "Which products will run out first at Palermo, and how much should we order?"
