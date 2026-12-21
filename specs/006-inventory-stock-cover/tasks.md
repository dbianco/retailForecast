# Tasks: Inventory, Stock Cover and Stock-Out Alerts (F6)

**Input**: Design documents from `/specs/006-inventory-stock-cover/` (spec.md, plan.md, research.md, data-model.md, contracts/, quickstart.md)

**Prerequisites**: plan.md, spec.md (both present)

**Tests**: Required. FR-017 and SC-005 demand automated tests (pytest, DuckDB through `tests/sql_harness.py`). Test tasks come before implementation in each story.

**Organization**: Grouped by user story. Paths are from the repository root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1 to US5, from spec.md

## Resolved plan-review gaps (authority for the tasks below)

These settle the open warnings in `reviews/plan-review.md`. plan.md D1 is the authority for the simulation; research R1 and contracts are brought in line by T003.

- **Delivery collision**: if the day-after-stock-out delivery lands on a regular 3/4/5-day delivery day, `units_delivered` is the **sum** of both.
- **Consecutive stock-outs**: a stock-out day forces `closing_stock` and `units_delivered` to 0. The day after a stock-out is an extra delivery day *unless it is itself a stock-out*, in which case the rule moves to the following day.
- **Spec deviation D7** (read `forecast_p90` unconditionally, fail loud) is recorded alongside D4 in plan.md Complexity Tracking (T003).
- **Forecast fixture**: a small F4-shaped `gold_demand_forecast` fixture at `tests/fixtures/gold_demand_forecast_f6.csv`, built in T005 and loaded by the harness.
- **CI diff claim** in `contracts/dashboard_dataset_11.md`: not added. T003 drops the claim, since the plan changes no CI file. The pytest regeneration-vs-committed tests cover the same risk.

---

## Phase 1: Setup

- [X] T001 Confirm the baseline is green before changes: run `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80` and note the result in the PR description
- [X] T002 [P] Capture the current `data/sales/` file hashes into `tests/fixtures/sales_hashes_seed42.json` (sha256 per file, generated from the committed files before any generator change) for the SC-007 / FR-006 check
- [X] T003 [P] Align design docs with the resolved gaps above: update `specs/006-inventory-stock-cover/research.md` (R1: day-1 delivery, day-after-stock-out delivery, sum rule, zero delivery on stock-out days), `data-model.md` (`inventory_YYYY_MM.csv` rules: same, and first-day opening stock), `contracts/inventory_csv.md`, remove the CI-diff sentence from `contracts/dashboard_dataset_11.md`, and add D7 to plan.md Complexity Tracking

---

## Phase 2: Foundational (blocking)

**Purpose**: refactor that every story needs. Sales output must stay byte-identical.

- [X] T004 Refactor `build_sales` in `src/generate_data_lib.py` into an internal step that returns the sales DataFrame, the clean units array and the stock-out mask (the existing `rng.random(units.shape) < 0.01` draw, no new main-RNG draw); keep the `build_sales` signature and behaviour. Verify the sales CSVs regenerate identically to `tests/fixtures/sales_hashes_seed42.json`
- [X] T005 [P] Create the F4-shaped forecast fixture `tests/fixtures/gold_demand_forecast_f6.csv` (columns `store_id,product_id,sale_date,forecast_units,forecast_p10,forecast_p90`, a few store×product pairs over 10+ days, including the edge cases: zero forecast, short window, forecast without inventory) and a matching small inventory fixture `tests/fixtures/silver_inventory_f6.csv` with the columns of data-model.md `silver_inventory`
- [X] T006 Extend `tests/sql_harness.py` to load `silver_inventory`, `gold_demand_forecast`, `dim_store` and `dim_product` fixtures into DuckDB and to execute `src/05_stock_cover.sql` (view DDL) and `src/05b_low_cover_alert.sql`; keep existing harness behaviour unchanged

