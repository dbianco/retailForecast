# Quickstart: validate F4

## Prerequisites
`pip install -r requirements-dev.txt`. For the end-to-end check: a Databricks workspace with the pipeline run (`databricks bundle run retail_daily`).

## 1. Automated checks (no network)
`ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`. Expect new tests to pass: ordering and non-negative bounds, inclusive coverage, wider range for the more volatile series, sparse series with zero width.

## 2. Backtest in the workspace
Run `src/04_demand_forecast.py`. Expect in the `backtest` MLflow run: metrics `interval_coverage` between 0.75 and 0.85 and `interval_width_mean`; existing `wape`, `bias` and others equal to the previous run.

## 3. Tables
- `SELECT COUNT(*) FROM gold_demand_forecast WHERE forecast_p10 IS NULL OR forecast_p90 IS NULL OR forecast_p10 > forecast_units OR forecast_units > forecast_p90 OR forecast_p10 < 0` returns 0.
- `forecast_accuracy` has `interval_coverage` and `mean_interval_width`.

## 4. Dashboard and Genie
Run dataset 5: forecast rows have `units_low <= units <= units_high`. Ask Genie "What is the likely range for Cola 2.25L at Cordoba Shopping next week?": the answer uses the two columns and says 10th and 90th percentile.

## 5. Registry
In Unity Catalog, `demand_forecast`, `demand_forecast_p10` and `demand_forecast_p90` each have a `champion` alias, on versions whose `paired_point_version` tag matches. Time the lookup: under 2 minutes with the README.
