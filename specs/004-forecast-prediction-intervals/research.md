# Research: Forecast Prediction Intervals

## R1. How to produce the 10th and 90th percentiles
**Decision**: Two extra `HistGradientBoostingRegressor` models with `loss="quantile"` and `quantile` 0.1 and 0.9, same features and encoder as the point model.
**Rationale**: Supported in the pinned scikit-learn 1.6.1; a standard class, so MLflow, Unity Catalog and Model Serving handle it like the point model (FR-012). Reuses features, so promotions and history affect all three the same way (FR-002).
**Alternatives**: Residual-based intervals from the point model (cheap, but the width would not depend on promotions or volatility per row); conformal prediction (good calibration, needs a calibration split and custom code); LightGBM/quantile forests (new dependency).

## R2. Enforcing low <= expected <= high
**Decision**: Clip: `p10 = min(max(p10, 0), forecast)`, `p90 = max(p90, forecast)`, after rounding all three to one decimal.
**Rationale**: Leaves the expected value unchanged (FR-011) and guarantees FR-004. Sorting could move the point forecast.
**Alternatives**: Sort the three values per row (the docs/plan.md option); rejected because it alters the point forecast.

## R3. Reaching 75-85% coverage
**Decision**: Measure first with default quantile settings. If outside the band: tune quantile-model hyperparameters; fallback is a single widening factor on the distance of p10/p90 from the point forecast, fitted on the backtest window and logged as a parameter.
**Rationale**: Poisson point model plus quantile loss models are differently shaped, so raw coverage is unknown until run; the spec accepts tuning. The factor fallback keeps models standard because it is applied outside the model.
**Alternatives**: Conformalized quantile regression (more work, a calibration split of the 28-day window leaves little data).
**Risk**: Many rows have 0 units; with discrete low counts the interval may cover more than 80% (zeros are inside [0, x]). Check coverage also on rows with actual > 0 as a diagnostic.

## R4. Registering the three models
**Decision**: Three Unity Catalog models: `demand_forecast` (unchanged, expected value), `demand_forecast_p10`, `demand_forecast_p90`, each with alias `champion`. All three versions are promoted together or not at all, using the point model's WAPE gate. Each quantile version carries tag `paired_point_version`.
**Rationale**: Keeps `demand_forecast@champion` exactly as consumers know it (FR-011). Each model serves independently with a plain sklearn flavor. A one-model-three-outputs wrapper would need a custom `pyfunc`, which breaks the "standard portable model types" rule.
**Alternatives**: One pyfunc model returning three columns (single version to track, but custom code and serving risk); one model with aliases `champion_p10` and `champion_p90` on three separate versions (confusing: versions of different quantiles share one version history).

## R5. Dashboard band
**Decision**: Add `units_low` and `units_high` to dataset 5 (NULL on the actual series) and note that weekly sums of daily bounds are a conservative-wide band.
**Rationale**: Minimal change; the existing chart keeps working with extra columns. A daily dataset is out of scope.

## R6. Training cost on Free Edition
**Decision**: Same iteration count as the point model; train the two quantile models in the backtest and again on all history, so six fits per run. Measure the run time in the quickstart.
**Rationale**: HistGradientBoosting on this panel is fast; if too slow, lower `max_iter` for quantile models only.

## R7. Genie
**Decision**: Add the two columns to the table description and instructions in `genie/genie_space_setup.md`, plus one sample question. The Genie space itself is edited by hand in the workspace.