**Checkpoint**: existing tests still pass, sales hashes unchanged.

---

## Phase 3: User Story 1 - Consistent daily inventory data (P1) 🎯 MVP

**Goal**: a daily inventory CSV for the full store × product × day grid, consistent with sales.

**Independent Test**: `pytest tests/test_inventory_generator.py`.

### Tests (write first, expect failure)

- [X] T007 [P] [US1] Write `tests/test_inventory_generator.py` covering: no negative `closing_stock` on every row (FR-004, SC-001); stock-out rows have `closing_stock` 0 and zero units sold (FR-003, Scenario 1); zero-sales non-stock-out days keep stock (Scenario 3); identity `closing = previous + delivered - sold` on every non-stock-out day (FR-005); stock-out share between 0.8% and 1.2% (SC-002); row count 335,520 with one row per date/store/product and no bad-row counterparts (contract); day 1 has a delivery; day after a stock-out is a delivery day unless itself a stock-out; delivery collision is the sum; stock-out on consecutive days stays non-negative; same seed gives identical output twice; regenerated sales match `tests/fixtures/sales_hashes_seed42.json` (SC-007, FR-006)

### Implementation

- [X] T008 [US1] Add `build_inventory(...)` to `src/generate_data_lib.py` implementing plan D1 with `np.random.default_rng([SEED, 1])`: per pair a cycle of 3/4/5 days with random phase, buffer uniform(0, 1.5) days of the pair's mean units (research R1), day-1 delivery, day-after-stock-out delivery, sum rule, forced zeros on stock-out days. Output columns and constraints follow data-model.md `inventory_YYYY_MM.csv.inventory_date`, `.store_id`, `.product_id`, `.closing_stock`, `.units_delivered`, `.is_stockout`
- [X] T009 [US1] Write monthly `inventory_YYYY_MM.csv` files (header and `True`/`False` flag format per `contracts/inventory_csv.md`) from `src/generate_data_lib.py` and call it from `src/01_generate_data.py`, writing to `inventory/` under the target volume or folder and reporting its row count
- [X] T010 [US1] Regenerate the committed sample with `python src/01_generate_data.py`, commit `data/inventory/`, confirm `git status data/sales` shows no change, and add the one-line pointer to `CONTRIBUTING.md`
- [X] T011 [US1] Run `pytest tests/test_inventory_generator.py` and fix until green; check that the generator adds under 10 s (plan performance goal)

**Checkpoint**: US1 is independently demonstrable (MVP).

---

## Phase 4: User Story 2 - Stock cover against the forecast (P1)

**Goal**: `gold_stock_cover` with one row per store and product for the latest inventory date.

**Independent Test**: `pytest tests/test_stock_cover_sql.py -k cover`.

### Tests

- [X] T012 [P] [US2] In `tests/test_stock_cover_sql.py` add cover tests from `contracts/stock_cover.md`: exactly one row per pair, all on the latest `inventory_date`, no duplicates (Scenario 1, SC-003); stock 30 and forecast 10/day gives `cover_days` 3.0; zero forecast gives NULL cover and `at_risk` false; zero stock with positive forecast gives 0; fewer than 7 forecast days gives `days_used` below 7 and the pair stays; stale inventory date uses forecast days after it; pairs missing inventory or forecast are absent; shape check against the F4-shaped fixture (D7)

### Implementation

- [X] T013 [US2] Create `src/05_stock_cover.sql` (Databricks SQL notebook, `-- Databricks notebook source` and `-- COMMAND ----------` separators) with view `workspace.retail_demo.replenishment_params` (single row: `cover_horizon_days` 7, `lead_time_days` 7, `low_cover_threshold_days` 3, the only place these numbers appear, FR-013) and view `gold_stock_cover` computing the window (`sale_date` > latest inventory date and <= +7 days), `days_used`, `forecast_units_window`, `avg_daily_forecast`, `cover_days` (`NULLIF`), `at_risk` per research R7. Columns follow data-model.md `gold_stock_cover.stock_on_hand`, `.forecast_units_window`, `.days_used`, `.avg_daily_forecast`, `.cover_days`, `.at_risk`; retail `forecast_units` only (FR-016)
- [X] T014 [US2] Run `pytest tests/test_stock_cover_sql.py -k cover` and `sqlfluff lint src` until green

