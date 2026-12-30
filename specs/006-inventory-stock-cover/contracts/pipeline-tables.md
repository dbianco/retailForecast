# Contract: pipeline tables (F6)

All in `src/pipeline/retail_pipeline.sql` (catalog `workspace`, schema `retail_demo`). Existing tables are unchanged. The SQL keeps the file's style (sqlfluff LT01/LT02) and uses only constructs the local DuckDB harness accepts (research R13).

## `bronze_inventory` (streaming table)

Like `bronze_sales`: `SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at FROM STREAM read_files('/Volumes/workspace/retail_demo/raw/inventory/', format => 'csv', header => true, schemaHints => 'stock_date DATE, store_id STRING, product_id STRING, opening_stock INT, units_received INT, units_sold INT, closing_stock INT, is_stockout INT')`. Comment: raw daily inventory as loaded from the gzip CSV files.

## `silver_inventory` (streaming table)

| Column | Type | From |
|---|---|---|
| `stock_date` | DATE | bronze |
| `store_id` | STRING | bronze |
| `product_id` | STRING | bronze |
| `opening_stock` | INT | bronze |
| `units_received` | INT | bronze |
| `units_sold` | INT | bronze |
| `closing_stock` | INT | bronze |
| `is_stockout` | BOOLEAN | `is_stockout = 1` |
| `source_file` | STRING | bronze |
| `ingested_at` | TIMESTAMP | bronze |

Expectations:

| Name | Predicate | On violation |
|---|---|---|
| `store_present` | `store_id IS NOT NULL` | DROP ROW |
| `product_present` | `product_id IS NOT NULL` | DROP ROW |
| `date_present` | `stock_date IS NOT NULL` | DROP ROW |
| `stock_not_negative` | `closing_stock >= 0` | DROP ROW |
| `stock_balance_holds` | `opening_stock + units_received - units_sold = closing_stock` | (warn: counted, kept) |

Comment: daily stock per store and product, validated; rows without a key or with negative stock are dropped (FR-008). On demo data 0 rows are dropped and 0 rows warn.

## `stock_cover_settings` (materialized view)

`SELECT 3 AS lead_time_days, CAST(3.0 AS DOUBLE) AS cover_threshold_days, 7 AS cover_horizon_days` with `CONSTRAINT lead_time_in_range EXPECT (lead_time_days BETWEEN 1 AND 28) ON VIOLATION FAIL UPDATE`. Comment says: edit this line to change the lead time (1–28 days) or the alert threshold; the horizon is fixed at 7 by the spec.

## `retail_forecast_input` (temporary view, internal to the pipeline)

