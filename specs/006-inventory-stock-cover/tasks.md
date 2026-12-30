---

description: "Task list for F6: inventory, stock cover and stock-out alerts"
---

# Tasks: Inventory, stock cover and stock-out alerts

**Input**: Design documents from `specs/006-inventory-stock-cover/`. These are spec.md (with the planning amendments FR-006(a2) and US1.5), plan.md, research.md (R1–R16), data-model.md (§1–§7, V1–V11), contracts/ (inventory-files, pipeline-tables, alert, consumers, job-and-setup) and quickstart.md (§0–§6).

**Prerequisites**:
- Phase A (Phases 1–3, US1) needs only F1.
- Phase B (Phases 4–9, US2–US5) starts after **F4 (`specs/004-forecast-prediction-intervals`) is merged**. F4 is a design dependency and is not implemented code on this branch (plan.md "Build order", research R11).
- F5 (`specs/005-b2b-known-demand`) is optional. F6 reads its contract but does not change it.
- `.specify/memory/constitution.md` is an unfilled template. It is treated as unapproved and gives no gates. The gates are plan.md G1–G7.

**Tests**: Requested. FR-021 requires automated, offline tests for FR-003 to FR-007 (default seed and small fixture) and for FR-009 to FR-017 (local harness). They run in CI. In each story, write the tests first and confirm they fail before implementing.

**Organization**: Tasks are grouped by user story. Two gate phases have no story label: Phase 4 (Phase B entry, quickstart §6.1) and Phase 7 (the R16 early gate, quickstart §6.3).

**Invariants for every task** (plan.md Constraints, G4):
- F1's tests (`tests/test_generator.py`) stay unchanged and green.
- Existing files under `data/` stay byte-identical.
- F3's `tests/pipeline/pipeline_harness.py` is not edited.
- The F4 and F5 `gold_demand_forecast` contracts are read, not changed.
- No secrets, and no network or Databricks access in tests.
- Never generate into the repository's `data/` from a test (F1 `test_data_dir_untouched`).

**Day numbering**: days are 0-based. The first day of the sales period is **day 0**, and the 3 seeded pairs whose first day is flagged are "flagged on day 0". This follows the plan-review warning that research.md:17 says "day 1" by mistake.

**Field citations**: constrained fields are cited as `data-model.md <Entity>.<field>`. The entities are §2 Daily inventory record (`DailyInventoryRecord`), §4 Delivery cycle (`DeliveryCycle`), §5 Stock cover settings (`StockCoverSettings`) and §6 Stock cover row (`StockCoverRow`). Column types are in the matching contracts.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1–US5 from spec.md

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Record the pre-F6 baseline that later tasks compare against. No production code changes in this phase.

