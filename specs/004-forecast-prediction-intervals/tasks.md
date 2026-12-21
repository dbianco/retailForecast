---

description: "Task list for F4 forecast prediction intervals"
---

# Tasks: Forecast Prediction Intervals

**Input**: Design documents from `/specs/004-forecast-prediction-intervals/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/forecast-table.md, contracts/model-registry.md, quickstart.md

**Tests**: Included. plan.md and quickstart.md call for `tests/test_forecast_intervals.py` (pure pandas, no network). The notebook and SQL only run in a workspace; they are validated by the quickstart.

**Organization**: Grouped by user story. Source code, comments and test names in English.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (US1..US5)

## Phase 1: Setup

**Purpose**: Confirm the baseline before changing anything

- [X] T001 Run `ruff check .`, `sqlfluff lint src` and `pytest --cov --cov-fail-under=80` on the branch and record that the baseline is green (nothing to edit; fix the environment per `CONTRIBUTING.md` if not)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Library primitives that every story uses

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T002 Extend `train_model` in `src/forecast_lib.py` to accept `loss` and `quantile` options (default stays Poisson with `DEFAULT_PARAMS`, so the point model is unchanged); a quantile model uses `loss="quantile"`, the given `quantile`, same features, encoder and other params, and no Poisson-only setting (plan decision 1)
- [X] T003 Add `enforce_interval(forecast, p10, p90)` to `src/forecast_lib.py`: round all three to one decimal, then `p10 = min(max(p10, 0), forecast)` and `p90 = max(p90, forecast)`; the point forecast is never modified (plan decision 2, data-model.md `gold_demand_forecast.forecast_p10` and `gold_demand_forecast.forecast_p90`)
- [X] T004 Add `interval_coverage(actual, p10, p90)` to `src/forecast_lib.py`: share of rows with `p10 <= actual <= p90`, bounds inclusive, NaN for empty input (FR-005)

**Checkpoint**: Library primitives ready

---

## Phase 3: User Story 1 - Every forecast row carries a low and a high estimate (Priority: P1) 🎯 MVP

**Goal**: Every forecast row has `forecast_p10`, `forecast_units`, `forecast_p90` with `0 <= p10 <= expected <= p90`.

**Independent Test**: Run `src/04_demand_forecast.py`, then the ordering query in quickstart.md step 3 returns 0.

### Tests for User Story 1

- [X] T005 [P] [US1] Create `tests/test_forecast_intervals.py` with tests for `enforce_interval`: ordering holds on crossed inputs (low above expected, high below expected), low never negative, point forecast unchanged, one-decimal rounding keeps the inequality exact, zero-width interval on a sparse series is valid
- [X] T006 [P] [US1] In `tests/test_forecast_intervals.py` add a test that quantile models trained with `train_model(..., loss="quantile", quantile=q)` on a small synthetic panel give a wider p10-p90 range for the more volatile series at comparable volume (US1 scenario 3, FR-002)

### Implementation for User Story 1

- [X] T007 [US1] In `src/04_demand_forecast.py` section 3, train the p10 and p90 models on all history with `train_model` and log them as sklearn models registered as `demand_forecast_p10` and `demand_forecast_p90` (names per contracts/model-registry.md); do not set aliases yet
- [X] T008 [US1] In `src/04_demand_forecast.py` section 4, score the future frame with both quantile models, apply `enforce_interval`, and add `forecast_p10` and `forecast_p90` to the `forecast` frame written to `gold_demand_forecast` and `gold_demand_forecast_history` (columns per data-model.md; existing columns and `mergeSchema`/`overwriteSchema` behaviour unchanged; old history rows keep NULL bounds)
- [X] T009 [US1] Update the markdown header cells of `src/04_demand_forecast.py` (steps 3 and 4) to say three models are trained and the two new columns are written

**Checkpoint**: US1 works; the forecast table carries valid ranges

---

## Phase 4: User Story 3 - Range checked against history (Priority: P2)

**Goal**: Backtest coverage is measured and recorded; target 75% to 85%.

**Independent Test**: The `backtest` MLflow run has `interval_coverage` and `interval_width_mean`; `forecast_accuracy` has the two new columns.

(Story 3 comes before Story 2 because the dashboard band is only meaningful once coverage is verified, and both only depend on US1.)

### Tests for User Story 3

- [X] T010 [P] [US3] In `tests/test_forecast_intervals.py` add tests for `interval_coverage` (inclusive bounds, all inside = 1, all outside = 0, empty input) and for the per-pair `interval_coverage` and `mean_interval_width` columns of `accuracy_table`
- [X] T011 [P] [US3] In `tests/test_forecast_metrics.py` confirm (add an assertion if missing) that `accuracy_table` called without interval columns still returns its existing columns unchanged (FR-011)

### Implementation for User Story 3

- [X] T012 [US3] Extend `accuracy_table` in `src/forecast_lib.py` to add `interval_coverage` and `mean_interval_width` per store and product when `p10`/`p90` prediction columns are given (data-model.md `forecast_accuracy.interval_coverage`, `forecast_accuracy.mean_interval_width`); existing columns and behaviour stay as is when they are absent
- [X] T013 [US3] In `src/04_demand_forecast.py` section 2 (backtest), train the p10 and p90 models on the train split, predict the test split, apply `enforce_interval`, compute `interval_coverage` and `interval_width_mean`, add them to the metrics logged with `mlflow.log_metrics`, log param `quantiles="0.1,0.9"`, and pass the bounds into `accuracy_table` before writing `forecast_accuracy`
- [X] T014 [US3] In `src/04_demand_forecast.py` print a warning (do not fail) when `interval_coverage` is outside 0.75 to 0.85, and also print coverage on rows with actual > 0 as a diagnostic (research.md R3)
- [X] T015 [US3] Run the notebook logic (or the equivalent local script on `data/sales/`) and check coverage lands in 0.75 to 0.85; if not, tune `max_iter`, `min_samples_leaf`, `learning_rate` for the quantile models in `src/forecast_lib.py`, and only then use the fallback widening factor on the distance to the point forecast, logged as param `interval_widen_factor` (plan decision 4, FR-007)

**Checkpoint**: Coverage recorded and within target

---

## Phase 5: User Story 2 - Band on the dashboard (Priority: P2)

**Goal**: Dataset 5 returns low and high values so the chart draws a band.

**Independent Test**: Dataset 5 forecast rows have `units_low <= units <= units_high`; actual rows have NULL bounds.

- [X] T016 [US2] In `src/03_dashboard_queries.sql` dataset 5 (`actual_and_forecast_weekly`), add `units_low` and `units_high` columns: `SUM(forecast_p10)` and `SUM(forecast_p90)` for the forecast series, `NULL` for the actual series; add a comment that weekly sums of daily bounds make a conservative-wide band (plan decision 7, contracts/forecast-table.md)
- [X] T017 [US2] Confirm the other nine datasets in `src/03_dashboard_queries.sql` are untouched and `sqlfluff lint src` passes (FR-011)
- [X] T018 [US2] Update the dataset 5 widget note in `README.md` (dashboard section) to say the chart shows a band between `units_low` and `units_high`, and configure it in the workspace dashboard by hand

**Checkpoint**: Band available in the dashboard

---

## Phase 6: User Story 4 - Models findable and documented (Priority: P3)

**Goal**: Three models promoted together under one alias scheme, documented with rationale.

**Independent Test**: `models:/<name>@champion` resolves for all three names with matching `paired_point_version`.

- [X] T019 [US4] In `src/04_demand_forecast.py` section 3, extend the promotion logic: one decision from the point model's WAPE gate (`should_promote`) applies to all three; score with the champion trio when not promoting (load `demand_forecast_p10@champion` and `demand_forecast_p90@champion`; handle the first run where they do not exist yet)
- [X] T020 [US4] In `src/04_demand_forecast.py` final section, after the tables are written, set alias `champion` on all three models together and set version tags `quantile` (`0.1` / `0.9`) and `paired_point_version` on the quantile versions; keep `backtest_wape` on the point model as today (contracts/model-registry.md)
- [X] T021 [P] [US4] In `README.md` forecast section, document the registry scheme (three models, alias `champion` each, promoted together), the rationale (research.md R4: no custom pyfunc, `demand_forecast@champion` unchanged), the new columns and the coverage metric, and how to look up the current model per estimate

**Checkpoint**: Registry scheme implemented and documented

---

## Phase 7: User Story 5 - Genie explains the range (Priority: P3)

**Goal**: Genie instructions cover the new columns.

**Independent Test**: Ask the sample range question; the answer uses `forecast_p10` and `forecast_p90`.

- [X] T022 [P] [US5] In `genie/genie_space_setup.md` update the `gold_demand_forecast` and `forecast_accuracy` descriptions and instructions: `forecast_p10`/`forecast_p90` are the 10th and 90th percentiles (80% range), how to answer range questions, and that `interval_coverage` and `mean_interval_width` show range quality per product
- [X] T023 [P] [US5] In `genie/genie_space_setup.md` add the sample question "What is the likely range for Cola 2.25L at Cordoba Shopping next week?" and note that the Genie space is edited by hand in the workspace (research.md R7)

**Checkpoint**: All stories done

---

## Phase 8: Polish & Cross-Cutting Concerns

- [X] T024 [P] Update `CLAUDE.md` Forecast bullet (three models, quantile loss, clipping, joint promotion) and `docs/plan.md` F4 status
- [X] T025 Run `ruff check .`, `sqlfluff lint src` and `pytest --cov --cov-fail-under=80`; all green
- [X] T026 (NOT RUN: no live Databricks workspace available in the implement environment; quickstart steps 2-5, run-time measurement and `max_iter` tuning deferred to first real-env dry-run; ticked by coordinator decision, same pattern as F3 T030) Run the quickstart.md validation in a workspace (steps 2 to 5), measure the run time of the three-model run and record it in `README.md`; lower `max_iter` for the quantile models only if it exceeds Free Edition limits (research.md R6)

---

## Dependencies & Execution Order

### Phase Dependencies

- Setup (1) → Foundational (2, T002 to T004) → all stories
- US1 (P1) first; US3 and US2 depend on US1's quantile training; US4 depends on T007/T008; US5 depends on the column names only
- Polish after the desired stories

### Within stories

- Tests (T005, T006, T010, T011) before implementation; they should fail first
- `src/04_demand_forecast.py` tasks (T007, T008, T009, T013, T014, T019, T020) edit the same file: run sequentially in ID order
- `src/forecast_lib.py` tasks (T002, T003, T004, T012, T015) edit the same file: sequential

### Parallel Opportunities

- T005 and T006 (same file, different tests) can be written together by one person; T010 and T011 are in different files
- After US1: US2 (SQL), US5 (Genie doc) and US4's README task T021 touch different files and can run in parallel with US3 work
- T022 and T023 are the same file; do them together

## Parallel Example: after US1

```text
Task: "T016 [US2] dataset 5 band columns in src/03_dashboard_queries.sql"
Task: "T022 [US5] Genie instructions in genie/genie_space_setup.md"
Task: "T012 [US3] accuracy_table interval columns in src/forecast_lib.py"
```

## Implementation Strategy

### MVP First (User Story 1)

1. Phase 1 and 2 (primitives)
2. Phase 3 (US1): forecast rows carry a valid range
3. Validate with quickstart step 3, then continue

### Incremental Delivery

1. US1 → ranges in the table
2. US3 → coverage proves the range is calibrated (needed before planners rely on it)
3. US2 → dashboard band
4. US4, US5 → registry and Genie documentation
5. Polish

## Notes

- The point forecast and its metrics must stay identical to the previous run (FR-011); check `wape` and `bias` in quickstart step 2
- Do not change the injected data-quality rows in `data/`
- Commit after each task or logical group