---

## Phase 5: User Story 3 - Suggested order quantity (P2)

**Goal**: lead time, safety stock and `suggested_order_units` on every cover row.

**Independent Test**: `pytest tests/test_stock_cover_sql.py -k order`.

- [X] T015 [P] [US3] Add order tests to `tests/test_stock_cover_sql.py` from `contracts/stock_cover.md`: lead-time demand 40, safety stock 10, stock 20 gives 30; stock above demand plus safety gives 0; never negative across the fixture; `lead_time_days`, `lead_time_demand` and `safety_stock` visible as columns (FR-011, SC-006)
- [X] T016 [US3] Extend `gold_stock_cover` in `src/05_stock_cover.sql` with `lead_time_days`, `lead_time_demand` (sum of `forecast_units` over the first `lead_time_days` days after the inventory date), `safety_stock` = max(0, sum(`forecast_p90`) − sum(`forecast_units`)) over the same window, and `suggested_order_units` = max(0, ceil(lead_time_demand + safety_stock − stock)) per research R8; read `forecast_p90` unconditionally (plan D7). Columns follow data-model.md `gold_stock_cover.lead_time_days`, `.lead_time_demand`, `.safety_stock`, `.suggested_order_units`
- [X] T017 [US3] Run `pytest tests/test_stock_cover_sql.py` until green

---

## Phase 6: User Story 4 - Low-cover alert (P2)

**Goal**: an alert query that returns rows exactly when a pair has cover below the threshold.

**Independent Test**: `pytest tests/test_stock_cover_sql.py -k alert`.

