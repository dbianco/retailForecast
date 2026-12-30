# Implementation Plan: Forecast prediction intervals

**Branch**: `nsandrin-clean` (spec directory `004-forecast-prediction-intervals`; no new branch. `setup-plan.ps1` reported `BRANCH` as the directory name; the checked-out branch is `nsandrin-clean`) | **Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Give every forecast row a low (10th percentile) and a high (90th percentile) estimate next to the unchanged point forecast, prove on the backtest that the range covers 75–85% of actual daily units, and show it on the dashboard and in Genie. The plan has five parts:

1. **Library** (`src/forecast_lib.py`):
   - `train_quantile_model` builds the same encoder and HistGradientBoosting pipeline as the point model with `loss="quantile"` (R1).
   - `order_intervals` applies one rule everywhere: floor at 0, **clip** low and high to the point forecast, round to one decimal. It counts crossed rows (R2, R3). Clipping, not sorting, so `forecast_units` never changes.
   - `interval_coverage` and `coverage_warning` are pure functions (R6). The point model and `DEFAULT_PARAMS` are untouched (FR-002).
2. **Notebook** (`src/04_demand_forecast.py`):
   - The backtest trains three models, orders and rounds their output, and logs coverage, the shares below and above, promo-day coverage, crossed rows and width-versus-error numbers. It warns, without failing, outside 75–85%.
   - The final run trains all three models, registers **three Unity Catalog models** (`demand_forecast`, `demand_forecast_p10`, `demand_forecast_p90`) in one run with a shared `model_set_run_id` tag, moves the three `champion` aliases only after all three are registered, and only then writes the table (R4, R13).
3. **Table** `gold_demand_forecast`: adds `forecast_p10`, `forecast_p90`, `model_version_p10`, `model_version_p90` and `model_set_run_id`. Existing columns keep their meaning, and the table comment is updated (R5).
4. **Consumers**:
   - Dataset 5 keeps its long format and adds `units_p10` and `units_p90` (NULL on actual rows), with header comment notes that the band is a sum of daily estimates (R7, R10).
   - Dataset 6 is unchanged.
   - The Genie instructions and one sample question are updated.
   - The README documents the range, the coverage and the registration choice.
5. **Verification**:
   - Offline unit tests in `tests/test_forecast.py`, including a characterisation test of the point model written before the change (R8).
   - A required manual Databricks run (quickstart §3, V1–V8) for SC-001, the table, the registry, the dashboard and Genie.
   - Calibration is out of scope. If coverage misses, only the quantile models' parameters may be tuned, on an inner split (R12).

## Technical Context

**Language/Version**: Python 3.11 (CI and ruff target); the Databricks notebook runtime (serverless) for `04_demand_forecast.py`; Databricks SQL for the dashboard datasets.

**Primary Dependencies**:
- Unchanged: pandas, NumPy, scikit-learn (`HistGradientBoostingRegressor` with `loss="quantile"`, available since 1.1; test pin 1.6.1, notebook `>=1.4`), MLflow 3 with the Unity Catalog registry. No new runtime or test dependency.

**Storage**: Delta table `workspace.retail_demo.gold_demand_forecast` (overwritten each run, schema extended), MLflow experiment `retail-demand-forecast`, and three Unity Catalog registered models.

**Testing**: pytest on `tests/fixtures` (2 stores, 3 products, 120 days) through the existing `panel` and `features` session fixtures; `ruff check .` and `sqlfluff lint src` unchanged; the manual Databricks verification in quickstart §3.

**Target Platform**: Databricks Free Edition serverless (notebook, job, SQL warehouse, AI/BI dashboard, Genie). CI on `ubuntu-latest`.

**Project Type**: Data and ML notebook plus a helper library and SQL datasets inside an existing analytics repository.

**Performance Goals**:
- Training roughly triples (the spec accepts this). The final model on demo data (480 pairs × about 700 days, about 336k rows) stays within the existing job's serverless limits.
- New unit tests add at most 10 s. The CI test step keeps its 1-minute timeout (R8).

**Constraints**:
- `forecast_units` values, point WAPE and bias are unchanged (FR-002, SC-003).
- One ordering rule shared by the backtest and the published forecast (FR-004).
- The table is never overwritten with a partial set (FR-017).
- Dataset 6 and existing Genie questions keep working (FR-020, SC-005).
- No new dependency. No live services in tests.
- Planning stays on `nsandrin-clean`, with no commits, and F1–F3 specs and evidence are not modified.

**Scale/Scope**:
- 13,440 forecast rows (480 × 28) and 13,440 backtest test rows.
- Touches 3 source files (`forecast_lib.py`, `04_demand_forecast.py`, `03_dashboard_queries.sql`), `genie/genie_space_setup.md`, `README.md` and `tests/test_forecast.py`.

