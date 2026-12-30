# Contract: stock-out alert (F6)

## Condition query — `src/05_stock_cover_alert.sql` (new, shipped and tested)

A Databricks SQL file (sqlfluff LT01/LT02, catalog `workspace.retail_demo`), with a header comment describing how to create the alert and stating that the 3-day threshold applies to `days_of_cover` as shown, rounded to 2 decimals (a pair shown at 3.00 days does not fire, even if its unrounded cover is just below 3; research R9). It returns one row per store–product pair with `below_threshold = TRUE` in `gold_stock_cover`:

| Column | From |
|---|---|
| `store_id`, `store_name` | `gold_stock_cover` |
| `product_id`, `product_name` | `gold_stock_cover` |
| `closing_stock` | `gold_stock_cover` |
| `days_of_cover` | `gold_stock_cover` |
| `suggested_order_qty` | `gold_stock_cover` |
| `stock_date` | `gold_stock_cover` |
| `pairs_below_threshold` | `COUNT(*) OVER ()` |

Order: `days_of_cover, store_id, product_id`. Rows with undefined cover never appear (their `below_threshold` is FALSE). The threshold is not repeated in the query; it lives in `stock_cover_settings` (one documented value, FR-017).

"Fires" means: the query returns at least one row. "Names the pair" means: that pair's row is in the result with stock, cover and suggested order (FR-016).

## Workspace alert (manual, documented in the README)

- Databricks SQL → Alerts → New alert on the query above; SQL warehouse: the workspace's warehouse (on Free Edition the single 2X-Small warehouse).
- Trigger: value of `pairs_below_threshold` (first row) `> 0`. If the query result is empty: state **OK**.
- Schedule: daily, after the `retail_daily` job (for example 07:00 America/Argentina/Cordoba, the job runs at 06:00).
- Notification: default destination is the user who creates it; the body uses the query result table so each low pair is listed. Any other destination (email list, Slack) is configured in the workspace, never in the repository (FR-018).
- Free Edition: research R12 — the limitations page does not exclude alerts; the implementation records the result of creating the alert in a Free Edition workspace in the README. If unavailable there, the README states it needs a full workspace with the same steps.

## Local test contract (FR-017, SC-006)

On harness fixture data (12 × 40 or a smaller fixture with all pairs ≥ 3.0 days of cover, plus a complete fresh forecast):
1. All pairs ≥ 3 days, including one at exactly 3.00 → 0 rows (does not fire).
2. Same data with one pair's closing stock lowered so its cover < 3 → exactly 1 row, naming that store and product, with its stock, cover and suggested order; `pairs_below_threshold = 1`.
3. Same as 2 plus pairs with undefined cover (zero forecast, missing pair forecast) and a stale-forecast variant → undefined pairs never appear; with a stale forecast the query returns 0 rows.
4. Same as 2 on a pre-F4 forecast fixture (no `forecast_p90`, no `model_set_run_id`) → exactly 1 row naming the pair, with its stock and cover and `suggested_order_qty` NULL (reason `no_p90_forecast`): the alert works without F4 (spec edge case "Forecast without F4 columns", research R16).
