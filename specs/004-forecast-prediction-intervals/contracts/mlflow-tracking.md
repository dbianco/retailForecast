# Contract: MLflow tracking and Unity Catalog registry (F4)

Experiment `/Users/<user>/retail-demand-forecast` and registry `databricks-uc`, both unchanged. Everything existing is kept. This contract lists only the additions.

## Run `backtest` (no models registered, as today)

**Params added**: `quantile_low` = 0.1, `quantile_high` = 0.9, `coverage_target_min` = 0.75, `coverage_target_max` = 0.85, and `quantile_model_<key>` for every `QUANTILE_PARAMS` entry (for example `quantile_model_loss` = quantile, `quantile_model_min_samples_leaf` = 40). Existing params (`DEFAULT_PARAMS`, `horizon_days`, `cutoff`) are unchanged.

**Metrics added**:

| Metric | Type |
|---|---|
| `interval_coverage` | share 0–1 |
| `interval_share_below_p10` | share 0–1 |
| `interval_share_above_p90` | share 0–1 |
| `promo_days_interval_coverage` | share 0–1 |
| `interval_crossed_rows_backtest` | count |
| `interval_crossed_rows_backtest_share` | share 0–1 |
| `interval_width_wape_spearman` | −1 to 1, informational |
| `interval_width_ratio_top_vs_bottom_decile` | ratio, informational |

Existing metrics (`wape`, `bias`, `naive_wape`, `naive_bias`, `weekly_wape`, `promo_days_wape`, `promo_days_naive_wape`) keep their names and, on the same data, their values (SC-003).

**Warning**: if `coverage_warning(...)` returns text, the notebook prints `WARNING: <text>` and calls `warnings.warn(<text>)`. It sets the run tag `coverage_in_target` = `false` (otherwise `true`) and does not fail the run (FR-012).

## Run `final`

Logs three models with `mlflow.sklearn.log_model` (artifact names `model`, `model_p10`, `model_p90`), each with its own signature from `infer_signature(sample, model.predict(sample))` on the same 1,000-row sample, the same `input_example` and `serialization_format="cloudpickle"`, as today.

**Params added**: the same quantile params as the backtest. **Metrics added**: `interval_crossed_rows_forecast` and `interval_crossed_rows_forecast_share`.

## Registered models

| Name | Alias | Version tags |
|---|---|---|
| `{catalog}.{schema}.demand_forecast` | `champion` | `model_set_run_id`, `model_role=point` |
| `{catalog}.{schema}.demand_forecast_p10` | `champion` | `model_set_run_id`, `model_role=p10` |
| `{catalog}.{schema}.demand_forecast_p90` | `champion` | `model_set_run_id`, `model_role=p90` |

Order: register all three, then set the tags, then move the three aliases. A failure at any step stops the notebook before the table write (R13).

**Loading a matching set elsewhere**: load `models:/<name>@champion` for the three names and check that the three `model_set_run_id` tags are equal. If they differ, an alias move was interrupted, and the consumer must not mix the versions. Loading `demand_forecast@champion` alone keeps working exactly as before (FR-015).

**Why three models and not one** (to be copied to the README, FR-014): `demand_forecast@champion` keeps its output and signature for existing users. All three remain plain scikit-learn pipelines that Unity Catalog and Model Serving handle without custom code, and the shared run id and aliases moved last keep the set consistent. See [research.md R4](../research.md).
