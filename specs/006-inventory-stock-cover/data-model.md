# Data Model: F6

## Source file: `raw/inventory/inventory_YYYY_MM.csv`
One row per date, store and product (same grain and monthly split as sales).

- `inventory_date` DATE, required
- `store_id` STRING, required, in `dim_store`
- `product_id` STRING, required, in `dim_product`
- `closing_stock` INT, >= 0
- `units_delivered` INT, >= 0
- `is_stockout` BOOLEAN. True implies `closing_stock` = 0 and the sales units for that day = 0.

Rules: non-stock-out day: `closing_stock` = previous day `closing_stock` + `units_delivered` - units sold. Stock-out day: `closing_stock` = 0 wins over any delivery. The first day starts from zero opening stock and is a delivery day. The day after a stock-out is also a delivery day (unless it is a stock-out itself); if it falls on a regular delivery day the two deliveries are summed. A stock-out day has `units_delivered` = 0.

## `bronze_inventory` (streaming table, pipeline)
Raw file rows plus `source_file`, `ingested_at`, loaded with Auto Loader like `bronze_sales`.

## `silver_inventory` (streaming table, pipeline)
Same columns, typed. Expectations, all `DROP ROW`: store present, product present, date present, `closing_stock >= 0`. Keeps `is_stockout`.

## `replenishment_params` (view, job task `stock_cover`)
Single row: `cover_horizon_days` = 7, `lead_time_days` = 7, `low_cover_threshold_days` = 3. The only place these numbers appear.

## `gold_stock_cover` (view, job task `stock_cover`)
One row per store and product at the latest `inventory_date`.

- `inventory_date`, `store_id`, `store_name`, `product_id`, `product_name`, `category`
- `stock_on_hand` INT
- `forecast_units_window` DOUBLE: sum of retail `forecast_units` for the window
- `days_used` INT: forecast days actually in the window (7 normally)
- `avg_daily_forecast` DOUBLE = `forecast_units_window` / `days_used`
- `cover_days` DOUBLE: `stock_on_hand` / `avg_daily_forecast`; NULL when the average is 0
- `lead_time_days`, `lead_time_demand`, `safety_stock`, `suggested_order_units` INT
- `at_risk` BOOLEAN: `cover_days` < `low_cover_threshold_days`; false when `cover_days` is NULL

Excluded: pairs without inventory or without forecast rows after the latest inventory date. B2B units are not used.

## Relationships
`silver_inventory` joins `dim_store` and `dim_product` on ids. `gold_stock_cover` joins `silver_inventory` (latest date) with `gold_demand_forecast` (store, product, date).
