# Contract: dashboard datasets and Genie instructions (F4)

## Dataset 5 `actual_and_forecast_weekly` (`src/03_dashboard_queries.sql`) — changed

Header comment (replaces the current `Widget:` line, adds `Note:`):
```
-- Dataset 5: actual_and_forecast_weekly
-- Widget: line chart, x = week, y = units, color = series (actual vs forecast), filter on category;
--   band from units_p10 to units_p90 on the forecast weeks (widget description: paste the Note below)
-- Note: the band is the weekly sum of daily 10th and 90th percentile estimates. It is wider than a
--   true weekly 80% interval; read it as a cautious range, not as "8 weeks in 10".
```

Output columns:

| Column | Type | `actual` rows | `forecast` rows |
|---|---|---|---|
| `week` | DATE/TIMESTAMP (as today) | unchanged | unchanged |
| `category` | STRING | unchanged | unchanged |
| `series` | STRING | `'actual'` | `'forecast'` |
| `units` | numeric | `SUM(units_sold)` (unchanged) | `SUM(forecast_units)` (unchanged) |
| `units_p10` | numeric | `NULL` | `SUM(forecast_p10)` |
| `units_p90` | numeric | `NULL` | `SUM(forecast_p90)` |

Rules:
- The actual branch keeps its filter (last 12 weeks) and values. It gets two NULL columns, typed with `CAST(NULL AS DOUBLE)` so the `UNION ALL` is well typed.
- On forecast rows: `units_p10 ≤ units ≤ units_p90`.
- `ORDER BY week, category, series` is unchanged.
- The new lines follow sqlfluff LT01 and LT02, the same as the rest of the file.

The widget band itself is built by hand in the dashboard editor (no dashboard file in the repository until F8; R10). If the line chart offers no shaded range, the fallback is two thin lines for `units_p10` and `units_p90`. The quickstart V5 records which was used.

## Dataset 6 `forecast_watchlist` — unchanged
It reads `store_id`, `product_id` and `SUM(forecast_units)`, all unchanged (FR-020). It is re-run in V5 to prove it still returns 20 rows.

## Genie (`genie/genie_space_setup.md`) — changed

1. Data table row: `gold_demand_forecast` | "Next 28 days of forecast units per store and product, with a low (p10) and high (p90) estimate".
2. General instructions: replace the forecast bullet with:
```
- Forecasts are daily units in gold_demand_forecast: forecast_units is the point forecast, forecast_p10 the low
  estimate (demand falls below it on about 1 day in 10) and forecast_p90 the high estimate (demand exceeds it on
  about 1 day in 10). For worst case, high case, safety stock or "how much could we sell", use forecast_p90;
  for a low case use forecast_p10; describe the pair as the likely range (about 8 days in 10 fall inside).
  Summing forecast_p10 or forecast_p90 over several days gives a wider range than a true multi-day 80% interval;
  say so when you show weekly or multi-day ranges.
  When asked how reliable a forecast is, use forecast_accuracy (wape: lower is better; bias > 0 means the model
  over-forecasts).
```
3. Sample questions: add "What is the likely range of daily demand for Cola 2.25L at Cordoba Shopping next week, and what is the worst case?" Existing questions are unchanged, so there are ten in total.

## README (`README.md`) — changed
- Dashboard table row "Actual vs. forecast": add "with the 10–90% range as a band on forecast weeks".
- Genie paragraph: "nine sample questions" → "ten sample questions"; mention the low and high estimates.
- Demand forecast section: a new paragraph **Prediction intervals** (the two quantile models, the clip rule, the coverage definition and the latest demo `interval_coverage`, with the shares below and above, and the promo-day coverage), and a new paragraph **Registration choice** (three models, names, aliases, run-id tag, why; FR-014, FR-022, SC-007). The "MLflow and Unity Catalog" paragraph names the two extra models and the new columns.