No `NEEDS CLARIFICATION` remains. The two choices the spec left to the plan, the ordering rule (FR-004) and registration (FR-014), are settled in R2 and R4. The five specify-review warnings are settled in R9–R12 and R5.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

**Status: no constitutional gates to evaluate.** `.specify/memory/constitution.md` is still the unfilled Spec Kit template: every principle, section and governance rule is a `[PLACEHOLDER]` token, and it has no version or ratification date. It is treated as **unapproved**. This plan derives no gates from it, invents none and does not edit it. The spec records the same thing in its Input line.

The checks below come from the spec, the operator constraints and repository conventions already in force. They are not constitutional principles.

| Check | Source | Pre-design | Post-design |
|---|---|---|---|
| Point forecast unchanged | FR-002, SC-003, US1-5 | Pass | Pass: clip rule never touches the point value (R2); `train_model` and `DEFAULT_PARAMS` unchanged, guarded by a characterisation test written first (R8) and V4 |
| Existing consumers unaffected | FR-015, FR-020 | Pass | Pass: `demand_forecast@champion` keeps its output (R4); additive columns only (R5, R7); dataset 6 untouched |
| No new dependency | F2 convention, spec Assumptions | Pass | Pass: scikit-learn quantile loss is already available |
| Offline tests inside the existing CI `test` job and time budget | FR-013, FR-023, SC-006, F1 `ci-checks.md` | Pass | Pass: plain pytest on fixtures, ≤ 10 s added, no workflow change (R8) |
| Existing lint rules pass with no new per-file ignores | `pyproject.toml` comment | Pass | Pass: notebook already has its ignores; new SQL lines follow LT01 and LT02 |
| No partial publish | FR-016, FR-017 | Pass | Pass: train all → register all → move aliases → write (R13) |
| Prior feature specs, review files and dirty files untouched | operator constraint | Pass | Pass: only `specs/004-forecast-prediction-intervals/` plan artefacts written; `reviews/` not modified |

No violations, so Complexity Tracking is empty. Once a real constitution is ratified (`/speckit-constitution`), this check should be re-run against it.

## Project Structure

### Documentation (this feature)

```text
specs/004-forecast-prediction-intervals/
├── spec.md                    # Feature specification (input, unchanged)
├── plan.md                    # This file
├── research.md                # Phase 0: decisions R1–R13 (R5 and R9–R12 settle the specify-review warnings)
├── data-model.md              # Phase 1: model set, interval values, forecast row, metrics, dashboard band
├── quickstart.md              # Phase 1: offline checks, scenario → test map, manual Databricks verification V1–V8
├── contracts/
│   ├── forecast-lib.md        # new library constants and functions
│   ├── gold-demand-forecast.md# table schema, guarantees, comment
│   ├── mlflow-tracking.md     # params, metrics, registered models, aliases, tags
│   └── consumers.md           # dataset 5 and 6, Genie text, README changes
├── checklists/
│   └── requirements.md        # (from /speckit-specify, unchanged)
├── reviews/
│   └── specify-review.md      # (unchanged; plan-review.md is written by the next review run)
├── verification/
│   └── databricks-run.md      # evidence of quickstart §3 (created by that task, not by this plan)
└── tasks.md                   # Phase 2 output (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
src/
├── forecast_lib.py            # CHANGED: QUANTILE_LOW/HIGH, COVERAGE_TARGET, QUANTILE_PARAMS; private shared
│                              #   pipeline builder used by train_model (unchanged behaviour) and new
│                              #   train_quantile_model; order_intervals, interval_coverage, coverage_warning
├── 04_demand_forecast.py      # CHANGED: markdown intro; backtest trains 3 models, orders/rounds, logs interval
│                              #   metrics/params, warns; final run logs/registers 3 models, tags, moves aliases
│                              #   last; scoring writes new columns and comment
└── 03_dashboard_queries.sql   # CHANGED: dataset 5 header comment (Widget + Note) and units_p10/units_p90

genie/genie_space_setup.md     # CHANGED: table row, forecast instruction bullet, one sample question
README.md                      # CHANGED: Demand forecast section (Prediction intervals, Registration choice,
                               #   MLflow paragraph), dashboard row, Genie paragraph (ten sample questions)
tests/test_forecast.py         # CHANGED: characterisation test first, then quantile/ordering/coverage tests
tests/conftest.py              # CHANGED (small): session fixture with the backtest split and the three fixture models
```

