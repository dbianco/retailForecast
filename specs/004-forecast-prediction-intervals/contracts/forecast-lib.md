# Contract: `src/forecast_lib.py` additions (F4)

Public names the notebook and tests rely on. Everything that exists today keeps its name, signature, defaults and behaviour (FR-002). All new functions are pure pandas, NumPy or scikit-learn code and run under plain pytest (FR-013).

## Constants

| Name | Value | Notes |
|---|---|---|
| `QUANTILE_LOW` | `0.1` | logged as param `quantile_low` |
| `QUANTILE_HIGH` | `0.9` | logged as param `quantile_high` |
| `COVERAGE_TARGET` | `(0.75, 0.85)` | logged as `coverage_target_min` / `coverage_target_max` |
| `QUANTILE_PARAMS` | `{**DEFAULT_PARAMS, "loss": "quantile"}` | may only change through the R12 procedure; never contains `quantile` |
| `DEFAULT_PARAMS` | unchanged | asserted by the characterisation test |

## Functions

### `train_model(train, **params) -> Pipeline` (unchanged)
Same behaviour as today. Internally it may call a shared private builder; its output on the same input must be identical (characterisation test, R8).

### `train_quantile_model(train, quantile, **params) -> Pipeline` (new)
- Fits the same encoder + `HistGradientBoostingRegressor` pipeline as `train_model`, with `{**QUANTILE_PARAMS, **params, "quantile": quantile}`.
- `quantile` must satisfy 0 < quantile < 1, otherwise `ValueError`.
- Uses `model_input(train)` and `train[TARGET]`, the same as `train_model`.

### `order_intervals(low, point, high, decimals=1) -> tuple[pd.DataFrame, int]` (new)
- Inputs: three array-likes of equal length. Raises `ValueError` if the lengths differ.
- Returns a DataFrame with columns `forecast_p10`, `forecast_units`, `forecast_p90` (same index as `point` when it is a Series), and the crossed-row count.
- Rule (R2): floor at 0 → `low = min(low, point)`, `high = max(high, point)` → round to `decimals`.
- Guarantees: `0 ≤ p10 ≤ point ≤ p90` on every row; `forecast_units == round(max(point, 0), decimals)`.
- Crossed count: rows where the floored low > the floored point, or the floored high < the floored point (R3).

### `interval_coverage(actual, low, high) -> dict[str, float]` (new)
- Returns `{"coverage", "share_below", "share_above"}`, with inclusive boundaries. The three values sum to 1.
- Raises `ValueError` on empty input or unequal lengths.

### `coverage_warning(coverage, target=COVERAGE_TARGET) -> str | None` (new)
- Returns `None` when `target[0] ≤ coverage ≤ target[1]`, otherwise a sentence that includes the coverage as a percentage with one decimal and the target band, for example `"Interval coverage 71.4% is outside the 75–85% target"`.

## Not in the library
MLflow logging, registration, aliases and table writes stay in `src/04_demand_forecast.py`, as today.
