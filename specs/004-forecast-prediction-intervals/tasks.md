---

description: "Task list for F4 forecast prediction intervals"
---

# Tasks: Forecast prediction intervals

**Input**: Design documents from `specs/004-forecast-prediction-intervals/` (plan.md, spec.md, research.md R1–R13, data-model.md, contracts/, quickstart.md, reviews/plan-review.md)

**Prerequisites**: plan.md (required), spec.md (required), research.md, data-model.md, contracts/forecast-lib.md, contracts/gold-demand-forecast.md, contracts/mlflow-tracking.md, contracts/consumers.md, quickstart.md

**Tests**: Requested. FR-023 lists the required unit tests and quickstart §2 maps them to scenarios. The characterisation test (T004) is written and passes on the unchanged library before any library edit. The other new tests are written before the code they cover and fail until it exists.

**Organization**: Tasks are grouped by user story (spec.md US1–US4) so each story can be built and checked on its own. Branch: `nsandrin-clean` (no new branch). Commits, pushes and PRs are the operator's decision and no task requires one. `.specify/memory/constitution.md` is an unfilled template and is treated as unapproved, so no task derives gates from it.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: User story from spec.md (US1, US2, US3, US4)
- **[Operator]** in a description: a manual step on Databricks, outside CI, done by the operator (quickstart §3)

## Path Conventions

Single project, flat layout (plan.md Structure Decision): `src/`, `tests/`, `genie/`, `README.md` at the repository root. Evidence goes under `specs/004-forecast-prediction-intervals/`.

## Plan-review warnings addressed by tasks

| Warning (reviews/plan-review.md) | Task(s) |
|---|---|
| 1. Characterisation test "committed" before the library change | T003–T004 come first and only need to pass on the unchanged `src/forecast_lib.py`; no commit is required |
| 2. Byte-identical `forecast_units` needs NumPy rounding | T011 (test against `np.round(point, 1)` on fixture predictions), T014 (`order_intervals` uses `np.round` on the float array) |
| 3. R11 measures width against backtest error, not demand variability | T024 (notebook labels), T036 (V3 wording), T029 (README wording) |
| 4. Interrupted alias moves leave a mixed `champion` set | T016 (notebook markdown recovery note), T029 (README recovery note), T040 (V8 also checks the recovery path) |
| 5. SC-001 can only be confirmed on Databricks | T033–T041 (manual V1–V8), T042 (R12 if V1 misses), T043 (README coverage fill-in), T044 (status wording) |

---

## Phase 1: Setup (baselines before any change)

**Purpose**: Record the baselines that SC-003, SC-006 and V4 compare against, before anything is edited.

- [X] T001 Run the offline checks of quickstart.md §1 on the unchanged tree (`python -m pytest -q --durations=5 --cov`, `ruff check .`, `sqlfluff lint src`) and record the pass/fail result, total suite time and the five slowest tests under a "Baseline" heading in `specs/004-forecast-prediction-intervals/implementation-report.md` (create the file)
- [ ] T002 [P] [Operator] Before any F4 code reaches the workspace, run the unchanged `src/04_demand_forecast.py` on Databricks, record the baseline backtest metrics (`wape`, `bias`, `naive_wape`, `naive_bias`, `weekly_wape`, `promo_days_wape`, `promo_days_naive_wape`), the current dataset 5 output for actual weeks and the dataset 6 row count, and run `CREATE TABLE workspace.retail_demo.gold_demand_forecast_f4_baseline AS SELECT * FROM workspace.retail_demo.gold_demand_forecast`; write the values under "Baseline" in `specs/004-forecast-prediction-intervals/verification/databricks-run.md` (create the file)

---

## Phase 2: Foundational (point model pinned, shared builder)

**Purpose**: Pin the point model before the library changes (FR-002, SC-003; research R8 item 1), then add the shared builder and constants every story uses.

**⚠️ CRITICAL**: T003–T004 must pass on the unchanged `src/forecast_lib.py` before T005 edits it.