- [X] T018 [P] [US4] Add alert tests per `contracts/low_cover_alert.md`: lowering one product's stock in the fixture makes `src/05b_low_cover_alert.sql` return that product (Scenario 3, SC-005); healthy stock returns no rows (Scenario 2); zero-forecast pairs never appear; the threshold literal `3` does not appear in the alert query or in `gold_stock_cover` (FR-013, grep-style assertion)
- [X] T019 [US4] Create `src/05b_low_cover_alert.sql` with the exact query in `contracts/low_cover_alert.md` (store, product, stock, cover for `at_risk` rows, lowest cover first)
- [X] T020 [US4] Add the `stock_cover` task to `databricks.yml` as a `notebook_task` on `src/05_stock_cover.sql` with `depends_on: demand_forecast` (plan D8), then run `databricks bundle validate` and record the result
- [X] T021 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F6 real-env dry-run after merge, same pattern as F3 T030 and F4 T026; ticked by coordinator decision) [US4] Workspace dry-run (needs the user's `databricks auth login`; ask before deploying): `databricks bundle deploy`, run `retail_daily`, check `SELECT COUNT(*), COUNT(DISTINCT store_id, product_id) FROM gold_stock_cover` gives 480 and 480, check the `stock_cover` task ran on serverless without a warehouse (D8), and try an `alerts` resource (R6). If `alerts` is rejected, apply the decided fallback: leave the resource out of the bundle and document manual alert creation. Record every outcome in README.md under "First real-env dry-run"

---

## Phase 7: User Story 5 - Dashboard view (P3)

**Goal**: dataset 11 `stock_cover`, lowest cover first.

**Independent Test**: `pytest tests/test_stock_cover_sql.py -k dashboard`.

- [X] T022 [P] [US5] Add the dashboard test per `contracts/dashboard_dataset_11.md`: dataset 11 returns one row per store and product with the contract's column order, sorted by `cover_days` ascending with NULLs last then `store_name`, `product_name`; run it against the committed `data/inventory/`, `data/sales/` and the T005 forecast fixture and assert the top-10 rows
- [X] T023 [US5] Add dataset 11 `stock_cover` to `src/03_dashboard_queries.sql` (joins `gold_stock_cover` to `dim_store` and `dim_product`; columns and order per the contract) and run `sqlfluff lint src`

---

## Phase 8: Pipeline tables (supports US1 and FR-007)

**Purpose**: land the CSVs in the pipeline. Placed after the stories because the DuckDB cover tests use a `silver_inventory` fixture, so they do not depend on it.

- [X] T024 [P] Write `tests/test_inventory_pipeline_sql.py` using `tests/sql_harness.py`: `silver_inventory` drops rows with missing store, missing product, missing date or negative `closing_stock`, keeps valid rows and keeps `is_stockout` (FR-007)
- [X] T025 Add `bronze_inventory` (Auto Loader on `raw/inventory/`, plus `source_file`, `ingested_at`) and `silver_inventory` (typed, four `DROP ROW` expectations) to `src/pipeline/retail_pipeline.sql`, following the `bronze_sales` pattern; constraints follow data-model.md `silver_inventory`; extend `tests/sql_harness.py` if the new test needs it
- [X] T026 Run `pytest tests/test_inventory_pipeline_sql.py` and `sqlfluff lint src` until green

---

## Phase 9: Polish and cross-cutting

- [X] T027 [P] Update README.md: data model (inventory CSV, `bronze_inventory`, `silver_inventory`, `replenishment_params`, `gold_stock_cover`), the "Low-cover alert" section (steps, the fallback outcome from T021), the `stock_cover` job task, and the rule that cover excludes B2B units (FR-015, FR-016)
- [X] T028 [P] Update `genie/genie_space_setup.md` with the new tables and a sample question on low-cover pairs
- [X] T029 [P] Update CLAUDE.md Architecture with the F6 summary (inventory generator, cover views, job task order) and mark F6 status in `docs/plan.md`
- [X] T030 Run the full checks: `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`; then walk `quickstart.md` steps 1, 2 and 5 locally and confirm `git status data/sales` is clean
- [X] T031 Re-run `/speckit-analyze` to confirm every FR and SC maps to a task before implementation closes

---

## Dependencies and execution order

- Phase 1 → Phase 2 → stories. T004 blocks T008. T005 and T006 block all SQL tests (T012, T015, T018, T022).
- US1 (T007–T011): needs T004. No dependency on other stories. MVP.
- US2 (T012–T014): needs T005, T006. Independent of US1 code (uses fixtures); the committed `data/inventory/` from T010 is only needed for T022.
- US3 (T015–T017): extends the view from US2, so it follows T013.
- US4 (T018–T021): the query needs `at_risk` from T013. T020 needs T013. T021 needs T020 and a workspace login.
- US5 (T022–T023): needs T013, T016 and T010.
- Phase 8: independent of the cover work, needs T006 only for harness changes.
- Polish: after all stories.

Story order: US1 → US2 → US3 → US4 → US5 (US2 can start in parallel with US1 once T005 and T006 are done).

## Parallel examples

- After Phase 2: T007 (US1 tests), T012 (US2 tests) and T024 (pipeline tests) can be written in parallel, since they are different files (T012, T015, T018, T022 share one file, so serialise those among themselves).
- Polish: T027, T028 and T029 are different files.

## Implementation strategy

- **MVP**: Phases 1, 2 and US1 (inventory data consistent with sales, sales unchanged).
- **Increment 2**: US2 gives cover, the core analyst value.
- **Increment 3**: US3 and US4 (order quantity, alert), then the workspace dry-run T021.
- **Increment 4**: US5, pipeline tables, polish.

Follow the repo convention: all code, comments and test names in English; branch `feature/F6-inventory-stock-cover`.
