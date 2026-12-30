# Contract: MLflow tracking additions (F5)

Experiment, registry, registered models, aliases and tags are unchanged from today and from [F4 mlflow-tracking.md](../../004-forecast-prediction-intervals/contracts/mlflow-tracking.md). F5 registers no model and changes no existing param or metric (SC-003).

## Run `backtest` (same run as the existing backtest metrics, FR-018)

**Params added**:

| Param | Value |
|---|---|
| `b2b_price_window_days` | 28 |
| `b2b_price_window_start`, `b2b_price_window_end` | dates of the price window ending at the cutoff |
| `b2b_price_<category>` | price used, rounded to 2 decimals (one per category; spaces → `_`, lower case) |
| `b2b_price_source_<category>` | `realized`, `list` or `missing` |

**Metrics added**:

| Metric | Meaning |
|---|---|
| `b2b_wape_all_with`, `b2b_wape_all_without` | store × category × day WAPE, all stores |
| `b2b_wape_with_contracts_with`, `…_without` | stores with at least one B2B units row in the test window (definition in [forecast-lib.md](./forecast-lib.md) `b2b_backtest_comparison`) |
| `b2b_wape_without_contracts_with`, `…_without` | other stores; `with == without` exactly |
| `b2b_bias_<group>_<with|without>` | same groups, bias |
| `b2b_stores_<group>` | number of stores per group |
| `b2b_contracts_used` | prepared contracts with ≥ 1 active test day |
| `b2b_contracts_excluded_<reason>` | one per reason in `B2B_EXCLUSION_REASONS` (`after_cutoff` = won after the cutoff, or with no close date, so not known as won at the cutoff; repair round 2, see [forecast-lib.md](./forecast-lib.md) `prepare_contracts`) |
| `b2b_contracts_start_defaulted`, `b2b_contracts_start_clamped` | counts |
| `b2b_units_backtest_total` | Σ B2B units over the test window |

**Tag added**: `b2b_actuals_note` = "Actuals are retail sales only; B2B deliveries are not in the history, so error with B2B for stores with contracts includes the B2B units as over-forecast by construction." (FR-019). The notebook also prints this text next to the comparison table.

**Tag added only when the B2B step is skipped** (repair round 1): `b2b_skipped_reason` = the printed reason, naming the missing `gold_crm_opportunities` columns. Set on both the `backtest` and the `final` run. B2B counts are then logged as 0.

## Run `final`

**Params added**: the same price params, for the window ending on the last sales day. **Metrics added**: `b2b_contracts_used`, `b2b_contracts_excluded_<reason>`, `b2b_contracts_start_defaulted`, `b2b_contracts_start_clamped`, `b2b_rows_forecast`, `b2b_units_forecast_total`. There is no cutoff in this run, so `b2b_contracts_excluded_after_cutoff` is always 0 here.

**Order relative to registration** (repair round 2): every B2B input of this run, the B2B table rows included, is computed and checked (`validate_b2b_rows`) before the backtest run starts, so before any model is registered, tagged or aliased (FR-016, [gold-demand-forecast.md](./gold-demand-forecast.md) guarantee 3). After the three `champion` aliases move, the notebook only adds the run values (model versions, `model_set_run_id`, `created_at`) to the already-built rows and writes the table. The F4 registration order and recovery note are unchanged.

## Printed output

Both steps print one line per exclusion reason with a non-zero count, so contracts to fix in Odoo are visible in the job log (FR-004). Opportunity ids may be printed in the job log for fixing, but are never written to a table.