- [x] T001 Run `python -m pytest -q --durations=5`, `ruff check .` and `sqlfluff lint src` from the repository root on the unchanged tree. Record the pass count and the `tests/test_generator.py::test_runs_are_byte_identical` setup time as notes in `specs/006-inventory-stock-cover/tasks.md` under "Execution notes". Compare them with F1's baseline (4.12 s in `specs/001-ci-pipeline/tasks.md` T017; 7.39 s in `specs/001-ci-pipeline/reviews/branch-review-claude-r2.md` line 55; research R15).
- [x] T002 [P] Confirm that the current generator reproduces the committed pre-F6 `data/` byte for byte. Run `python src/01_generate_data.py <tmpdir>` into a temp folder and compare `stores/`, `products/`, `promotions/` and the 23 `sales/` files with `data/`. Record the result under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`. This is the FR-007/SC-003 reference (research R1, R15). If the bytes differ, stop and report, because every byte-identity check depends on it.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Make the generator importable and create the retail pipeline harness. US1's silver tests and all Phase B tests depend on both.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [x] T003 Move the module-level `main()` call at the end of `src/01_generate_data.py` under `if __name__ == "__main__": main()` (research R5, contracts/inventory-files.md "Generator changes"). Confirm that the `python src/01_generate_data.py <out>` output and F1's tests are unchanged (re-run the T002 comparison).
- [x] T004 [P] Create `tests/pipeline/retail_harness.py` (research R13). It must:
  - import `strip_comments`, `split_statements`, `translate_body` and the constraint parser from F3's `tests/pipeline/pipeline_harness.py` without editing that file;
  - parse `src/pipeline/retail_pipeline.sql` and replace `read_files` statements (bronze tables and dims) with fixture tables;
  - turn a `STREAMING TABLE … FROM STREAM (x)` into `CREATE TABLE … AS SELECT … FROM x WHERE <all DROP predicates>`;
  - evaluate warn-only and `FAIL UPDATE` predicates and report them through `violations()`;
  - build materialized views and `CREATE TEMPORARY VIEW` as tables or views in file order;
  - translate `struct(<alias>.*)` → `<alias>` and `get_json_object(` → `json_extract_string(` (R16 translations, kept in this file only);
  - fail loudly on `${`;
  - accept fixture `gold_demand_forecast`, `dim_store` and `dim_product` tables, including no forecast table rows (the placeholder).

  If F3's helper names differ in the working tree, adapt only the import (R13 risk).
- [x] T005 Add the shared fixture builders to `tests/pipeline/retail_harness.py` (or `tests/pipeline/conftest.py` only if F3's conftest can be extended without changing its existing fixtures; otherwise keep them in `retail_harness.py`):
  - small `bronze_sales`/dims rows that the existing retail statements need;
  - a `bronze_inventory` fixture builder;
  - three forecast fixture builders: F4 columns, F4 plus B2B rows (`product_id` NULL, `demand_type = 'b2b'`), and the pre-F4 column list (`sale_date, store_id, product_id, category, region, discount_pct, forecast_units, model_version, created_at`; quickstart §3).
- [x] T006 Add a smoke test `tests/pipeline/test_retail_harness_smoke.py`. It loads the unchanged `src/pipeline/retail_pipeline.sql` through `tests/pipeline/retail_harness.py` with the fixtures from T005, checks that the existing retail tables build, and checks that `${` raises (depends on T004, T005).

**Checkpoint**: The generator can be imported without side effects, and the harness runs today's retail pipeline offline.

---

## Phase 3: User Story 1 – Recorded stock-outs and daily stock in the demo data (Priority: P1) 🎯 MVP (Phase A)

**Goal**: The generator keeps the stock-out mask and writes daily inventory that agrees with sales (FR-001 to FR-007). The pipeline loads it into a validated `silver_inventory` (FR-008). Existing workspaces get a safe upgrade order.

**Independent Test**: Run the generator on the default seed and on the hand-built fixture, then check the inventory against sales and the flag without any pipeline (quickstart §2). Separately, run the harness on fixture inventory for `silver_inventory` (quickstart §3, first row).

### Tests for User Story 1 ⚠️ (write first; they must fail before T014)

- [x] T007 [P] [US1] In the new file `tests/test_inventory.py`, add a module-scoped fixture. It runs `python src/01_generate_data.py <tmp>` once in a subprocess, without using or moving F1's `runs` fixture (research R15). Also add an import helper that loads `src/01_generate_data.py` through `importlib.util.spec_from_file_location` without running `main()`.
- [x] T008 [US1] Default-seed file and row checks in `tests/test_inventory.py` (quickstart §2 rows "Inventory files", "Flagged days", "Balance", "Units sold"):
  - 23 files `inventory/inventory_YYYY_MM.csv.gz` with exactly the columns of `data-model.md DailyInventoryRecord.stock_date`, `.store_id`, `.product_id`, `.opening_stock`, `.units_received`, `.units_sold`, `.closing_stock`, `.is_stockout`, in contracts/inventory-files.md order and sort;
  - 335,520 rows, one per store, product and day (V1);
  - 3,342 flagged days (0.996%, within 0.8–1.2%; V10), each with closing, sold and received all 0 (V4);
  - 0 negative values (V3), and the balance holding on every row, with `opening_stock` of day t = closing of day t−1 (V2);
  - `units_sold` equal to the sales files on 335,185 rows; on the 335 corrupted rows, the true value is non-negative and its store is present (V9).
- [x] T009 [US1] Default-seed day-state checks in `tests/test_inventory.py` (quickstart §2 rows "Unflagged zero-stock days", "Receipts after the sell-out day", "Recovery"):
  - 0 unflagged zero-stock days outside a pre-stock-out tail, and 3,323 tail days (3,306 sell-out days + 17 zero-sales tail days; V5);
  - 0 receipts on tail days after the sell-out day and in all-tail stretches (V6);
  - 0 missing recovery deliveries, except for all-tail stretches (V7, SC-002).

  Classify each day into exactly one state of data-model §3.
- [x] T010 [US1] Default-seed delivery-set and day 0 checks in `tests/test_inventory.py` (quickstart §2 rows "Delivery days" and "Day 0"; data-model V8). The expected set is computed **independently of the generator**, from `data-model.md DeliveryCycle.cycle_days` and `DeliveryCycle.phase`. Redraw them in the test with `np.random.default_rng([SEED, 6])`: `integers(2, 8, size=(12, 40))`, then `integers(0, cycle_days)` (R4). The checks:
  - R2 anchors: a recovery anchor after a run; an opening-stock anchor at `r_0 = 0` in the first stretch, where day 0 is an ordinary cycle day.
  - R3 drop rule: drop the offending day closest to the sell-out day, recompute `k`, repeat.
  - The real days of `D*` equal the days with `units_received > 0`.
  - Every skipped day `c` satisfies `S(c, end) ≤ |{d ∈ D* real days : d > c}| + 1`.
  - 10 skips, 92,561 deliveries, and a median gap of 3 days.
  - Day 0: `units_received > 0` on day 0 ⇔ unflagged cycle day kept by R3 (134 pairs). 0 otherwise: 343 unflagged non-cycle pairs and the 3 pairs flagged on day 0.
  - `opening_stock > 0` on 477 pairs and 0 on the 3 pairs flagged on day 0.

  Use the 0-based "day 0" wording in test names and messages (depends on T007).
- [x] T011 [US1] Byte-identity test in `tests/test_inventory.py` (quickstart §2 "Byte identity", FR-007, SC-003):
  - the run's 23 inventory files are byte-identical to the committed `data/inventory/`;
  - `stores/`, `products/`, `promotions/` and the 23 `sales/` files are byte-identical to the committed `data/`;
  - the empty `odoo_reconcile/` folders are unchanged (contracts/inventory-files.md guarantee 5).

  This test is expected to fail until T018 adds `data/inventory/` (depends on T007).
- [x] T012 [US1] Hand-built fixture tests in `tests/test_inventory.py`. Each case calls `build_inventory` directly on a few pairs over about 20 days and asserts the data-model §3 day states exactly. One test per quickstart §2 "Small fixture" case:
  1. first day flagged (opening 0);
  2. first day flagged and a cycle day (opening 0, no receipt on day 0, recovery on the first unflagged day);
  3. first stretch all tail;
  4. first stretch all tail with day 0 a cycle day (no receipt on any day of the stretch);
  5. day 0 a cycle day with sales before the first run (opening ≥ 1 sized `ceil(SAFETY_DAYS × mu[0])` unless capped, **and** `units_received > 0` on day 0, exact sell-out);
  6. day 0 unflagged but not a cycle day (`units_received = 0` on day 0; opening covers sales to the day before the first cycle day and stays ≥ 1);
  7. day 0 sell-out day selling 1 unit (day 0 dropped by R3; opening 1, closing 0);
  8. day 0 sell-out day selling ≥ 2 units (opening ≥ 1 and receipt ≥ 1, closing 0);
  9. no flagged day at all;
  10. consecutive flagged days;
  11. a stretch with no sales between two runs;
  12. a zero-sales noise day outside a tail;
  13. a cycle day on a flagged day;
  14. a cycle day on a tail day after the sell-out day;
  15. a cycle day on the sell-out day selling 1 unit (FR-006(a2));
  16. two offending cycle days where dropping the one closest to the sell-out day makes the other feasible (only one skipped);
  17. a recovery on a cycle day (one delivery);
  18. a recovery the day after a cycle day;
  19. an earlier buffer larger than the sales left (look-ahead cap keeps the last delivery ≥ 1);
  20. the last day flagged.

  (depends on T007)
- [x] T013 [P] [US1] Create `tests/pipeline/test_stock_cover.py` with the `silver_inventory` cases (quickstart §3 row 1; contracts/pipeline-tables.md):
  - rows missing `data-model.md DailyInventoryRecord.store_id`, `.product_id` or `.stock_date` are dropped (V11, expectations `store_present`, `product_present`, `date_present`);
  - rows with negative `DailyInventoryRecord.closing_stock` are dropped (V3, `stock_not_negative`);
  - a balance mismatch is kept and counted by the warn-only `stock_balance_holds` (V2);
  - `DailyInventoryRecord.is_stockout` file `0`/`1` becomes BOOLEAN;
  - violations are counted per expectation.

  Uses `tests/pipeline/retail_harness.py`.

### Implementation for User Story 1

- [x] T014 [US1] In `build_sales` in `src/01_generate_data.py`, keep the mask with the same single draw: `stockout = rng.random(units.shape) < 0.01; units[stockout] = 0` (FR-001). Also return the true `units` (before corruption), `stockout` and `mu` (research R5, contracts/inventory-files.md). Callers must keep writing identical sales bytes (re-run the T002 comparison).
- [x] T015 [US1] In `src/01_generate_data.py`, add the constants `SAFETY_DAYS = 4`, `INVENTORY_SEED_KEY = 6` and the cycle bounds 2 and 7. Draw `data-model.md DeliveryCycle.cycle_days` and `DeliveryCycle.phase` from `np.random.default_rng([SEED, INVENTORY_SEED_KEY])` in exactly the two vectorized calls of R4 on a stores × products array. Add no other new draw (FR-007).
- [x] T016 [US1] Implement the pure `build_inventory(units, stockout, mu, cycle_days, phase, dates, stores, products) -> DataFrame` in `src/01_generate_data.py` (research R2, R3; data-model §3, V2–V8). It has no I/O and no randomness, and it simulates pair by pair over the stretches:
  - all-tail stretches get no receipt;
  - the final stretch has `end = b` and no cap;
  - R2's sequence: a recovery anchor after a run; an opening-stock anchor at `r_0 = 0`, with day 0 as an ordinary cycle day and the empty-range rule `target_0 = ceil(SAFETY_DAYS × mu[0])`;
  - R3's drop loop before sizing;
  - the `target/lower/upper/q` formulas, with the last element selling out exactly.

  The output columns are `data-model.md DailyInventoryRecord.opening_stock`, `.units_received`, `.units_sold` (true units), `.closing_stock` and `.is_stockout`, keyed by `.stock_date`, `.store_id` and `.product_id`. Add an internal assertion that `lower_i ≤ upper_i` on every element (depends on T014, T015).
- [x] T017 [US1] Wire inventory output into `main()` in `src/01_generate_data.py` (contracts/inventory-files.md "Files", research R1):
  - write `<out>/inventory/inventory_YYYY_MM.csv.gz` for the same months as the sales files, including `MONTHS_TO_WRITE`;
  - use `compression={"method": "gzip", "mtime": 0}`, header, `\n`, no index, sorted by `stock_date, store_id, product_id`, with `is_stockout` written as `0`/`1`;
  - print the inventory row count;
  - add an `inventory/` row to the notebook header table (depends on T016).
- [x] T018 [US1] Generate `data/inventory/` (23 `inventory_YYYY_MM.csv.gz`) with the default seed. Run `python src/01_generate_data.py` into a temp folder and copy only `inventory/` into `data/inventory/`, so no existing `data/` file is rewritten. Then confirm with `git status` that only `data/inventory/` is new under `data/` (depends on T017).
- [x] T019 [US1] Add `bronze_inventory` and `silver_inventory` to `src/pipeline/retail_pipeline.sql`, exactly as in contracts/pipeline-tables.md:
  - Auto Loader on `/Volumes/workspace/retail_demo/raw/inventory/` with the given `schemaHints`, `source_file` and `ingested_at`;
  - the DROP expectations for `data-model.md DailyInventoryRecord.store_id`, `.product_id`, `.stock_date` and `.closing_stock` ≥ 0;
  - the warn-only `stock_balance_holds`;
  - `is_stockout = 1` as BOOLEAN;
  - the table comments;
  - sqlfluff LT01/LT02 style, using only constructs the harness accepts (R13). Leave existing statements unchanged.
- [x] T020 [US1] Make T008–T013 pass, then run `python -m pytest -q --durations=10 --cov`, `ruff check .` and `sqlfluff lint src`. Confirm that `tests/test_generator.py` is textually unchanged and green, including "26 `*.csv` files" and the 335 bad rows.
- [ ] T021 [US1] Measure the CI time added by Phase A (research R15, plan.md Performance Goals, SC-007). Compare pytest wall time and `--durations` with the T001 baseline and with F1's 4.12 s / 7.39 s. Record the figures under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`. If headroom under the 1-minute pytest step is less than about 15 s, record an open item and stop. Do not change `.github/workflows/ci.yml` or F1's tests.
- [x] T022 [US1] In `README.md`, add the "Upgrading an existing workspace" note next to "How to run it", with the text from contracts/consumers.md (research R6). The order is:
  1. re-run the F6 `01_generate_data.py` into `/Volumes/workspace/retail_demo/raw` first;
  2. then deploy the F6 pipeline SQL and job;
  3. then run `retail_daily`.

  Also include the recovery path if the pipeline was deployed first, and the fact that this is a one-time step because the job never runs the generator. The note ships with Phase A (plan.md "Phase notes").
- [ ] T023 [US1] **Quickstart §6.7 (required Phase A workspace check, not optional; plan-review warning).** When Phase A is first deployed to a workspace that already runs `retail_daily`, and before any Phase B task:
  1. record `SELECT COUNT(*) FROM workspace.retail_demo.bronze_sales` and confirm that `/Volumes/workspace/retail_demo/raw/inventory/` is absent;
  2. follow the T022 README order (generator first: `inventory/` holds 23 files, or `MONTHS_TO_WRITE` files);
  3. deploy the F6 pipeline SQL and run `retail_daily`. Confirm that `refresh_pipeline` succeeds, that `bronze_inventory`/`silver_inventory` have rows, and that **`bronze_sales` has the same row count** (Auto Loader `cloudFiles.allowOverwrites = false` does not re-ingest the rewritten files).

  Record the counts under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`. **If the `bronze_sales` count grew, stop and report; the fix returns to planning.** The optional recovery check in §6.7 may be run too. Phase B may not start until this task is recorded (depends on T018, T019, T022).

**Checkpoint**: US1 is complete. Inventory data is consistent, `silver_inventory` is validated, the upgrade order is documented and verified (Phase A done).

---

## Phase 4: Phase B entry gate (Blocking for US2–US5)

**Purpose**: Phase B preconditions (plan.md "Build order", "Phase notes"; G3).

**⚠️ CRITICAL**: No US2–US5 task starts before T024 and T025 are recorded.

*Tick status (implement repair round 1):* T024 and T025 are not recorded. The ticked US2–US5 and Polish tasks are offline work done ahead of this gate at the coordinator's request. They are offline-verified and **provisional**: if T024, T025 or T038 fails, they reopen and the fix returns to planning. See "Execution notes", "Tick status".

- [ ] T024 Confirm that F4 is merged into this branch's base, so that `src/04_demand_forecast.py` writes `forecast_p90` and `model_set_run_id` per `specs/004-forecast-prediction-intervals/contracts/gold-demand-forecast.md`. Confirm also that T023 is recorded. Write both under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`. If F4 is not merged, stop: Phase B waits (research R11).
- [ ] T025 **Quickstart §6.1, first Phase B task: Free Edition alert availability** (FR-018, research R12, G3). In the Free Edition workspace, create a Databricks SQL alert on `SELECT 1 AS pairs_below_threshold` with the trigger "first row's `pairs_below_threshold` > 0", and evaluate it once. Record the outcome (can be created / can be evaluated / not available) under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`. T040 and T046 use this outcome.

**Checkpoint**: F4 is present, and the alert outcome is known before any alert or README text is written.

---

## Phase 5: User Story 2 – Stock cover per store and product against the forecast (Priority: P1)

**Goal**: `gold_stock_cover` has one row per pair for the latest stock date, with cover against the next 7 days of retail forecast and a reason when cover is undefined. It reads the forecast only through the column-tolerant `retail_forecast_input`. The job and setup keep cover same-day and the first refresh safe (FR-009 to FR-012, FR-014, FR-015).

**Independent Test**: Load fixture inventory and forecasts into `tests/pipeline/retail_harness.py`, refresh, and check row counts, cover values and reasons by hand (quickstart §3 rows on cover, freshness and pre-F4).

### Tests for User Story 2 ⚠️ (write first)

- [x] T026 [P] [US2] Add the cover cases to `tests/pipeline/test_stock_cover.py` (quickstart §3; contracts/pipeline-tables.md guarantees 1–5):
  - a fresh forecast gives one row per pair, all on the latest `data-model.md StockCoverRow.stock_date`, none earlier (US2.1, FR-009);
  - 40 in stock, 70 over 7 days gives `StockCoverRow.days_of_cover = 4.00` (US2.2);
  - a zero 7-day forecast gives cover NULL, `StockCoverRow.undefined_reason = 'zero_forecast'`, `StockCoverRow.below_threshold = FALSE`, and `StockCoverRow.forecast_7d_units`/`avg_daily_forecast_units` shown (US2.3);
  - B2B rows added give identical output (US2.4);
  - a stale forecast (starting a day late, or the previous run's) keeps every row with stock and gives reason `forecast_stale` with no error (US2.5);
  - an empty forecast table gives `forecast_missing` and NULL `StockCoverRow.model_version`/`model_set_run_id`;
  - a pair missing or with < 7 forecast days gives `no_forecast_for_pair`;
  - a pair without a latest-date stock row gives `no_stock_on_latest_date` with `StockCoverRow.closing_stock` NULL;
  - cover exactly 3.00 gives `below_threshold = FALSE`;
  - stock 214 with a 7-day forecast of 500.0 gives `days_of_cover = 3.00` and `below_threshold = FALSE` (cover computed from `closing_stock × 7 / forecast_7d_units`, never from `avg_daily_forecast_units`);
  - missing dims still give the row (names NULL);
  - `below_threshold` is never NULL.
- [x] T027 [US2] Add the settings and pre-F4 cover cases to `tests/pipeline/test_stock_cover.py`:
  - in a harness copy of the SQL, `data-model.md StockCoverSettings.lead_time_days` set to 0 or 29 violates `lead_time_in_range` `FAIL UPDATE` (FR-014);
  - `StockCoverSettings.cover_threshold_days = 3.0` and `StockCoverSettings.cover_horizon_days = 7` appear in the view;
  - on the fresh pre-F4 forecast fixture, the pipeline runs with no error and gives one row per fixture pair with cover and `below_threshold` as with F4 (4.00), and `StockCoverRow.model_set_run_id` is NULL (research R16).

### Implementation for User Story 2

- [x] T028 [US2] Add `stock_cover_settings` to `src/pipeline/retail_pipeline.sql` (contracts/pipeline-tables.md, data-model §5). It is a one-row materialized view with `data-model.md StockCoverSettings.lead_time_days` = 3, `StockCoverSettings.cover_threshold_days` = 3.0 (DOUBLE) and `StockCoverSettings.cover_horizon_days` = 7, constraint `lead_time_in_range` `ON VIOLATION FAIL UPDATE`, and a comment saying where to edit.
- [x] T029 [US2] Add the temporary view `retail_forecast_input` to `src/pipeline/retail_pipeline.sql` (contracts/pipeline-tables.md, research R7, R16). It is the only reader of `gold_demand_forecast`:
  - it names only `sale_date, store_id, product_id, forecast_units, model_version` directly;
  - it reads `forecast_p90` (as DOUBLE) and `model_set_run_id` via `get_json_object(to_json(struct(f.*)), '$.<name>')`;
  - it filters on `product_id IS NOT NULL`.

  **Do not reference `forecast_p90` or `model_set_run_id` as direct columns anywhere.**
- [x] T030 [US2] Add `gold_stock_cover` to `src/pipeline/retail_pipeline.sql`, with the cover part of data-model §6 and contracts/pipeline-tables.md:
  - latest `stock_date = MAX(silver_inventory.stock_date)`, with LEFT JOINs to `dim_store`/`dim_product`;
  - `data-model.md StockCoverRow.forecast_start_date`, `StockCoverRow.forecast_7d_units` (DECIMAL(18,1)), `StockCoverRow.avg_daily_forecast_units` (DECIMAL(18,4), display only), `StockCoverRow.days_of_cover = ROUND(CAST(closing_stock AS DECIMAL(18,0)) * 7 / forecast_7d_units, 2)` and `StockCoverRow.below_threshold = COALESCE(days_of_cover < cover_threshold_days, FALSE)`;
  - `StockCoverRow.cover_threshold_days`, `StockCoverRow.lead_time_days`, `StockCoverRow.model_version` and `StockCoverRow.model_set_run_id`;
  - `StockCoverRow.undefined_reason` in the first-match order `forecast_missing`, `forecast_stale`, `no_stock_on_latest_date`, `no_forecast_for_pair`, `zero_forecast` (`no_p90_forecast` is added in T034);
  - the table comment from the contract.

  Include placeholders for the US3 columns so that the column order matches the contract (depends on T028, T029).
- [x] T031 [US2] Add the empty `gold_demand_forecast` placeholder cell to `src/00_setup.sql` after the volume (contracts/job-and-setup.md, research R10). Use `CREATE TABLE IF NOT EXISTS` with F4's column list and order and the given comment. Do not add `demand_type`. Do not write rows, and do not alter an existing table (G2, FR-012).
- [x] T032 [US2] Add the third task `refresh_stock_cover` (`depends_on: demand_forecast`, `pipeline_task` on `${resources.pipelines.retail_pipeline.id}`) to job `retail_daily` in `databricks.yml`, and update the job description (contracts/job-and-setup.md, FR-015, G2). Change nothing else. Run `databricks bundle validate` if the CLI is available; otherwise record that F1's CI `bundle-validate` check covers it.
- [x] T033 [US2] Make T026–T027 pass. Run `python -m pytest -q tests/pipeline` and `sqlfluff lint src`, and confirm that the existing retail and CRM pipeline tests are unchanged and green.

**Checkpoint**: Cover works offline on F4, B2B, stale, missing and pre-F4 forecasts. The placeholder and job order are in place for the gate.

---

## Phase 6: User Story 3 – Suggested order quantity (Priority: P2)

**Goal**: Lead-time demand, safety stock from F4's p90, and a non-negative whole suggested order, with `no_p90_forecast` when the high estimate is absent (FR-013, FR-014, R9, R16).

**Independent Test**: With fixture forecasts that have known point and p90 values, check a few order quantities by hand (quickstart §3 rows US3.1–US3.4 and the p90 cases).

### Tests for User Story 3 ⚠️ (write first)

- [x] T034 [P] [US3] Add the order cases to `tests/pipeline/test_stock_cover.py` (quickstart §3; contracts/pipeline-tables.md guarantees 2, 3, 6):
  - lead time 3, point 10/12/8, p90 14/15/11, stock 20 gives `data-model.md StockCoverRow.lead_time_demand_units = 30.0`, `StockCoverRow.safety_stock_units = 10.0` and `StockCoverRow.suggested_order_qty = 20` (US3.1);
  - stock 200 gives order 0 (US3.2);
  - stale or missing forecast gives order NULL with the same reason as cover (US3.3);
  - a fractional net 19.2 gives 20 (US3.4);
  - a pre-F4 fresh fixture gives `lead_time_demand_units` defined, safety and order NULL, and reason `no_p90_forecast`;
  - a pre-F4 stale fixture gives `forecast_stale` (stale wins);
  - an F4 table with one lead-window `forecast_p90` NULL gives `no_p90_forecast` for that pair only;
  - guarantee 2 holds on all fixtures (`suggested_order_qty IS NOT NULL ⇔ undefined_reason IS NULL`, and cover defined ⇔ reason NULL or `no_p90_forecast`).

### Implementation for User Story 3

- [x] T035 [US3] Complete `gold_stock_cover` in `src/pipeline/retail_pipeline.sql` (data-model §6, research R9, R16):
  - `data-model.md StockCoverRow.lead_time_demand_units` = Σ point over `stock_date + 1 … + lead_time_days` (DECIMAL(18,1));
  - `StockCoverRow.safety_stock_units` = Σ(`forecast_p90 − forecast_units`), NULL unless every lead-window day has p90;
  - `StockCoverRow.suggested_order_qty = CEIL(GREATEST(lead_time_demand_units + safety_stock_units − closing_stock, 0))` as INT, with exact one-decimal sums;
  - `StockCoverRow.undefined_reason` gains `no_p90_forecast` as the last reason, the only one with cover defined;
  - the lead-window completeness check (< `lead_time_days` days gives `no_forecast_for_pair`).
- [x] T036 [US3] Make T034 pass, together with all of `tests/pipeline/test_stock_cover.py`. Run `sqlfluff lint src`.

**Checkpoint**: `gold_stock_cover` matches contracts/pipeline-tables.md in full on the harness.

---

## Phase 7: Phase B early gate – R16 on Free Edition (Blocking for US4, US5)

**Purpose**: Keep the plan-review R16 gate (quickstart §6.3) early in Phase B, before the alert, dashboard, README and Genie tasks build on `retail_forecast_input` and `gold_stock_cover`.

**⚠️ CRITICAL**: T038 must be recorded as passed before T039–T049.

*Tick status (implement repair round 1):* T038 is not recorded. The ticks on T039 and T041–T045 are offline harness work and are provisional until T038 passes. The harness rewrites the R16 construct, so no offline test runs it as Spark would (see "Execution notes", "Offline-untested").

- [ ] T037 Deploy F4 and the F6 changes to date (T019, T028–T032, T035) to the workspace. This means `databricks bundle deploy`, or the README's manual pipeline steps. Confirm that `src/pipeline/retail_pipeline.sql` contains no direct reference to `forecast_p90` or `model_set_run_id` as columns of `gold_demand_forecast` (a `grep` check recorded in "Execution notes").
- [ ] T038 **Quickstart §6.3: upgrade path with an existing pre-F4 forecast table** (research R16 open item). Start from a `gold_demand_forecast` with the pre-F4 columns. Either it was written by the pre-F4 notebook, or recreate it with the §6.3 `CREATE OR REPLACE TABLE … AS SELECT sale_date, store_id, product_id, category, region, discount_pct, forecast_units, model_version, created_at …`. Do not re-run `00_setup.sql`; if it was re-run, check `DESCRIBE TABLE` still shows no `forecast_p90`.
  1. Run only the pipeline (`databricks bundle run retail_pipeline`). It must succeed with no unresolved-column error. `gold_stock_cover` must have 480 rows with `model_set_run_id` NULL and `undefined_reason` `no_p90_forecast` (or `forecast_stale`). The `no_p90_forecast` rows must have non-NULL `days_of_cover` and a real `below_threshold`.
  2. Run `retail_daily`. All three tasks succeed. `DESCRIBE TABLE gold_demand_forecast` shows `forecast_p90` and `model_set_run_id`, and `SELECT COUNT_IF(undefined_reason = 'no_p90_forecast'), COUNT_IF(model_set_run_id IS NULL) FROM gold_stock_cover` gives `0, 0`.

  Record the results under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`. **If `to_json(struct(f.*))` with `get_json_object` does not resolve in the Lakeflow materialized view on Free Edition, stop and report to the coordinator; the fix returns to planning. Do not switch to direct column references** (depends on T037).

**Checkpoint**: The column-tolerant read is proven on Free Edition. Downstream consumers can build on it.

---

## Phase 8: User Story 4 – Alert when any product has less than 3 days of cover (Priority: P2)

**Goal**: A shipped, locally tested alert condition query (FR-016, FR-017), and a documented workspace alert with the Free Edition outcome (FR-018).

**Independent Test**: On harness fixtures, the query returns 0 rows when every pair is ≥ 3 days. It returns exactly the lowered pair when one pair's stock is set low, and never returns undefined pairs (contracts/alert.md "Local test contract", quickstart §4).

### Tests for User Story 4 ⚠️ (write first)

- [x] T039 [P] [US4] Create `tests/pipeline/test_stock_cover_alert.py`. It runs `src/05_stock_cover_alert.sql` as-is on the harness output, with the four contracts/alert.md cases:
  1. all pairs ≥ 3 days, including one at exactly 3.00, gives 0 rows;
  2. one pair's `data-model.md StockCoverRow.closing_stock` lowered so cover < 3 gives exactly 1 row naming that store and product, with `closing_stock`, `days_of_cover`, `suggested_order_qty`, `stock_date` and `pairs_below_threshold = 1`;
  3. case 2 plus zero-forecast and missing-pair pairs gives no undefined pair in the result, and a stale variant gives 0 rows;
  4. case 2 on the pre-F4 fixture gives exactly 1 row with `suggested_order_qty` NULL.

  Also check the column order and the `days_of_cover, store_id, product_id` ordering (SC-006).

### Implementation for User Story 4

- [ ] T040 [US4] Create `src/05_stock_cover_alert.sql` (contracts/alert.md). It is a sqlfluff-clean Databricks SQL file on `workspace.retail_demo.gold_stock_cover`, filtered on `below_threshold`, with the contract columns plus `COUNT(*) OVER () AS pairs_below_threshold`, ordered by `days_of_cover, store_id, product_id`. Do not repeat the threshold in the query. Its header comment must:
  - explain how to create the alert (trigger: first row's `pairs_below_threshold > 0`, empty result = OK; daily after the job; default destination is the creator, and no destination or secret goes in the repository);
  - state that the 3-day threshold applies to `days_of_cover` as shown, rounded to 2 decimals;
  - note the Free Edition outcome from T025.
- [x] T041 [US4] Make T039 pass. Run `sqlfluff lint src` and `python -m pytest -q tests/pipeline/test_stock_cover_alert.py`.

**Checkpoint**: The alert condition is shipped and tested offline (SC-006).

---

## Phase 9: User Story 5 – Stock cover on the dashboard and in the docs (Priority: P3)

**Goal**: Dataset 11 `stock_cover_watchlist`, README and Genie documentation (FR-019, FR-020), and the remaining workspace checks with outcomes written into the README.

**Independent Test**: Run dataset 11 on harness output and check its order and columns. Check that datasets 1–10 are unchanged. Read the README and Genie sections against contracts/consumers.md (quickstart §5).

### Tests for User Story 5 ⚠️ (write first)

- [x] T042 [P] [US5] Add the dataset 11 tests to `tests/pipeline/test_stock_cover_alert.py` (plan.md Project Structure; quickstart §5):
  - extract dataset 11 from `src/03_dashboard_queries.sql` and run it on harness output;
  - check the columns `store_name, product_name, category, closing_stock, days_of_cover, suggested_order_qty, below_threshold, undefined_reason, stock_date` (+ `store_id`, `product_id`);
  - check the order `days_of_cover IS NULL, days_of_cover, store_id, product_id` (undefined last) and that there is no `LIMIT`.
- [x] T043 [P] [US5] Add a test to `tests/pipeline/test_stock_cover_alert.py` that datasets 1–10 in `src/03_dashboard_queries.sql` are textually unchanged. Compare them with the pre-F6 text, taken from `git show HEAD:src/03_dashboard_queries.sql` at implementation time and stored as a fixture under `tests/pipeline/fixtures/` (FR-019).
  - *Recorded deviation (implement repair round 1):* the fixture was not taken from `git show HEAD:`, because HEAD predates the uncommitted F4/F5 edits to datasets 5–6, so the HEAD text would not be the pre-F6 text of this working tree. It is the pre-F6 working-tree file, copied before dataset 11 was appended; with CRLF normalized it is an exact byte prefix of the current `src/03_dashboard_queries.sql`, and the test asserts that prefix.

### Implementation for User Story 5

- [x] T044 [US5] Append the "Stock page" section header and dataset 11 `stock_cover_watchlist` to the end of `src/03_dashboard_queries.sql`, exactly as in contracts/consumers.md. Leave datasets 1–10 byte-unchanged.
- [x] T045 [P] [US5] Update `genie/genie_space_setup.md` (contracts/consumers.md "Genie"):
  - add data table rows for `silver_inventory` and `gold_stock_cover`;
  - add one instruction bullet: latest date only; NULL cover has `undefined_reason`; `no_p90_forecast` means cover is valid but there is no order yet; "running out" = `below_threshold`; a stock-out = `is_stockout`, not a zero-sales day;
  - add the sample question "Which products will run out first at Palermo, and how much should we order?".
- [ ] T046 [US5] Update `README.md` per contracts/consumers.md (FR-018, FR-020; research R14):
  - Data model: the inventory files row (23 files, 335,520 rows, columns) and the "Stock and stock-outs" bullet.
  - Pipeline table: rows for `bronze_inventory`, `silver_inventory`, `stock_cover_settings` and `gold_stock_cover`.
  - The "Stock cover and suggested orders" paragraph: formulas; the threshold applied to cover as shown, rounded to 2 decimals; lead time 3 and where to change both; the undefined reasons, including `no_p90_forecast`; the p90 caveat (a conservative buffer, not an 80% interval); the second pipeline refresh (FR-015).
  - The Alert section, with the T025 outcome. If alerts are unavailable, give full-workspace instructions instead.
  - Run steps 3, 4, 10, 11 and 13, and the optional alert step.
  - The Files table (`src/05_stock_cover_alert.sql`, `data/` inventory, "Eleven dashboard datasets") and the architecture sentence.

  Keep the T022 upgrade note.
- [ ] T047 [US5] **Quickstart §6.2, fresh schema**. In a fresh schema, run `00_setup.sql`, then the pipeline before the forecast. The refresh succeeds and 480 rows show `forecast_missing`. Record this under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`.
- [ ] T048 [US5] **Quickstart §6.4, full job**. Run `databricks bundle validate`, deploy, and run `retail_daily`. All three tasks succeed. `SELECT COUNT(*), COUNT(DISTINCT stock_date), MIN(forecast_start_date = stock_date + 1) FROM gold_stock_cover` gives `480, 1, true`, and `COUNT_IF(undefined_reason = 'forecast_stale') = 0` (SC-004, FR-015). Record this under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`.
- [ ] T049 [US5] **Quickstart §6.5 and §6.6, shipped alert and dashboard**:
  - create the alert from `src/05_stock_cover_alert.sql` (on Free Edition if T025 succeeded, otherwise on a full workspace if available, or record that it was not created);
  - add dataset 11 to the dashboard and check that the 10 riskiest pairs and their orders are readable in under a minute (SC-005);
  - write the outcomes of §6.1 and §6.5 into the README Alert section in `README.md` (FR-018);
  - record both under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`.

**Checkpoint**: All user stories are complete, and the workspace checks §6.1–§6.7 are recorded.

---

## Phase 10: Polish & Cross-Cutting Concerns

- [x] T050 Run the full offline validation from quickstart §1: `python -m pytest -q --durations=5 --cov`, `ruff check .` and `sqlfluff lint src`. Confirm:
  - everything passes;
  - the coverage scope is unchanged;
  - `tests/test_generator.py` is unchanged (`git diff --stat tests/test_generator.py` empty);
  - `tests/pipeline/pipeline_harness.py` is unchanged.
  - *Recorded deviation (implement repair round 1):* `git diff --stat tests/test_generator.py` is not empty (`1 file changed, 10 insertions(+)`). The whole diff is F3's pre-existing uncommitted `test_reconcile_folders_created` hunk, present at the start of this session; F6 adds no change to the file. The intent of the bullet (F6 leaves F1's tests unchanged) is met; its literal wording is not, and this is why.
- [x] T051 Re-measure the total added CI time after Phase B against R15's ≤ ~25 s and F1's baseline, and record it under "Execution notes" in `specs/006-inventory-stock-cover/tasks.md`. Report less than about 15 s of headroom under the 1-minute pytest step as an open item (SC-007).
- [x] T052 [P] Review `README.md`, `genie/genie_space_setup.md` and the `gold_stock_cover` comment in `src/pipeline/retail_pipeline.sql` against contracts/consumers.md and contracts/pipeline-tables.md. Check the threshold wording "as shown, rounded to 2 decimals", the `no_p90_forecast` wording and the 0-based "day 0" wording.
- [x] T053 Confirm the scope guard with `git status`. The only paths changed are those in plan.md "Project Structure", plus `specs/006-inventory-stock-cover/tasks.md` execution notes. No `data/` file other than the new `data/inventory/` changed, and nothing changed under `src/04_demand_forecast.py`, `src/forecast_lib.py`, `src/02_metric_view.sql`, `src/pipeline/crm_pipeline.sql`, `.github/workflows/ci.yml`, `pyproject.toml`, the requirements files, the Odoo code, or the F1–F5 spec folders.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 Setup**: no dependencies.
- **Phase 2 Foundational**: after Phase 1. Blocks all stories.
- **Phase 3 US1 (Phase A)**: after Phase 2. Needs only F1.
- **Phase 4 Phase B entry gate**: after US1 (T023 recorded) and after F4 is merged. Blocks US2–US5.
- **Phase 5 US2**: after Phase 4.
- **Phase 6 US3**: after T030 (it extends the same view in the same file). Sequential with US2 in `src/pipeline/retail_pipeline.sql`.
- **Phase 7 R16 early gate**: after US2 and US3 (it needs `no_p90_forecast`, the placeholder and the three-task job). Blocks US4 and US5.
- **Phase 8 US4**: after Phase 7, and uses T025.
- **Phase 9 US5**: after Phase 7. T046 and T049 use the T025 and T040 outcomes. US5 can run alongside US4 except for the README alert text (T046 after T040).
- **Phase 10 Polish**: after all stories.

### Ordering decision on `00_setup.sql` and `databricks.yml`

plan.md "Phase notes" lists the placeholder and the third job task after the alert. Quickstart §6.3 step 2, however, requires `retail_daily` to run "all three tasks" inside the early gate. T031 and T032 are therefore scheduled in US2 (they serve FR-012 and FR-015), before the gate. The review requires the gate to come before the **alert, dashboard, README and Genie** tasks, and it still does. No approved artifact is changed by this.

### Within each story

- Tests are written first and must fail, then the implementation follows, then the "make pass" task.
- `src/pipeline/retail_pipeline.sql` is edited sequentially: T019 → T028 → T029 → T030 → T035.
- `README.md` is edited sequentially: T022 → T046 → T049.
- `tests/test_inventory.py` tasks T007–T012 share one file and are written in order.

### Parallel opportunities

- T002 can run alongside T001. T004 can run alongside T003; T005 follows T004 (same file).
- US1: T013 (`tests/pipeline/test_stock_cover.py`) can be written alongside T007–T012 (`tests/test_inventory.py`).
- US2: T026 can be written alongside T028 and T031/T032 (different files); T027 follows T026 in the same test file.
- US4 test T039 and US5 tests T042/T043 can be written alongside each other once Phase 7 passes (different concerns; T042/T043 share a file with T039, so merge sequentially).
- T045 (Genie) can run alongside T044 (dashboard).

---

## Parallel Example: User Story 1

```bash
Task: "T007-T012 generator inventory tests in tests/test_inventory.py (in order)"
Task: "T013 silver_inventory expectation cases in tests/pipeline/test_stock_cover.py"
```

## Parallel Example: User Story 5

```bash
Task: "T044 dataset 11 in src/03_dashboard_queries.sql"
Task: "T045 Genie rows, instruction and sample question in genie/genie_space_setup.md"
```

---

## Implementation Strategy

### MVP first (User Story 1, Phase A)

1. Phases 1–2: baseline, import guard and harness.
2. Phase 3: inventory generator, `data/inventory/`, `silver_inventory`, tests, the CI time measurement, the README upgrade note, and the **required** §6.7 workspace check.
3. Stop and validate: SC-001, SC-002 and SC-003 hold offline. `bronze_sales` did not grow on upgrade.

### Incremental delivery (Phase B, after F4 is merged)

1. Phase 4: the F4 check and the §6.1 Free Edition alert check, before any alert or README text.
2. Phases 5–6: `gold_stock_cover` cover and order, the placeholder and the job order, all harness-tested, including the pre-F4 fixture.
3. Phase 7: the R16 early gate (§6.3). Stop and report on failure, and never switch to direct column references.
4. Phase 8: the alert query and its tests.
5. Phase 9: dataset 11, README, Genie and the remaining workspace checks (§6.2, §6.4–§6.6).
6. Phase 10: full validation, the CI budget and the scope guard.

---

## Traceability

### Plan-review warnings (`reviews/plan-review.md`)

| Warning | Where addressed |
|---|---|
| R16 Free Edition gate kept early in Phase B, before the alert, dashboard, README and Genie; "do not switch to direct column references" | Phase 7 (T037, T038) blocks T039–T049; T029 forbids direct references |
| Quickstart §6.7 as an explicit Phase A task with the README note | T022 (note) and T023 (required check with the `bronze_sales` row-count stop rule); T024 requires T023 before Phase B |
| 0-based "day 0" wording | Day numbering note; T010, T012, T052 |
| Coverage of every F6 point | Tables below |

### Requirements → tasks

| Requirement | Tasks |
|---|---|
| FR-001 | T014, T008 |
| FR-002 | T017, T018, T008 |
| FR-003 | T016, T008, T010, T012 |
| FR-004 | T016, T008, T009, T012 |
| FR-005 | T016, T009, T012 |
| FR-006 (incl. a2) | T015, T016, T010, T012 |
| FR-007 | T002, T003, T014, T015, T011, T018 |
| FR-008 | T019, T013, T023 |
| FR-009 | T030, T026, T048 |
| FR-010 | T030, T035, T026, T034 |
| FR-011 | T029, T030, T026 |
| FR-012 | T029, T030, T031, T026, T027, T038, T047 |
| FR-013 | T035, T034 |
| FR-014 | T028, T027 |
| FR-015 | T032, T048, T046 |
| FR-016 | T040, T039 |
| FR-017 | T028, T040, T039 |
| FR-018 | T025, T040, T046, T049 |
| FR-019 | T044, T042, T043 |
| FR-020 | T022, T045, T046, T052 |
| FR-021 | T004–T013, T026, T027, T034, T039, T042, T043, T050 |
| SC-001 | T008 |
| SC-002 | T008, T009 |
| SC-003 | T002, T011, T020, T050 |
| SC-004 | T026, T048 |
| SC-005 | T044, T049 |
| SC-006 | T039 |
| SC-007 | T001, T021, T051 |

### Quickstart → tasks

| Quickstart | Tasks |
|---|---|
| §1 | T020, T050 |
| §2 | T007–T012 |
| §3 | T013, T026, T027, T034 |
| §4 | T039 |
| §5 | T042, T043, T052 |
| §6.1 | T025 |
| §6.2 | T047 |
| §6.3 | T037, T038 |
| §6.4 | T048 |
| §6.5, §6.6 | T049 |
| §6.7 | T022, T023 |

### Constrained fields (data-model.md) → implementing tasks

| Field | Tasks |
|---|---|
| `DailyInventoryRecord.stock_date`, `.store_id`, `.product_id` | T016, T019 (tests T008, T013) |
| `DailyInventoryRecord.opening_stock`, `.units_received`, `.units_sold`, `.closing_stock`, `.is_stockout` | T016, T017, T019 (tests T008–T013) |
| `DeliveryCycle.cycle_days`, `.phase` | T015 (test T010) |
| `StockCoverSettings.lead_time_days`, `.cover_threshold_days`, `.cover_horizon_days` | T028 (test T027) |
| `StockCoverRow.stock_date`, `.closing_stock`, `.forecast_start_date`, `.forecast_7d_units`, `.avg_daily_forecast_units`, `.days_of_cover`, `.below_threshold`, `.cover_threshold_days`, `.lead_time_days`, `.model_version`, `.model_set_run_id`, `.undefined_reason` | T030 (test T026, T027) |
| `StockCoverRow.lead_time_demand_units`, `.safety_stock_units`, `.suggested_order_qty`, `.undefined_reason` (`no_p90_forecast`) | T035 (test T034) |

---

## Execution notes

(Filled in during implementation: T001, T002, T021, T023, T024, T025, T037, T038, T047–T049, T051.)

Feature status: **offline-verified, Databricks verification pending.** All runs below are local (Windows 11, isolated Python 3.11.18 env `../work/f3-dev`, numpy 2.0.2, pandas 2.3.3, duckdb 2.0.1, ruff 0.17.8, sqlfluff 4.6.1). No Databricks, MLflow or Odoo service was used. Full details: `implementation-report.md`.

- **T001 baseline (2026-12-28, pre-F6 tree, F3–F5 uncommitted work present).** `python -m pytest -q --durations=5`: `433 passed in 46.89s`; slowest `7.48s setup tests/test_generator.py::test_runs_are_byte_identical` (F1 baseline: 4.12 s in `specs/001-ci-pipeline/tasks.md` T017, 7.39 s in `branch-review-claude-r2.md` line 55; this machine is in the 7.39 s range). `ruff check .`: `All checks passed!`. `sqlfluff lint src`: `All Finished!` (no violations). Headroom under the CI pytest step (`timeout-minutes: 1`) was already about 13 s locally before F6.
- **T002 byte reference.** `python src/01_generate_data.py ../work/f6/t002` (pre-F6 generator, including F3's uncommitted `odoo_reconcile/` folder change), then `diff -rq` of `stores/`, `products/`, `promotions/` and the 23 `sales/` files against `data/`: all identical. The dirty F3 generator change only adds empty folders, so the G4 reference is reproducible offline.
- **T003/T014–T017 re-check.** After the generator changes, `diff -rq` of the same folders against `data/` is still identical, and two runs (`g1`, `g2`) are byte-identical including `inventory/`.
- **T018.** `data/inventory/` = the 23 `inventory_YYYY_MM.csv.gz` copied from a temp default-seed run (3.0 MB). `git status --short --untracked-files=all data` shows only `data/inventory/*` as new; no existing `data/` file changed.
- **Seeded figures (T008–T010), all equal to research/quickstart §2:** 335,520 rows; 3,342 flagged days (0.996%); 3,323 zero-stock unflagged days = 3,306 sell-out days + 17 zero-sales tail days; 10 R3 skips (none on day 0); 92,561 deliveries; median gap 3 days; day 0: 3 flagged, 134 unflagged cycle days all receiving, 343 unflagged non-cycle days none receiving; opening stock > 0 on 477 pairs; units sold equal the sales files on 335,185 rows.
- **T021 / T051 CI time, first implementation run (superseded by the repair round 1 figures below).** After F6: `python -m pytest -q --durations=5` → `508 passed in 61.60s` (baseline 46.89 s, **+14.7 s**, within R15's ≤ ~25 s). F1's generator fixture setup 7.48 s → 10.67 s (two runs, +1.6 s each for the inventory build and write); `tests/test_inventory.py` setup 5.33 s (its own generator run). The F6 test files alone: `75 passed in 10.60s`. With `--cov`: `508 passed in 69.04s`. **Open item:** locally the suite now exceeds the 60 s pytest step timeout, and the pre-F6 headroom was already below 15 s (13 s). The stop rule of T021 fired; it is reported to the coordinator. CI runs on `ubuntu-latest`, where F1 measured the generator about 1.8× faster than this machine, but the CI figure must be measured on the next CI run. Changing `.github/workflows/ci.yml` or F1's tests is out of F6's scope and was not done.
- **T021 Phase A measurement (implement repair round 1, 2026-12-28; T021 unticked, open).** Both preliminary reviews found T021 ticked although its stop rule fired, with no separate Phase A figure. Measured now, on the same machine and env, after the suite-time repair below:
  - The F1 `runs` fixture (two generator runs) took 6.49 s against 7.48 s at T001. One generator process (3 runs each, `subprocess` wall time) takes 3.64–3.96 s for the pre-F6 generator (`git show HEAD:src/01_generate_data.py`) and 3.35–3.42 s now. The inventory build and write add about 1.2 s per run. Computing the sales month once, instead of a `str.startswith` filter per month, saves about 1.5 s per run with the same bytes.
  - The Phase A tests (`tests/test_inventory.py`, `tests/pipeline/test_retail_harness_smoke.py` and `test_silver_inventory_drops_bad_rows_and_counts_violations`): `37 passed in 5.89s`, or 7.01 s with `--cov`.
  - Phase A's net local cost is therefore about +4.9 s (5.89 s − 1.0 s saved in the F1 fixture). The Phase B tests (`test_stock_cover.py` without the silver case, and `test_stock_cover_alert.py`) take `40 passed in 2.75s`.
  - **Stop rule: still fired.** Before F6 the headroom under the 1-minute step was already about 13 s (46.89 s without `--cov`, so less with it). No F6 change can bring it to about 15 s. With `--cov` (the CI command), the full suite now takes 65.43 s locally, above the 60 s step. T021 stays open as an **operator/maintainer decision**: measure the step on the first `ubuntu-latest` run, then either accept the margin there, or change the step timeout or split the suite in planning. `ci.yml` and F1's tests are out of F6's scope and unchanged.
- **Suite-time repair (implement repair round 1).** Profiled with `--durations=0` (F6 files) and `cProfile` (generator). The DuckDB harness already shares one in-process DuckDB instance and gives each test its own attached in-memory database. SQL parsing takes 4 ms per test, and each pipeline build takes about 70 ms, mostly in DuckDB. The changes, with test count, assertions and per-test isolation unchanged:
  1. `src/01_generate_data.py`: the sales and inventory month keys are computed once as fixed-width strings (`to_numpy().astype("U7")`). This replaces a per-month `str.startswith` over 335,520 strings, about 1.4 s per run, and the same for `.str[:7]`. The written bytes are identical, checked by `test_runs_are_byte_identical_to_committed_data` against the committed `data/` and by F1's two-run check.
  2. `tests/pipeline/retail_harness.py`: the fixture-table column types are looked up once per forecast shape instead of on every insert.
  3. No more generator runs could be removed. F1's module-scoped `runs` fixture cannot be shared without editing F1's tests, so `tests/test_inventory.py` keeps its single module-scoped run (research R15). Its read-only fixtures were already module-scoped.

  Results: F6 files `77 passed in 8.26s` (75 tests in 10.60 s before, plus the 2 new duplicate-load tests). Full suite `510 passed in 52.90s` (61.60 s before), and `510 passed in 65.43s` with `--cov` (69.04 s before). In the final verification runs, after the tasks.md and report edits, the same commands gave `510 passed in 53.91s`, and `510 passed in 63.24s (0:01:03)` with `--cov` (coverage 100.00%). Both `--cov` runs are still above the 60 s step on this machine.
- **T030 stale-window sums (repair round 1).** data-model.md §6 (line 131) shows `forecast_7d_units` and `avg_daily_forecast_units` whenever the 7-day window is complete. The implementation had hidden them for `forecast_stale` too. The test came first: the offset-0 case of `test_stale_forecast_keeps_every_row_with_reason` now asserts `70.0` and `10.0000`, and it was seen failing (`assert None == Decimal('70.0')`). Then `show_window` was reduced to the completeness check. The offset-2 case asserts NULL, because its window misses `stock_date + 1`. Reason, NULL cover and order, and `below_threshold = FALSE` are unchanged.
- **T030 repeated input keys (repair round 1).** Defined in contracts/pipeline-tables.md: per pair, the latest-date stock row from the most recent load wins (`ingested_at` descending, then `source_file` descending, then the lower `closing_stock`). This is applied before joining, so a repeated load never adds a row or a second alert. Retail forecast uniqueness is the F4/F5 contract's guarantee 6, and F6 relies on it. Two new tests, `test_latest_stock_row_loaded_twice_gives_one_row_per_pair` (the reviewer's stock 20 at 10 a day: one row, 2.00 days, order 10, one alert row) and `test_repeated_latest_stock_load_keeps_the_most_recent_load`, were seen failing on the previous `stock` CTE (5 and 7 rows for 4 pairs) before the fix.
- **Gzip level (repair round 1).** The contract was aligned with the code: contracts/inventory-files.md now records `compresslevel: 1` and that the compressed bytes depend on the zlib build. A local finding supports this: compressing the same CSV text in one direct `GzipFile.write` gives different bytes from pandas' text-wrapper writes. `data/inventory/` was not regenerated, and the byte test still passes. T017's text (`{"method": "gzip", "mtime": 0}`) predates the amendment.
- **T011 on a mismatch (repair round 1).** `test_runs_are_byte_identical_to_committed_data` still requires identical gzip bytes. It now also compares the decompressed CSV of every month first, so a failure says either "decompressed CSV differs" (a data change) or "compressed bytes differ but the decompressed CSV is identical … zlib build" (a compressor change, not a data change). The reference files must not be replaced on CI until that message is read.
- **Test-first exception, T007–T012 (recorded).** tasks.md requires T007–T012 to fail before T014. The generator changes (T014–T017) were written before `tests/test_inventory.py`. Only T011's missing-file failure was seen before T018 added `data/inventory/`. The other US1 generator tests were never seen failing against a generator without inventory. This exception stands in the completion record. The US2–US4 test files were seen failing before their SQL existed (implementation-report.md).
- **Offline-untested (recorded, not covered by any offline test).** `tests/pipeline/retail_harness.py` rewrites `struct(<alias>.*)` → `<alias>` and `get_json_object(` → `json_extract_string(`, so the R16 read is never run as Spark runs it. DuckDB's date arithmetic (`l.stock_date + s.cover_horizon_days`, `r.forecast_start_date != l.stock_date + 1`) and decimal division (DuckDB divides decimals as DOUBLE; the fixtures avoid x.xx5 boundaries) also differ from Spark's. Only T038 and T047/T048 in a workspace cover these.
- **Tick status (repair round 1): 42/53.** T021 is unticked (above). The completion criteria of every other ticked task were checked again. Each criterion is an offline action that was run and seen (writing tests, SQL, docs, the local checks, and the recorded CLI fallback for T032). None needs a T024, T025 or T038 result: the tasks that do, T040 and T046, were already unticked, and the workspace tasks stay unticked. No further tick was removed. These tasks did start ahead of their entry gates (Phase 4, Phase 7), so the ticks on T026–T036, T039, T041–T045 and T050–T053 are **offline-verified and provisional**: if T024, T025 or T038 fails, or planning changes the CI budget (T021), they reopen. T043 and T050 now carry a recorded deviation in their own text.
- **T023 (quickstart §6.7): pending operator.** Not applicable offline. In the workspace: record `SELECT COUNT(*) FROM workspace.retail_demo.bronze_sales` and that `/Volumes/workspace/retail_demo/raw/inventory/` is absent; follow the README "Upgrading an existing workspace" order; deploy and run `retail_daily`; confirm `bronze_inventory`/`silver_inventory` have rows and the `bronze_sales` count is unchanged (stop and report if it grew). If no existing workspace is used, record here that §6.7 did not apply (tasks-review warning).
- **T024: not passed.** F4's code is present in this working tree (`src/04_demand_forecast.py` writes `forecast_p90` and `model_set_run_id`; `FORECAST_DATA_COLUMNS` and the `.saveAsTable(fq("gold_demand_forecast"))` write) but it is uncommitted, not merged into the branch base, and T023 is not recorded. Phase B code was nevertheless implemented and tested offline at the coordinator's request; the gate stays open for the operator.
- **T025 (quickstart §6.1): pending operator.** Create a Databricks SQL alert on `SELECT 1 AS pairs_below_threshold`, trigger "first row's `pairs_below_threshold` > 0", evaluate once, and record: can be created / can be evaluated / not available. Then replace the "pending verification" sentence in README "Stock-out alert" and the Free Edition paragraph of `src/05_stock_cover_alert.sql` with the outcome (finishes T040 and T046).
- **T040 and T046: implemented, not ticked.** `src/05_stock_cover_alert.sql` (sqlfluff-clean, tested by T039/T041) and every README item of T046 are written, but both tasks require the T025 Free Edition outcome in their text. They say "pending verification" until the operator records T025; then edit the one Free Edition paragraph in each file and tick them.
- **T032.** The Databricks CLI is not installed here, and no workspace may be contacted, so `databricks bundle validate` was not run; F1's CI `bundle-validate` check covers it. Local check: `yaml.safe_load(databricks.yml)` gives the tasks `refresh_pipeline` → `demand_forecast` → `refresh_stock_cover` (pipeline task on `${resources.pipelines.retail_pipeline.id}`).
- **T037 (partly): grep check done, deploy pending operator.** `grep -n "forecast_p90\|model_set_run_id" src/pipeline/retail_pipeline.sql`: the only reads of `gold_demand_forecast` are in `retail_forecast_input`, through `get_json_object(f4_json, '$.forecast_p90')` and `'$.model_set_run_id'`; other matches are columns of `retail_forecast_input` (alias `f`) or `forecast_run`, never of `gold_demand_forecast`. `tests/pipeline/test_stock_cover.py::test_forecast_is_read_only_through_retail_forecast_input` enforces this.
- **T038, T047, T048, T049: pending operator** (quickstart §6.3, §6.2, §6.4, §6.5/§6.6). The R16 gate (T038) must pass before the alert, dashboard, README and Genie work is relied on in a workspace; if `to_json(struct(f.*))` with `get_json_object` does not resolve in the Lakeflow materialized view, stop and report; do not switch to direct column references.
- **T050/T020 unchanged files.** `git diff tests/test_generator.py` is not empty, but its whole content is F3's pre-existing uncommitted hunk (`test_reconcile_folders_created`, +10 lines), identical to the session start; the file's mtime (2026-12-24) predates this work. `tests/pipeline/pipeline_harness.py` (F3, untracked) and `tests/pipeline/conftest.py` were not edited (mtimes 13:45 and 13:17 on 2026-12-28, before the first F6 artifact at 15:02). Coverage scope (`[tool.coverage.run] include`) is unchanged: 100% on `odoo/odoo_client.py` and `odoo/odoo_extract.py`.
- **T053 scope.** Changed by F6: `README.md`, `databricks.yml`, `genie/genie_space_setup.md`, `src/00_setup.sql`, `src/01_generate_data.py`, `src/03_dashboard_queries.sql` (append only), `src/05_stock_cover_alert.sql` (new), `src/pipeline/retail_pipeline.sql` (additive), `data/inventory/` (new), `tests/test_inventory.py`, `tests/pipeline/retail_harness.py`, `tests/pipeline/test_stock_cover.py`, `tests/pipeline/test_stock_cover_alert.py`, and this spec folder (`tasks.md`, `implementation-report.md`). Two test-only paths outside plan.md "Project Structure", justified as the tasks-review warning asks: `tests/pipeline/test_retail_harness_smoke.py` (T006) and `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql` (T043, pre-F6 dashboard text, following F3's `crm_pipeline_pre_f3.sql` precedent). Repair round 1 changed only paths already in this list or in plan.md "Project Structure": `src/01_generate_data.py`, `src/pipeline/retail_pipeline.sql`, `README.md`, `tests/test_inventory.py`, `tests/pipeline/retail_harness.py`, `tests/pipeline/test_stock_cover.py`, `contracts/inventory-files.md`, `contracts/pipeline-tables.md`, `tasks.md` and `implementation-report.md`. The archived reviews under `reviews/history/offline-round-1/` were not edited. Not touched by F6: `src/04_demand_forecast.py`, `src/forecast_lib.py`, `src/02_metric_view.sql`, `src/pipeline/crm_pipeline.sql`, `.github/workflows/ci.yml`, `pyproject.toml`, requirements files, Odoo code, F1–F5 spec folders (their existing diffs come from F3–F5).

## Notes

- [P] tasks touch different files or independent sections and have no dependency on incomplete tasks.
- Workspace tasks (T023, T025, T037, T038, T047–T049) are manual and are never run in CI or tests.
- Any stop rule (T002, T021, T023, T024, T038) halts the dependent tasks and is reported. The fix returns to planning, not to an ad-hoc workaround.