Not changed: `databricks.yml` (same notebook and job task), `.github/workflows/ci.yml`, `pyproject.toml`, `requirements-test.txt`, `src/00_setup.sql`, `src/02_metric_view.sql`, the pipeline SQL, the Odoo code and `forecast_accuracy` (out of scope).

**Structure Decision**: Keep the existing flat layout. Model and metric logic goes in `forecast_lib.py` so it is testable without the platform (FR-013). Tracking, registry and table writes stay in the notebook, as today. Forecast tests stay in `tests/test_forecast.py` next to the existing ones.

## Implementation outline (for `/speckit-tasks`)

Each step is testable:

1. **Characterisation first.** Add the session fixture (backtest split plus the point model on fixtures) and the test that pins the point model's fixture predictions and the `DEFAULT_PARAMS` literal. It must pass on the unchanged library (R8).
2. **Library.**
   - Shared builder; `train_quantile_model`; constants.
   - `order_intervals`, `interval_coverage`, `coverage_warning`, each with the tests in the quickstart §2 map.
   - The characterisation test still passes. Measure `--durations=5` against the 10 s budget.
3. **Notebook: backtest.** Train p10 and p90 on `train`, run `order_intervals` on the test predictions, compute and log the metrics and params from [mlflow-tracking.md](./contracts/mlflow-tracking.md), print the warning and the R11 width numbers. Existing metrics and `forecast_accuracy` are unchanged.
4. **Notebook: final and registry.** Train the three models, log the three artifacts in one run, register, tag, move the aliases last (R4, R13), and log the crossed-row metrics.
5. **Notebook: scoring.** Apply `order_intervals` to the future rows, add the version and run-id columns, write the table in the column order of [gold-demand-forecast.md](./contracts/gold-demand-forecast.md), and set the new comment. Update the notebook's markdown intro (steps 2–4).
6. **Dashboard and Genie.** Dataset 5 SQL and header comment ([consumers.md](./contracts/consumers.md)); `sqlfluff lint src`. Genie table row, instruction bullet and sample question.
7. **README.** Prediction intervals and Registration choice paragraphs, MLflow paragraph, dashboard row, Genie paragraph. The coverage value is filled in after step 8.
8. **Manual Databricks verification (required task, operator, outside CI).** Quickstart §3 V1–V8, with evidence in `verification/databricks-run.md`. If V1 misses the band, run the R12 procedure. Until every check is PASS, report F4 as "offline-verified, Databricks verification pending".

Requirement → design trace:

| Requirements | Where |
|---|---|
| FR-001–FR-003 | R1; [forecast-lib.md](./contracts/forecast-lib.md); characterisation test |
| FR-004–FR-006 | R2, R3; `order_intervals`; [data-model.md §2](./data-model.md) |
| FR-007, FR-008 | R5; [gold-demand-forecast.md](./contracts/gold-demand-forecast.md) |
| FR-009–FR-013 | R6; [mlflow-tracking.md](./contracts/mlflow-tracking.md); quickstart §2 |
| FR-014–FR-017 | R4, R13; [mlflow-tracking.md](./contracts/mlflow-tracking.md); V6, V8 |
| FR-018–FR-021 | R7, R10; [consumers.md](./contracts/consumers.md); V5, V7 |
| FR-022, FR-023 | [consumers.md](./contracts/consumers.md) README section; R8; quickstart §1–§2 |
| SC-001 | V1; R12 if missed |
| SC-002 | `order_intervals` tests; V2 |
| SC-003 | characterisation test; V4 |
| SC-004, SC-005 | V2, V5, V7 |
| SC-006 | quickstart §1 (`--durations=5`) |
| SC-007 | README Registration choice paragraph |

Specify-review warnings → resolution:

| Warning | Resolution |
|---|---|
| 1. Platform names in the spec (leakage) | R9: the spec is left unchanged (out of scope for this step); the plan uses platform names; optional spec rewording noted for the operator |
| 2. "Widget description" with no dashboard file | R10: the dataset header `Widget:` and `Note:` lines in `03_dashboard_queries.sql` are the description; the widget band is a manual step (V5); no task points at a dashboard file before F8 |
| 3. US1-3 width versus variability could be flaky | R11: no strict unit test; two logged demo-data numbers checked by hand in V3 |
| 4. 75–85% coverage and calibration | R12: calibration out of scope; only `QUANTILE_PARAMS` tuning on an inner split; escalate if still missed; FR-002 and FR-004 preserved |
| 5. Version traceability versus the single `model_version` | R4 + R5: three registered models; `model_version` kept as the point version, plus `model_version_p10`, `model_version_p90` and `model_set_run_id`; dataset 6 and Genie do not read version columns |

## Complexity Tracking

No constitution violations to justify (see Constitution Check).
