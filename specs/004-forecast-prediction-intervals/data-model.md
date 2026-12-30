# Data model: Forecast prediction intervals (F4)

**Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md) | **Research**: [research.md](./research.md)

Entities from the spec's Key Entities, with fields, rules and the requirement each rule serves. Exact table and tracking contracts are in [contracts/](./contracts/).

## 1. Quantile model set

Three models trained together in one MLflow run on the same rows and features.

| Member | Library call | Loss | Registered name | Alias |
|---|---|---|---|---|
| point | `train_model(rows)` | Poisson, `DEFAULT_PARAMS` (unchanged) | `{catalog}.{schema}.demand_forecast` | `champion` |
| low | `train_quantile_model(rows, 0.1)` | quantile 0.1, `QUANTILE_PARAMS` | `{catalog}.{schema}.demand_forecast_p10` | `champion` |
| high | `train_quantile_model(rows, 0.9)` | quantile 0.9, `QUANTILE_PARAMS` | `{catalog}.{schema}.demand_forecast_p90` | `champion` |

Rules:
- Same `FEATURES`, same training rows, same encoder and `random_state` for all three (FR-001, FR-003; R1).
- `DEFAULT_PARAMS` and `train_model` defaults do not change (FR-002).
- `QUANTILE_PARAMS = {**DEFAULT_PARAMS, "loss": "quantile"}` unless R12 tuning fixes other values. The quantile level is never stored in it.
- All three versions carry the tags `model_set_run_id` (same value) and `model_role` (R4).
- Lifecycle: `trained (in memory)` → `registered (new versions, no alias)` → `champion (all three aliases moved)`. The step from registered to champion happens only when all three are registered. A failure before that leaves the previous `champion` set in place (FR-016, FR-017; R13).

## 2. Interval values (per row, in memory)

Produced by `order_intervals(low_raw, point_raw, high_raw, decimals=1)` for the backtest test rows and for the future rows.

| Field | Type | Rule |
|---|---|---|
| `forecast_p10` | float, 1 decimal | `round(min(max(low_raw, 0), max(point_raw, 0)), 1)` |
| `forecast_units` | float, 1 decimal | `round(max(point_raw, 0), 1)`, the same value today's notebook writes |
| `forecast_p90` | float, 1 decimal | `round(max(max(high_raw, 0), max(point_raw, 0)), 1)` |
| crossed count | int (one per call) | rows with `max(low_raw,0) > max(point_raw,0)` or `max(high_raw,0) < max(point_raw,0)` |

Invariant: `0 ≤ forecast_p10 ≤ forecast_units ≤ forecast_p90` on every row, after rounding (FR-004, FR-005; R2). Equal values are valid, for example on slow movers.

## 3. Forecast row (`gold_demand_forecast`)

One row per store × product × day for the next 28 days (480 pairs × 28 = 13,440 rows on demo data). The full schema is in [contracts/gold-demand-forecast.md](./contracts/gold-demand-forecast.md).

| Column | Type | Status |
|---|---|---|
| `sale_date` | DATE | unchanged |
| `store_id`, `product_id`, `category`, `region` | STRING | unchanged |
| `discount_pct` | DOUBLE | unchanged |
| `forecast_units` | DOUBLE | unchanged name, meaning and values (FR-007, US1-5) |
| `forecast_p10` | DOUBLE | **new**, low estimate, daily units |
| `forecast_p90` | DOUBLE | **new**, high estimate, daily units |
| `model_version` | INT (bigint in Spark from pandas int64, as today) | unchanged, point model version |
| `model_version_p10`, `model_version_p90` | same type as `model_version` | **new** (FR-008; R5) |
| `model_set_run_id` | STRING | **new**, MLflow run id of the set (FR-016) |
| `created_at` | TIMESTAMP | unchanged |

Validation (checked by the quickstart SQL, V2): the order invariant on all rows; no NULL in the three forecast columns; one distinct value each for `model_set_run_id`, `model_version`, `model_version_p10` and `model_version_p90`.

## 4. Backtest interval metrics (MLflow run `backtest`)

| Metric | Definition |
|---|---|
| `interval_coverage` | share of test rows with `forecast_p10 ≤ units_sold ≤ forecast_p90` (inclusive), rows not weighted |
| `interval_share_below_p10` | share with `units_sold < forecast_p10` |
| `interval_share_above_p90` | share with `units_sold > forecast_p90` |
| `promo_days_interval_coverage` | `interval_coverage` on rows with `discount_pct > 0` |
| `interval_crossed_rows_backtest`, `…_share` | crossed count from §2 and its share of test rows |
| `interval_width_wape_spearman`, `interval_width_ratio_top_vs_bottom_decile` | informational (R11) |

Rules: `coverage + share_below + share_above = 1` exactly. The values are the ordered and rounded ones (US2-5). Outside 0.75–0.85 the run warns and continues (FR-012). The params are listed in [contracts/mlflow-tracking.md](./contracts/mlflow-tracking.md).

## 5. Dashboard band (dataset 5 row)

| Column | Actual rows | Forecast rows |
|---|---|---|
| `week`, `category`, `series`, `units` | unchanged | unchanged (`units = SUM(forecast_units)`) |
| `units_p10` | NULL | `SUM(forecast_p10)` |
| `units_p90` | NULL | `SUM(forecast_p90)` |

Invariant: `units_p10 ≤ units ≤ units_p90` on forecast rows, which follows from the row invariant (FR-018; R7).

## Relationships

- One quantile model set → many forecast rows (linked by `model_set_run_id` and the three version columns).
- One backtest run → one set of interval metrics. The backtest models are not registered (as today).
- Forecast rows → dashboard band (aggregated by week and category) and Genie (read directly).
