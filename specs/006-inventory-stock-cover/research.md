# Research: F6 Inventory, Stock Cover and Stock-Out Alerts

No NEEDS CLARIFICATION remained in the spec; these are the design questions the spec left to the plan.

## R1. Delivery cadence and order-up-to rule
- **Decision**: per store-product pair a fixed cycle of 3, 4 or 5 days (drawn once) with a random phase. Day 1 is always a delivery day, and so is the day after a stock-out (unless that day is a stock-out too). If that extra delivery lands on a regular delivery day, `units_delivered` is the sum of both; a stock-out day forces closing stock and delivery to 0. Delivered quantity on a delivery day = units sold until the next delivery + buffer, minus opening stock, floored at 0. Buffer = uniform(0, 1.5) days of the pair's mean units.
- **Rationale**: guarantees no negative stock and the identity `closing = previous + delivered - sold` on every non-stock-out day (FR-004, FR-005). The buffer makes cover vary so some pairs fall under 3 days at the latest date, which gives the demo something to alert on.
- **Alternatives**: reactive reorder point (can go negative or need backorders, breaks FR-005); order-up-to on mean demand only (random Poisson demand would produce negative stock); clipping stock at zero after the fact (breaks the identity).

## R2. Keeping sales unchanged
- **Decision**: refactor `build_sales` into an internal step returning the DataFrame plus the clean units array and the stock-out mask; `build_sales` keeps its signature. Inventory uses a separate generator `default_rng([SEED, 1])`.
- **Rationale**: the mask draw `rng.random(units.shape) < 0.01` already exists, so capturing it adds no draw. Later draws (bad-row injection) stay in the same order. SC-007 is proven by comparing against committed `data/sales/`.
- **Alternatives**: drawing inventory from the main RNG after sales (would be safe too, but couples future changes); adding `is_stockout` to the sales CSV (changes the bronze schema and all sales tests).

## R3. Where the stock-out flag lives
- **Decision**: `is_stockout` column in the new inventory CSV.
- **Rationale**: separates inventory facts from sales, no schema change to sales, FR-002 satisfied.
- **Alternatives**: separate stock-out events file (extra table for no benefit).

## R4. Injected bad rows
- **Decision**: inventory is derived from the clean arrays before bad-row injection, so the 167 no-store and 168 negative-unit rows have no inventory counterpart. Silver still enforces store, product, date present and stock >= 0 (FR-007).
- **Rationale**: matches the edge case in the spec; sales rows in `silver_sales` and inventory rows are therefore independent.

## R5. Where cover is computed
- **Decision**: SQL views created by a job task `stock_cover` running after `demand_forecast` (`src/05_stock_cover.sql`).
- **Rationale**: the forecast table is produced by a notebook after the pipeline run. A pipeline object reading it would fail the first run on a fresh workspace and could read the previous run's forecast afterwards. Views over `silver_inventory` and `gold_demand_forecast` are stateless and always current. SQL is the natural tool and is testable in DuckDB.
- **Alternatives**: pipeline materialized view reading the forecast (ordering problem); computing it in the forecast notebook with pandas (hides a simple join in Python, spec says the notebook changes only to read output).

## R6. SQL alerts on Free Edition
- **Decision**: provide the alert query as a file and documented manual steps; add a bundle `alerts` resource only if `databricks bundle validate` accepts it. Verify in a workspace dry-run.
- **Rationale**: a web check found no explicit statement that alerts are unsupported on Free Edition, but they need the single 2X-Small warehouse and fall under fair usage. Sources: [Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations), [SQL alerts](https://docs.databricks.com/aws/sql/user/alerts). Unconfirmed, so flagged as a risk. The condition is tested in DuckDB regardless (FR-017).

## R7. Cover edge cases in SQL
- **Decision**: window = forecast rows with `sale_date` > latest inventory date and <= that date + 7 days (the existing `gold_demand_forecast` column is `sale_date`, not `forecast_date`); `days_used` = count of those rows; average = sum / `days_used`; `cover_days` NULL when the sum is 0 (use `NULLIF`); `at_risk` = `cover_days < threshold` (NULL is false). Inner join on store and product keeps only pairs present in both; pairs present in only one side are excluded (spec Edge Case).
- **Rationale**: covers every edge case in the spec, one row per pair guaranteed by a group-by on the pair.

## R8. Suggested order
- **Decision**: `lead_time_demand` = sum of `forecast_units` over the first `lead_time_days` forecast days after the inventory date; `safety_stock` = max(0, sum(p90) - sum(forecast_units)) over the same window; `suggested_order_units` = max(0, ceil(lead_time_demand + safety_stock - stock)). Lead time and safety stock are columns. `forecast_p90` is a guaranteed column of `gold_demand_forecast` (F4 `enforce_interval`), so the view reads it unconditionally — no probe, no branch (plan D7). If F4 ever drops the column, the CAST fails loud at run time.
- **Rationale**: follows FR-010 and FR-011. With the default lead time of 7 the cover window and the lead-time window coincide.
