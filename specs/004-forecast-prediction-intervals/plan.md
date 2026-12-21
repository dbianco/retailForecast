# Implementation Plan: Forecast Prediction Intervals

**Branch**: `004-forecast-prediction-intervals` (spec names `feature/F4-forecast-prediction-intervals`) | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

## Summary

Train two more models next to the existing point model, one per quantile (10th and 90th percentile), using the same features. Write their output as `forecast_p10` and `forecast_p90` on `gold_demand_forecast` (and its history table). The point forecast stays untouched; the bounds are clipped around it (`p10 = clip(p10, 0, forecast)`, `p90 = max(p90, forecast)`), so low <= expected <= high always holds. The backtest measures interval coverage and logs it to MLflow with the other metrics. Dashboard dataset 5 gets a low and a high column for the band. The three models are registered as three Unity Catalog models with the same alias `champion`, and the Genie instructions describe the new columns.

## Technical Context

**Language/Version**: Python 3.9+ locally (ruff target py39), 3.11 in CI; Databricks SQL for the dashboard dataset

**Primary Dependencies**: pandas, scikit-learn 1.6.1 (pinned, `HistGradientBoostingRegressor(loss="quantile")`), MLflow 3.x; no new dependency

**Storage**: Unity Catalog tables `gold_demand_forecast`, `gold_demand_forecast_history` (two new columns), `forecast_accuracy` (new columns); registered models `demand_forecast`, `demand_forecast_p10`, `demand_forecast_p90`

**Testing**: pytest on `forecast_lib.py` with small synthetic panels (no network, no Databricks), same style as `tests/test_forecast_metrics.py`

**Target Platform**: Databricks serverless notebook `04_demand_forecast.py`; `forecast_lib.py` also runs locally

**Project Type**: Notebook plus pure-Python library

**Performance Goals**: Training three models stays within a Free Edition serverless run; each quantile model uses the same size as the point model (about 3x the current training time, to be measured in the quickstart)

**Constraints**: Standard scikit-learn classes only (FR-012); point forecast and its metrics unchanged (FR-011); existing columns keep their meaning; coverage between 75% and 85% (FR-007)

**Scale/Scope**: Every store x product pair, 28 days; one backtest window of 28 days

No NEEDS CLARIFICATION remain; decisions are in [research.md](./research.md).

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template, so there are no ratified principles to gate against. The plan follows `CLAUDE.md` instead: English source, standard scikit-learn classes so Model Serving works, all sales-derived features lag at least `HORIZON`, tests that need no network, no changes to the injected data-quality rows. No violations. Re-checked after design: unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/004-forecast-prediction-intervals/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── forecast-table.md
│   └── model-registry.md
└── tasks.md              # created by /speckit-tasks
```

### Source Code (repository root)

```text
src/
├── forecast_lib.py              # train_quantile_model, enforce_interval, interval_coverage, interval metrics in accuracy_table
├── 04_demand_forecast.py        # train/log/register 3 models, coverage metric, new columns, joint promotion
└── 03_dashboard_queries.sql     # dataset 5 adds units_low / units_high
genie/genie_space_setup.md       # instructions and sample question for the range
README.md                        # forecast section: columns, coverage, registry scheme
tests/
└── test_forecast_intervals.py   # new
```

**Structure Decision**: Keep the single-library layout. All interval logic is pure pandas/scikit-learn in `forecast_lib.py` so tests import it; the notebook only orchestrates.

## Design Decisions

1. **Quantile models**: `HistGradientBoostingRegressor(loss="quantile", quantile=q)` inside the same `ColumnTransformer` pipeline, same features and params as the point model except `loss`. The Poisson-specific settings do not apply. `train_model` gains a `loss`/`quantile` option rather than a second function.
2. **Ordering rule**: clip, do not sort. Sorting the three values could change the expected value, which must stay as before (FR-011). Clipping keeps it fixed. Rounding to one decimal happens before clipping so stored values satisfy the inequality exactly.
3. **Coverage**: share of backtest rows with `p10 <= actual <= p90` (inclusive), computed after clipping and rounding, over all rows. Logged as `interval_coverage` (plus `interval_width_mean` for context). Logged even when outside 75-85%; the notebook prints a warning instead of failing.
4. **Calibration**: start with the raw quantile models. If coverage lands outside 75-85%, tune `max_iter`, `min_samples_leaf` and `learning_rate` for the quantile models first; a symmetric widening/narrowing factor on the distance to the point forecast, fitted on the backtest, is the fallback (R3).
5. **Registry**: three models, one alias scheme (R4, [contracts/model-registry.md](./contracts/model-registry.md)). The three are promoted together, gated by the point model's backtest WAPE as today; each version carries a `paired_point_version` tag.
6. **Per-product view**: `forecast_accuracy` gains `interval_coverage` and `mean_interval_width` per store and product, so planners see both error and range for the watchlist.
7. **Dashboard**: dataset 5 returns `units_low` and `units_high` for the forecast series (NULL for actual). The weekly band is the sum of daily bounds, which is wider than the true weekly 80% range; this is documented in the query comment.
8. **Backward compatibility**: new columns are appended; `overwriteSchema`/`mergeSchema` already used by the writes. Old history rows have NULL bounds.

## Complexity Tracking

No constitution violations; none to justify.