The only place the pipeline reads `gold_demand_forecast`. It makes the F4 columns optional, so a forecast table written before F4 (today's `src/04_demand_forecast.py` writes no `forecast_p10`, `forecast_p90` or `model_set_run_id`) is a value with a reason, never an analysis error (research R16, spec edge case "Forecast without F4 columns", FR-012).

```sql
CREATE TEMPORARY VIEW retail_forecast_input AS
SELECT
  sale_date, store_id, product_id, forecast_units, model_version,
  CAST(get_json_object(f4_json, '$.forecast_p90') AS DOUBLE) AS forecast_p90,
  get_json_object(f4_json, '$.model_set_run_id') AS model_set_run_id
FROM (
  SELECT f.*, to_json(struct(f.*)) AS f4_json
  FROM gold_demand_forecast AS f
  WHERE f.product_id IS NOT NULL          -- retail rows; equals demand_type = 'retail' (F5 guarantee 5)
);
```

- Only columns that exist since F1 (`sale_date`, `store_id`, `product_id`, `forecast_units`, `model_version`) are named directly. `struct(f.*)` expands whatever columns the table has, and `get_json_object` returns NULL for a key that is absent (or NULL, since `to_json` omits NULL fields). No statement names `forecast_p90` or `model_set_run_id` as a column of `gold_demand_forecast`.
- With F4's table the two values equal the real columns (`forecast_p90` is one-decimal, so the JSON text round-trips exactly).
- The sketch fixes the behaviour, not the final text; the implementation may change the shape if the guarantees below and the harness tests still hold.

## `gold_stock_cover` (materialized view)

One row per (`store_id`, `product_id`) present in `silver_inventory`, all with `stock_date = MAX(silver_inventory.stock_date)`. Inputs: `silver_inventory`, `stock_cover_settings`, `dim_store` (LEFT JOIN), `dim_product` (LEFT JOIN), and `retail_forecast_input` (retail rows of `gold_demand_forecast`, filtered on `product_id IS NOT NULL`, which equals `demand_type = 'retail'` by F5 guarantee 5 and works before F5; research R7).

Repeated input keys (implement repair round 1): the inventory files hold one row per store, product and day (data-model V1), but `silver_inventory` does not enforce it, so a re-delivered or renamed file can load the same key twice. Before joining, `gold_stock_cover` keeps one latest-date stock row per pair: the most recent load (`ingested_at` descending, then `source_file` descending) and, on a full tie, the lower `closing_stock`. A repeated load therefore never adds a row or a second alert for a pair (guarantee 1). Retail forecast rows are unique per (`sale_date`, `store_id`, `product_id`) by the F4/F5 contract (F5 `gold-demand-forecast.md` guarantee 6, `mode("overwrite")` per run); F6 relies on that guarantee and does not deduplicate the forecast.

| Column | Type | Meaning |
|---|---|---|
| `stock_date` | DATE | latest stock date |
| `store_id`, `store_name` | STRING | |
| `product_id`, `product_name`, `category` | STRING | |
| `closing_stock` | INT | stock on hand at the end of `stock_date`; NULL only for `no_stock_on_latest_date` |
| `forecast_start_date` | DATE | `MIN(sale_date)` of retail forecast rows (NULL if missing) |
| `forecast_7d_units` | DECIMAL(18,1) | Σ point forecast over `stock_date + 1 … + 7` (NULL unless the window is complete; shown whenever all 7 days are present, whatever the `undefined_reason`, also on a stale run that covers them; data-model §6) |
| `avg_daily_forecast_units` | DECIMAL(18,4) | `forecast_7d_units / 7`; display only, never used to compute `days_of_cover` |
| `days_of_cover` | DECIMAL(18,2) | `ROUND(CAST(closing_stock AS DECIMAL(18,0)) * 7 / forecast_7d_units, 2)` (exact decimals, one rounding step; equals stock ÷ (7-day forecast ÷ 7), research R9); NULL when undefined |
| `cover_threshold_days` | DOUBLE | from settings (3.0) |
| `below_threshold` | BOOLEAN | `days_of_cover < cover_threshold_days` on the cover as shown, rounded to 2 decimals (an unrounded 2.996 shows 3.00 and is not flagged); FALSE when cover is NULL; never NULL |
| `lead_time_days` | INT | from settings (3) |
| `lead_time_demand_units` | DECIMAL(18,1) | Σ point forecast over `stock_date + 1 … + lead_time_days` |
| `safety_stock_units` | DECIMAL(18,1) | Σ (`forecast_p90 − forecast_units`) over the same days (F4); NULL unless every lead-window day has a `forecast_p90` |
| `suggested_order_qty` | INT | `CEIL(GREATEST(lead_time_demand_units + safety_stock_units − closing_stock, 0))`; NULL when undefined |
| `model_version` | BIGINT | from the retail forecast rows |
| `model_set_run_id` | STRING | F4's run id; NULL when the forecast is missing or was written before F4 (no `model_set_run_id` column) |
| `undefined_reason` | STRING | NULL, or one of `forecast_missing`, `forecast_stale`, `no_stock_on_latest_date`, `no_forecast_for_pair`, `zero_forecast`, `no_p90_forecast` (first match in that order; data-model §6). `no_p90_forecast` is the only reason with cover defined: the order is undefined because the forecast has no F4 high estimate |

Guarantees:
1. Row count = distinct pairs in `silver_inventory` (480 on demo data); one distinct `stock_date` (FR-009, SC-004).
2. `suggested_order_qty IS NOT NULL ⇔ undefined_reason IS NULL`, and `days_of_cover IS NOT NULL ⇔ (undefined_reason IS NULL OR undefined_reason = 'no_p90_forecast')`.
3. `suggested_order_qty ≥ 0` and whole; `below_threshold` is never NULL; rows with NULL cover have `below_threshold = FALSE` (FR-012, US4.4). Rows with `no_p90_forecast` have a real `below_threshold`, so the alert still works without F4 (spec edge case "Forecast without F4 columns").
4. B2B forecast rows never add rows or change values (US2.4).
5. The refresh never fails because of the forecast (missing, stale, partial, zero, or written before F4 without `forecast_p90`/`model_set_run_id`; FR-012, research R16). It does fail, by design, if `lead_time_days` is outside 1–28.
6. Precision: all forecast sums are exact one-decimal values, so `CEIL` is never pushed up by binary rounding (research R9).

Table comment: one row per store and product for the latest stock date: stock on hand, days of cover = closing stock ÷ (next 7 days of retail point forecast ÷ 7), below_threshold = cover < 3 days on the cover as shown, rounded to 2 decimals, suggested order = lead-time point forecast + Σ(p90 − point) over the lead time − stock, at least 0, rounded up; the summed p90 margin is a conservative buffer, not an 80% interval; undefined_reason explains NULL cover or a NULL order (no_p90_forecast: forecast without F4's high estimate).