- [X] T003 Add session-scoped fixtures to `tests/conftest.py`: `backtest_split` (returns `f.split_backtest(features)` as `(train, test, cutoff)`) and `point_model` (returns `f.train_model(train)` fitted once on that split's train rows); do not change the existing `fixture_tables`, `panel` and `features` fixtures
- [X] T004 Add the characterisation test `test_point_model_unchanged` to `tests/test_forecast.py`: predictions of `point_model` on `model_input(test)` match recorded literals for sum, min, max and the first 5 values with `pytest.approx(rel=1e-9)`, and `f.DEFAULT_PARAMS` equals its current literal (`loss="poisson", learning_rate=0.08, max_iter=400, max_leaf_nodes=63, min_samples_leaf=40, l2_regularization=1.0, random_state=42`); obtain the literals by running the test on the unchanged library and confirm it passes before T005 (plan-review warning 1: written and passing first; no commit needed)
- [X] T005 Refactor `src/forecast_lib.py`: extract a private builder (for example `_build_pipeline(params)`) that creates the `ColumnTransformer` + `HistGradientBoostingRegressor` pipeline, and make `train_model(train, **params)` use it with `{**DEFAULT_PARAMS, **params}`; signature, defaults, docstring meaning and output unchanged (research R1; contracts/forecast-lib.md `train_model`); re-run T004 and confirm it still passes
- [X] T006 Add constants `QUANTILE_LOW = 0.1`, `QUANTILE_HIGH = 0.9`, `COVERAGE_TARGET = (0.75, 0.85)` and `QUANTILE_PARAMS = {**DEFAULT_PARAMS, "loss": "quantile"}` to `src/forecast_lib.py` next to `DEFAULT_PARAMS` (contracts/forecast-lib.md Constants; `data-model.md` §1 Quantile model set rules: `QUANTILE_PARAMS` never holds the quantile level); `DEFAULT_PARAMS` is not edited

**Checkpoint**: Characterisation test passes on the refactored library. User story work can start.

---

## Phase 3: User Story 1 - Low and high estimate on every forecast row (Priority: P1) 🎯 MVP

**Goal**: Every published row of `gold_demand_forecast` carries `forecast_p10 ≤ forecast_units ≤ forecast_p90`, all ≥ 0 and rounded to one decimal, with the three model versions and the run id, and `forecast_units` unchanged.

**Independent Test**: Offline, the fixture end-to-end test (T012) shows every ordered fixture row satisfies 0 ≤ p10 ≤ point ≤ p90 with one decimal. On Databricks, the V2 query (T034) returns 0 violations, 0 NULLs, one run id and one value per version column on 13,440 rows.

### Tests for User Story 1 ⚠️

> Write these first; T009–T012 fail until T013–T014 exist. T004 must keep passing.

- [X] T007 [US1] Extend `tests/conftest.py` with a session-scoped fixture `quantile_models` returning `{"p10": f.train_quantile_model(train, f.QUANTILE_LOW), "p90": f.train_quantile_model(train, f.QUANTILE_HIGH)}` on the `backtest_split` train rows (research R8: the three fixture models are trained once per session)
- [X] T008 [US1] Add quantile-model tests to `tests/test_forecast.py`: at 0.1 and 0.9 the models return one finite prediction per test row; two fits with the same input give identical predictions (FR-003); `train_quantile_model(train, 0)` and `train_quantile_model(train, 1)` raise `ValueError`; the fitted regressor's `loss` is `"quantile"` and `quantile` equals the requested level (FR-001; contracts/forecast-lib.md `train_quantile_model`)
- [X] T009 [US1] Add `order_intervals` crossing and negative-input tests to `tests/test_forecast.py`: hand-made rows with low > point, high < point, negative low and negative high; result is ordered and ≥ 0, `forecast_units` is unchanged apart from rounding, the crossed count equals the number of crossing rows, floor-only rows (negative low, no crossing) are not counted, and unequal input lengths raise `ValueError` (US1-1, US1-2, FR-004, FR-006; research R2, R3; `data-model.md` §2 Interval values.crossed count)
- [X] T010 [US1] Add `order_intervals` rounding-edge tests to `tests/test_forecast.py`: inputs 0.04 / 0.05 / 0.06 and low 2.26 with point 2.25; ordered after rounding, equal values allowed, every value has at most one decimal; returned columns are `forecast_p10`, `forecast_units`, `forecast_p90` and keep the index of a Series `point` (US1-4, FR-005; `data-model.md` §2 Interval values.forecast_p10, Interval values.forecast_p90)
- [X] T011 [US1] Add the US1-5 test to `tests/test_forecast.py`: on the fixture predictions of `point_model` (not only hand-made values), `order_intervals(p10_pred, point_pred, p90_pred)[0]["forecast_units"]` equals `np.round(point_pred, 1)` element for element with exact equality, which is what `src/04_demand_forecast.py` writes today with `.round(1)` (plan-review warning 2; `data-model.md` §2 Interval values.forecast_units)
- [X] T012 [US1] Add the fixture end-to-end test to `tests/test_forecast.py`: predict the test rows with `point_model` and `quantile_models`, run `order_intervals`, and assert 0 ≤ p10 ≤ point ≤ p90 on every row with one decimal (spec US1 Independent Test; quickstart §2 last row)

### Implementation for User Story 1

- [X] T013 [US1] Implement `train_quantile_model(train, quantile, **params) -> Pipeline` in `src/forecast_lib.py` using the T005 builder with `{**QUANTILE_PARAMS, **params, "quantile": quantile}`, `model_input(train)` and `train[TARGET]`; raise `ValueError` unless 0 < quantile < 1 (research R1; contracts/forecast-lib.md; `data-model.md` §1 Quantile model set: low and high members)
- [X] T014 [US1] Implement `order_intervals(low, point, high, decimals=1) -> tuple[pd.DataFrame, int]` in `src/forecast_lib.py`: convert inputs to float NumPy arrays, raise `ValueError` on unequal lengths, floor at 0, count crossed rows on the floored values before rounding, clip `low = min(low, point)` and `high = max(high, point)`, then round all three with `np.round(arr, decimals)` (round half to even, the same as pandas `.round(1)` today; never `decimal` or Python `round` per element); return the DataFrame with the index of `point` when it is a Series (research R2, R3; contracts/forecast-lib.md `order_intervals`; `data-model.md` §2 Interval values.forecast_p10, Interval values.forecast_units, Interval values.forecast_p90, Interval values.crossed count; plan-review warning 2)
- [X] T015 [US1] Run `python -m pytest tests/test_forecast.py -q --durations=5`; all tests including T004 pass; if the new tests add more than 10 s over the T001 baseline, pass `max_iter=50` in the `quantile_models` fixture in `tests/conftest.py` only (never in the characterisation test) and record the timings in `specs/004-forecast-prediction-intervals/implementation-report.md` (research R8)
- [X] T016 [US1] Change section 3 of `src/04_demand_forecast.py` (final run): import `QUANTILE_LOW`, `QUANTILE_HIGH`, `QUANTILE_PARAMS`, `train_quantile_model` and `order_intervals`; train the point, p10 and p90 models on `known`; in the one `final` run log the three with `mlflow.sklearn.log_model` (artifact names `model`, `model_p10`, `model_p90`, each with its own `infer_signature` on the same 1,000-row sample, the same `input_example` and `serialization_format="cloudpickle"`) registered as `MODEL_NAME`, `f"{MODEL_NAME}_p10"` and `f"{MODEL_NAME}_p90"`; log the quantile params of contracts/mlflow-tracking.md (`quantile_low`, `quantile_high`, `coverage_target_min`, `coverage_target_max`, `quantile_model_<key>` per `QUANTILE_PARAMS` entry); after all three are registered set the version tags `model_set_run_id=<run id>` and `model_role=point|p10|p90`, and only then move the three `champion` aliases; add a markdown note in that section that if the run stops between alias moves, the operator re-runs the notebook or points each `champion` alias back to the version whose `model_set_run_id` tag equals the table's `model_set_run_id` (research R4, R13; FR-014–FR-017; `data-model.md` §1 Quantile model set lifecycle; plan-review warning 4)
- [X] T017 [US1] Change section 4 of `src/04_demand_forecast.py` (scoring): predict `future` with the three in-memory models, apply `order_intervals`, log `interval_crossed_rows_forecast` and `interval_crossed_rows_forecast_share` to the `final` run (reopen it by run id or compute before the run closes), add `model_version`, `model_version_p10`, `model_version_p90` and `model_set_run_id`, select columns in the order of contracts/gold-demand-forecast.md, write with the existing overwrite options, and set the table comment from that contract (three columns, their meaning, the warning about sums, the three versions and the run id) (FR-006–FR-008, FR-016; `data-model.md` §3 Forecast row.forecast_p10, Forecast row.forecast_p90, Forecast row.model_version_p10, Forecast row.model_version_p90, Forecast row.model_set_run_id; `forecast_units` and `model_version` unchanged)
- [X] T018 [US1] Update the markdown intro of `src/04_demand_forecast.py` (steps 2–4) to describe the three models, the clip rule and the new table columns (plan Implementation outline step 5)
- [X] T019 [US1] Run `ruff check .` and confirm no new findings in `src/forecast_lib.py`, `src/04_demand_forecast.py`, `tests/conftest.py` and `tests/test_forecast.py`, with no new per-file ignore in `pyproject.toml`

**Checkpoint**: Offline, US1 is complete and tested. The published table needs the Databricks run (T034).

---

## Phase 4: User Story 2 - Proof that the range is honest (Priority: P1)

**Goal**: The backtest computes and logs interval coverage, the shares below and above, promo-day coverage and crossed rows on the ordered and rounded values, warns without failing outside 75–85%, and prints the R11 width-versus-error numbers.

**Independent Test**: Offline, `interval_coverage` on 10 hand-made actuals returns 0.9 with the boundary value inside, and `coverage_warning` returns text at 0.74 and 0.86 and `None` at 0.75 and 0.85. On Databricks, V1 (T033) reads the logged metrics.

**Depends on**: US1 T013–T014 (`train_quantile_model`, `order_intervals`).

### Tests for User Story 2 ⚠️

- [X] T020 [US2] Add `interval_coverage` tests to `tests/test_forecast.py`: 10 actuals with 8 strictly inside, 1 on a boundary and 1 outside give `coverage == 0.9`; an actual of 0 with a low of 0 counts inside; `coverage + share_below + share_above == 1`; empty input and unequal lengths raise `ValueError` (US2-3, FR-009; research R6; `data-model.md` §4 Backtest interval metrics.interval_coverage, Backtest interval metrics.interval_share_below_p10, Backtest interval metrics.interval_share_above_p90)
- [X] T021 [US2] Add `coverage_warning` tests to `tests/test_forecast.py`: 0.74 and 0.86 return text containing the value as a percentage with one decimal and the 75–85% band; 0.75 and 0.85 return `None` (US2-4, FR-012; contracts/forecast-lib.md `coverage_warning`)

### Implementation for User Story 2

- [X] T022 [US2] Implement `interval_coverage(actual, low, high) -> dict[str, float]` in `src/forecast_lib.py` (inclusive boundaries, keys `coverage`, `share_below`, `share_above`, unweighted per row, `ValueError` on empty or unequal input) (research R6; contracts/forecast-lib.md)
- [X] T023 [US2] Implement `coverage_warning(coverage, target=COVERAGE_TARGET) -> str | None` in `src/forecast_lib.py` (research R6; contracts/forecast-lib.md); run `python -m pytest tests/test_forecast.py -q` and confirm T020–T021 pass and T004 still passes
- [X] T024 [US2] Change section 2 of `src/04_demand_forecast.py` (backtest): train p10 and p90 on `train` with `train_quantile_model` before `forecast_accuracy` is written; keep `test["forecast"]` as the raw point prediction so `wape`, `bias`, `weekly_wape`, `promo_days_wape` and `accuracy_table` are unchanged (SC-003); run `order_intervals` on the test predictions into separate columns; log `interval_coverage`, `interval_share_below_p10`, `interval_share_above_p90`, `promo_days_interval_coverage` (rows with `discount_pct > 0`), `interval_crossed_rows_backtest` and `interval_crossed_rows_backtest_share`, and the quantile params of contracts/mlflow-tracking.md; if `coverage_warning` returns text, print `WARNING: <text>`, call `warnings.warn(<text>)` and set run tag `coverage_in_target=false` (else `true`) without failing; compute and log `interval_width_wape_spearman` and `interval_width_ratio_top_vs_bottom_decile` per research R11 from per-pair relative width and the pair `wape` in `accuracy`, and print them labelled as "relative width vs backtest error (WAPE)", not as demand variability (FR-009–FR-012; `data-model.md` §4 Backtest interval metrics.promo_days_interval_coverage, Backtest interval metrics.interval_crossed_rows_backtest, Backtest interval metrics.interval_width_wape_spearman, Backtest interval metrics.interval_width_ratio_top_vs_bottom_decile; plan-review warning 3)
- [X] T025 [US2] Run `ruff check .` and `python -m pytest tests/test_forecast.py -q --durations=5`; record the timings in `specs/004-forecast-prediction-intervals/implementation-report.md`

**Checkpoint**: US1 and US2 are complete offline. SC-001 still needs V1 (T033).

---

## Phase 5: User Story 3 - Range shown as a band on the dashboard (Priority: P2)

**Goal**: Dataset 5 returns `units_p10` and `units_p90` on forecast weeks (NULL on actual weeks) and says the band is a sum of daily estimates.

**Independent Test**: `sqlfluff lint src` passes, and on Databricks (V5, T037) dataset 5 returns `units_p10 ≤ units ≤ units_p90` on forecast rows, NULL bands on actual rows and actual rows equal to the baseline.

**Depends on**: US1 table columns (T017) for the Databricks check only; the SQL edit itself can be done in parallel with US1/US2.

- [X] T026 [P] [US3] Change dataset 5 `actual_and_forecast_weekly` in `src/03_dashboard_queries.sql`: replace the header `Widget:` line and add the `Note:` lines exactly as in contracts/consumers.md; add `CAST(NULL AS DOUBLE) AS units_p10, CAST(NULL AS DOUBLE) AS units_p90` to the actual branch and `SUM(forecast_p10) AS units_p10, SUM(forecast_p90) AS units_p90` to the forecast branch; keep the actual filter, `units` values and `ORDER BY week, category, series`; leave dataset 6 untouched (FR-018–FR-020; research R7, R10; `data-model.md` §5 Dashboard band.units_p10, Dashboard band.units_p90)
- [X] T027 [US3] Run `sqlfluff lint src` and fix any LT01/LT02 finding in the new lines of `src/03_dashboard_queries.sql` without adding ignores

**Checkpoint**: Dataset 5 SQL ready; the widget band is built by hand in V5 (T037).

---

## Phase 6: User Story 4 - Genie answers questions about the range (Priority: P3)

**Goal**: The Genie setup document describes the two columns, how to read them, the warning about sums and one new sample question.

**Independent Test**: Review `genie/genie_space_setup.md` against contracts/consumers.md Genie items 1–3; V7 (T039) checks the live space.

- [X] T028 [P] [US4] Change `genie/genie_space_setup.md`: replace the `gold_demand_forecast` table row text, replace the forecast bullet in the general instructions with the block from contracts/consumers.md (keep the `forecast_accuracy` sentence), and add the sample question "What is the likely range of daily demand for Cola 2.25L at Cordoba Shopping next week, and what is the worst case?" so there are ten; existing questions unchanged (FR-021; US4-1, US4-2)

**Checkpoint**: All four stories are complete offline.

---

## Phase 7: Polish, documentation and verification

**Purpose**: README, full offline checks, the required manual Databricks verification V1–V8, and the README coverage fill-in that depends on it.

### Documentation

- [X] T029 Update `README.md`, keeping the uncommitted edits already in the file: dashboard table row "Actual vs. forecast" adds "with the 10–90% range as a band on forecast weeks"; the Genie paragraph says "ten sample questions" and mentions the low and high estimates; the Demand forecast section gains a **Prediction intervals** paragraph (two quantile models, the clip rule, the coverage definition, and the line "Latest demo coverage: pending Databricks verification" as the placeholder T043 replaces; any width figure is described as width versus backtest error) and a **Registration choice** paragraph (three models, their names, `champion` aliases, `model_set_run_id` tag, the reason from contracts/mlflow-tracking.md, and the recovery note for an interrupted alias move); the "MLflow and Unity Catalog" paragraph names the two extra models and the new table columns (FR-014, FR-022, SC-007; contracts/consumers.md README; plan-review warnings 3 and 4)

### Offline verification

- [X] T030 Run the full quickstart.md §1 checks (`python -m pytest -q --durations=5 --cov`, `ruff check .`, `sqlfluff lint src`); confirm all pass, the coverage gate scope is unchanged, the new forecast tests add at most 10 s over T001, and `pyproject.toml`, `requirements-test.txt`, `.github/workflows/ci.yml` and `databricks.yml` are unchanged by F4; record results in `specs/004-forecast-prediction-intervals/implementation-report.md` (SC-006)
- [X] T031 Check each row of the quickstart.md §2 scenario → test map against `tests/test_forecast.py` and list the test name per row in `specs/004-forecast-prediction-intervals/implementation-report.md` (FR-023)
- [X] T032 Record in `specs/004-forecast-prediction-intervals/implementation-report.md` the F4 status "offline-verified, Databricks verification pending" and the list of V1–V8 still open

### Manual Databricks verification (required; operator; outside CI; quickstart §3)

> All evidence (metric values, query outputs, screenshots or links) goes in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`, one section per check with PASS/FAIL. Depends on T002 (baseline) and on T016–T018, T024, T026, T028 being deployed to the workspace.

- [ ] T033 [Operator] Run the changed `src/04_demand_forecast.py` on Databricks and record V1: `interval_coverage` in 0.75–0.85 (SC-001), the shares below and above, `promo_days_interval_coverage`, the crossed-row metrics, the quantile params and `coverage_in_target=true`; if coverage is outside the band, stop and do T042 before T034–T041, in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`
- [ ] T034 [Operator] Run the V2 SQL query from quickstart.md §3 and record: 13,440 rows, 0 order violations, 0 NULLs, 1 distinct value for `model_set_run_id`, `model_version`, `model_version_p10` and `model_version_p90` (SC-002, FR-008, FR-016), in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`
- [ ] T035 [Operator] Record V4: backtest `wape`, `bias`, `weekly_wape` and `promo_days_wape` equal the T002 baseline, and `forecast_units` equals `gold_demand_forecast_f4_baseline` on all rows (join on `sale_date, store_id, product_id`, 0 differences); then `DROP TABLE workspace.retail_demo.gold_demand_forecast_f4_baseline` (SC-003, FR-002), in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`
- [ ] T036 [Operator] Record V3 as "relative interval width versus backtest error (WAPE)", a proxy for US1-3 and not a direct measure of day-to-day demand variability: PASS when `interval_width_wape_spearman > 0` and `interval_width_ratio_top_vs_bottom_decile > 1` (research R11; plan-review warning 3), in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`
- [ ] T037 [Operator] Record V5: dataset 5 returns `units_p10 ≤ units ≤ units_p90` on forecast rows, NULL bands on actual rows and actual rows equal to the T002 baseline; build the band (or two thin lines, record which) on the "Actual vs. forecast" widget by hand and paste the dataset 5 `Note:` text into the widget description; dataset 6 still returns 20 rows (US3, FR-018–FR-020, R10), in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`
- [ ] T038 [Operator] Record V6: the three registered models each have `@champion`, their `model_set_run_id` tags are equal and match the table, `model_role` tags are `point`, `p10`, `p90`, and `models:/workspace.retail_demo.demand_forecast@champion` loads and predicts as before (FR-014–FR-016), in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`
- [ ] T039 [Operator] Update the live Genie space from `genie/genie_space_setup.md` and record V7: the new sample question answers with p10 and p90 and the "about 8 in 10" wording, and the nine existing sample questions still return results (US4, FR-021, SC-005), in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`
- [ ] T040 [Operator] (Optional but recommended) Record V8 in a scratch schema: make the p90 registration fail (for example an invalid model name); the notebook stops, `gold_demand_forecast` and the three `champion` aliases are unchanged (FR-017); also confirm the recovery note from T016 works by pointing one alias at a different version, seeing the `model_set_run_id` tags differ, and restoring it per the note, in `specs/004-forecast-prediction-intervals/verification/databricks-run.md`
- [ ] T041 [Operator] Summarise V1–V8 as a PASS/FAIL table at the top of `specs/004-forecast-prediction-intervals/verification/databricks-run.md`, noting whether V8 was run

### Conditional: coverage miss (research R12)

- [ ] T042 [Operator] Only if V1 (T033) is outside 0.75–0.85: on an inner split (train on the backtest training rows up to their last 28 days, measure on those 28 days) try `min_samples_leaf` ∈ {40, 100, 200} × `learning_rate` ∈ {0.08, 0.05} × `max_iter` ∈ {400, 200} for the quantile models only; record the trial table in `specs/004-forecast-prediction-intervals/implementation-report.md`; if a setting reaches the band, fix it in `QUANTILE_PARAMS` in `src/forecast_lib.py` (never `DEFAULT_PARAMS`, no calibration step), re-run T015 and T030, and repeat T033–T041; if none does, stop and escalate to the operator that the SC-001 criterion or a calibration decision must change (FR-002, FR-004)

### README coverage fill-in and closure

- [ ] T043 After T033 is PASS, replace the "pending Databricks verification" placeholder in the Prediction intervals paragraph of `README.md` with the measured `interval_coverage`, `interval_share_below_p10`, `interval_share_above_p90` and `promo_days_interval_coverage` from `specs/004-forecast-prediction-intervals/verification/databricks-run.md`, and add the Databricks run to the README "Tested so far" paragraph (FR-022)
- [ ] T044 Update the F4 status in `specs/004-forecast-prediction-intervals/implementation-report.md`: "done" only when every required check V1–V7 in T041 is PASS and T043 is complete; otherwise keep "offline-verified, Databricks verification pending" and list the open checks

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: T001 first. T002 can run any time before F4 code is deployed to the workspace, in parallel with offline work.
- **Foundational (Phase 2)**: T003 → T004 (passes on unchanged library) → T005 → T006. Blocks all stories.
- **US1 (Phase 3)**: after Phase 2. Tests T007–T012 → library T013–T014 → T015 → notebook T016 → T017 → T018 → T019.
- **US2 (Phase 4)**: after T013–T014. T020–T021 → T022–T023 → T024 (same notebook file as T016–T018, so not in parallel with them) → T025.
- **US3 (Phase 5)**: T026–T027 can start after Phase 2 (different file); its Databricks check needs T017.
- **US4 (Phase 6)**: T028 can start after Phase 2 (different file).
- **Polish (Phase 7)**: T029 after the design is final (any time after T024). T030–T032 after all stories. T033–T041 after T002 and deployment of all code. T042 only if T033 misses. T043 after T033 PASS. T044 last.

### User Story Dependencies

- **US1 (P1)**: depends only on Phase 2.
- **US2 (P1)**: uses `train_quantile_model` and `order_intervals` from US1; coverage functions are testable on their own.
- **US3 (P2)**: SQL is independent; its data needs the US1 table columns.
- **US4 (P3)**: document is independent; the live check needs US1 and US2.

### Within Each User Story

- Tests are written first and fail before the code exists (except T004, which passes on the unchanged library by design).
- Library before notebook; notebook sections in file order (backtest, final, scoring) when edited by one person.
- `src/04_demand_forecast.py`, `src/forecast_lib.py`, `tests/test_forecast.py` and `tests/conftest.py` are each shared by several tasks, so tasks on the same file run one after another.

### Parallel Opportunities

- T002 (operator baseline) in parallel with all offline work.
- T026 (dashboard SQL) and T028 (Genie doc) in parallel with each other and with US1/US2 library and notebook work.
- T029 (README) in parallel with T030–T031 once code is final.
- T034–T040 are independent reads once T033 has run and passed.

---

## Parallel Example: User Story 1

```text
# While US1 library and tests are in progress (single files, sequential):
Task: "T013 Implement train_quantile_model in src/forecast_lib.py"
# these other-file tasks can run alongside:
Task: "T026 [US3] Change dataset 5 in src/03_dashboard_queries.sql"
Task: "T028 [US4] Change genie/genie_space_setup.md"
Task: "T002 [Operator] Databricks baseline run"
```

## Parallel Example: Manual verification

```text
# After T033 (V1) is PASS:
Task: "T034 V2 table invariants"
Task: "T036 V3 width vs backtest error"
Task: "T037 V5 dashboard"
Task: "T038 V6 registry"
Task: "T039 V7 Genie"
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. Phase 1 baselines (T001, and T002 before deployment).
2. Phase 2: characterisation test passing on the unchanged library, then the shared builder.
3. Phase 3: quantile models, `order_intervals`, notebook final and scoring.
4. **Stop and validate** offline (T015, T019); on Databricks, V2 and V4 prove the published rows and the unchanged point forecast.

### Incremental Delivery

1. US1 → rows carry the range (MVP).
2. US2 → backtest coverage proves the range (the acceptance criterion, SC-001 via V1).
3. US3 → dashboard band.
4. US4 → Genie instructions.
5. Polish → README, offline checks, manual V1–V8, README coverage value, status.

F4 is reported as "offline-verified, Databricks verification pending" until T041 shows V1–V7 PASS and T043 is done.

---

## Notes

- [P] tasks = different files, no dependency on an incomplete task.
- No task edits `DEFAULT_PARAMS`, dataset 6, `forecast_accuracy`, `databricks.yml`, CI, `pyproject.toml` or the requirements files.
- No task creates a branch or requires a commit, push or PR; those are the operator's decision.
- `README.md` already has uncommitted edits; T029 and T043 add to them and must not revert them.
- F1–F3 specs, their evidence and `reviews/` files are not modified by any task.
