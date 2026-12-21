# Data Model: Forecast Prediction Intervals

## gold_demand_forecast (latest run, overwritten)
Existing columns unchanged: `sale_date`, `store_id`, `product_id`, `category`, `region`, `discount_pct`, `forecast_units`, `model_version`, `created_at`, `run_id`.

New columns:
- `forecast_p10` (double): 10th percentile estimate, units.
- `forecast_p90` (double): 90th percentile estimate, units.

Rules: `0 <= forecast_p10 <= forecast_units <= forecast_p90`; all rounded to one decimal; never NULL in a new run.

## gold_demand_forecast_history (append)
Same two columns, appended with `mergeSchema`. Rows from earlier runs have NULL bounds.

## forecast_accuracy (overwritten each run)
Existing: `store_id`, `product_id`, `category`, `actual_units`, `forecast_units`, `wape`, `bias`.
New: `interval_coverage` (share of the 28 test days inside the range, 0 to 1), `mean_interval_width` (mean of p90 - p10, units).

## MLflow backtest run
New metrics: `interval_coverage` (overall, target 0.75 to 0.85), `interval_width_mean`. New params: `quantiles` ("0.1,0.9"), and `interval_widen_factor` only if the fallback calibration is used.

## Registered models (Unity Catalog, `workspace.retail_demo`)
- `demand_forecast`: expected value, alias `champion`.
- `demand_forecast_p10`: 10th percentile, alias `champion`.
- `demand_forecast_p90`: 90th percentile, alias `champion`.
Version tags: `backtest_wape` (point model, as today), `paired_point_version` (quantile models), `quantile` (`0.1`/`0.9`).

## Validation and state
Ordering is enforced by `enforce_interval` before any write. Promotion is one decision for all three models: the alias moves on all three or none, after the tables are written.
