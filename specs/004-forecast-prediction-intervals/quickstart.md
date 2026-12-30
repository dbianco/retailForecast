# Quickstart: validating forecast prediction intervals (F4)

**Spec**: [spec.md](./spec.md) | **Contracts**: [contracts/](./contracts/) | **Data model**: [data-model.md](./data-model.md)

Two parts: offline checks that run anywhere and in CI (§1–§2), and a required manual verification on Databricks (§3) for the outcomes that need the demo data, the tracking server and the dashboard. F4 counts as done only when §3 is recorded as PASS.

## 1. Offline checks (laptop or CI)

Prerequisites: Python 3.11 and `pip install -r requirements-test.txt -r requirements-lint.txt`. Nothing new is added to either file.

```sh
python -m pytest tests/test_forecast.py -q --durations=5   # new and existing forecast tests
python -m pytest -q --durations=5 --cov                     # whole suite, exactly the F1 CI command
ruff check .
sqlfluff lint src
```

Expected:
- All tests pass. The new forecast tests add at most 10 s, and the whole suite stays well under the CI test step's 1-minute timeout (R8, SC-006).
- The coverage gate is unchanged: its scope is still only the Odoo modules.
- `ruff` and `sqlfluff` report no new findings, and no new per-file ignore is added.

## 2. Scenario → test map (offline)

| Spec item | Test (in `tests/test_forecast.py`) |
|---|---|
| FR-002, SC-003 | characterisation: fixture backtest predictions of `train_model` unchanged; `DEFAULT_PARAMS` literal unchanged (written before the library change) |
| FR-001, FR-003 | `train_quantile_model` at 0.1 and 0.9 trains on the fixture, returns one prediction per row, and two fits are identical; invalid quantile raises |
| US1-1, US1-2, FR-004, edge "crossing", "negative" | `order_intervals` on crossing and negative inputs: ordered, ≥ 0, point unchanged, crossed count correct |
| US1-4, FR-005, edge "rounding collapses" | `order_intervals` rounding edges (0.04/0.05/0.06; low 2.26 vs point 2.25): ordered after rounding, equal values allowed |
| US1-5 | `order_intervals(...)["forecast_units"] == round(max(point, 0), 1)` |
| US2-3, FR-009, edge "zero-sales" | `interval_coverage` known inputs: 10 actuals → 0.9 with one boundary value counted inside; 0 actual with 0 low counted inside; shares sum to 1; empty input raises |
| US2-4, FR-012 | `coverage_warning` at 0.74 and 0.86 → text with the value; at 0.75 and 0.85 → `None` |
| FR-013, FR-023 | all of the above run under plain pytest with no workspace, tracking server or registry |
| US1 independent test | fixture end to end: backtest the three models, `order_intervals`, every row 0 ≤ p10 ≤ point ≤ p90 with one decimal |

Not offline (see §3): SC-001 coverage on demo data, US1-3 width versus variability, the registry, the table, the dashboard and Genie.

## 3. Manual verification on Databricks (required; operator; outside CI)

Prerequisites: the workspace from the README "How to run it", with the pipeline already run. Run `src/04_demand_forecast.py` once before the change (baseline) and once after. Record the evidence (metric values, query outputs, screenshots or links) in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`. That file is created by the verification task, not by this plan.

| # | Check | Pass when |
|---|---|---|
| V1 | Backtest run metrics | `interval_coverage` is in 0.75–0.85 (SC-001; if not, follow research R12 before going further); the shares below and above, promo coverage, crossed rows and quantile params are logged; `coverage_in_target=true` |
| V2 | Table invariants (SQL below) | 0 violations; 0 NULLs; 1 distinct value per version column and run id; 13,440 rows (SC-002, FR-008, FR-016) |
| V3 | Width versus variability (US1-3, R11) | `interval_width_wape_spearman > 0` and `interval_width_ratio_top_vs_bottom_decile > 1` |
| V4 | Point forecast unchanged (SC-003, FR-002) | `wape`, `bias`, `weekly_wape` and `promo_days_wape` equal the baseline run; `forecast_units` equals the baseline on all rows (join on `sale_date, store_id, product_id`, 0 differences). Before the post-change run, keep the baseline with `CREATE TABLE workspace.retail_demo.gold_demand_forecast_f4_baseline AS SELECT * FROM workspace.retail_demo.gold_demand_forecast`, and drop it after recording V4 |
| V5 | Dashboard (US3, FR-018–FR-020, R10) | dataset 5 returns `units_p10 ≤ units ≤ units_p90` on forecast rows and NULL bands on actual rows, with actual rows equal to the baseline; the widget shows the band (or two lines; record which) and its description carries the Note; dataset 6 returns 20 rows as before |
| V6 | Registry (FR-014–FR-017) | three models with `@champion`; equal `model_set_run_id` tags matching the table; `demand_forecast@champion` loads and predicts as before |
| V7 | Genie (US4, FR-021, SC-005) | the space instructions are updated; the new sample question answers with p10 and p90 and the "about 8 in 10" wording; the existing nine sample questions still return results |
| V8 | Failure path (FR-017), optional but recommended | in a scratch schema, make p90 registration fail (for example a wrong model name): the notebook stops, `gold_demand_forecast` is unchanged, and the `champion` aliases are unchanged |

V2 query (replace the catalog and schema if they differ):
```sql
SELECT
  COUNT(*) AS rows_total,
  COUNT_IF(NOT (forecast_p10 >= 0 AND forecast_p10 <= forecast_units AND forecast_units <= forecast_p90)) AS order_violations,
  COUNT_IF(forecast_p10 IS NULL OR forecast_p90 IS NULL OR forecast_units IS NULL) AS null_values,
  COUNT(DISTINCT model_set_run_id) AS run_ids,
  COUNT(DISTINCT model_version) AS v_point,
  COUNT(DISTINCT model_version_p10) AS v_p10,
  COUNT(DISTINCT model_version_p90) AS v_p90
FROM workspace.retail_demo.gold_demand_forecast;
```

When §3 is complete, put the measured `interval_coverage` (and the shares below and above) into the README Demand forecast section (FR-022).
