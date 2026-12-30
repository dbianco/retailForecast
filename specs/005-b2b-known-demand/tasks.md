---

description: "Task list for F5 B2B contracts as known future demand in the forecast"
---

# Tasks: B2B contracts as known future demand in the forecast

**Input**: Design documents from `specs/005-b2b-known-demand/` (plan.md, spec.md, research.md R1–R16, data-model.md, contracts/, quickstart.md, reviews/plan-review.md) and `docs/plan.md` F5. Accepted prior designs used as inputs, not modified: `specs/002-reliable-odoo-extractor`, `specs/003-detect-odoo-deletes`, `specs/004-forecast-prediction-intervals` (F4 is a design dependency: its contracts are accepted, its code is not in `src/` yet).

**Prerequisites**: plan.md (required), spec.md (required), research.md, data-model.md, contracts/odoo.md, contracts/crm-pipeline.md, contracts/forecast-lib.md, contracts/gold-demand-forecast.md, contracts/mlflow-tracking.md, contracts/consumers.md, quickstart.md

**Tests**: Requested. FR-022 lists the required unit tests and quickstart §2 maps them to scenarios. Characterisation tests (T005, the `test_crm_deletes.py` projection in T027) are written and pass on the unchanged code before the code they protect is edited. Every other new test is written before the code it covers and fails until that code exists.

**Organization**: Tasks are grouped by user story (spec.md US1–US4) so each story can be built and checked on its own. Branch: `nsandrin-clean` (no new branch). Commits, pushes and PRs are the operator's decision; no task requires one. `.specify/memory/constitution.md` is an unfilled template and is treated as unapproved, so no task derives gates from it. `/speckit-implement` is not part of this task list's generation and is run only when the operator decides.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: User story from spec.md (US1, US2, US3, US4)
- **[Operator]** in a description: a manual step on a local Odoo or on Databricks, outside CI, done by the operator (quickstart §3)
- **GATE** in a description: later tasks named in it must not start until it is PASS (or, where stated, explicitly recorded as open)

## Path Conventions

Single project, flat layout (plan.md Structure Decision): `odoo/`, `src/`, `src/pipeline/`, `tests/`, `tests/odoo/`, `tests/pipeline/`, `genie/`, `README.md` at the repository root. Implementation evidence goes to `specs/005-b2b-known-demand/implementation-report.md` (offline) and `specs/005-b2b-known-demand/verification/` (operator checks), both created by the tasks below.

Files that F5 must **not** change (plan.md "Not changed", research R16): `databricks.yml`, `.github/workflows/ci.yml`, `pyproject.toml`, `requirements-test.txt`, `odoo/odoo_client.py`, `odoo/docker-compose.yml`, `src/01_generate_data.py`, `src/pipeline/retail_pipeline.sql`, `src/00_setup.sql`, `src/02_metric_view.sql`, `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql`, `tests/pipeline/conftest.py`, `tests/odoo/conftest.py`, the existing `tests/fixtures/*.csv`, and everything under `specs/002-*`, `specs/003-*`, `specs/004-*` and `specs/005-b2b-known-demand/reviews/`.

## Plan-review warnings and open gates addressed by tasks

| Point (reviews/plan-review.md, plan.md "Open confirmations") | How tasks.md handles it | Task(s) |
|---|---|---|
| W1. F3 is uncommitted local work; F5 edits the same files (`src/pipeline/crm_pipeline.sql`, `odoo/odoo_extract.py`, `tests/pipeline/*`) | **GATE G0**: F5 extractor and pipeline tasks start only after F3's working-tree changes are committed or merged on `nsandrin-clean`, and the frozen `crm_pipeline_pre_f3.sql` has a recorded baseline hash. F5 also waits on the other pending dirty files it shares (`README.md`) | T001; blocks T026–T034, T046 and every README task |
| W2. `with_contracts` group wording vs FR-018 / US3-2 / SC-002 | Recorded as **Deviation D1** below; implemented as the plan defines it, and documented in the notebook output and the README so `/speckit-analyze` and readers see the interpretation | D1; T038, T039, T040 |
| W3. Summed p10/p90 is not a percentile of the total | Caveat carried into the table comment, the Genie bullet and the README: summed p10/p90 over products (and over row types) is a conservative band, not the 10th/90th percentile of the total and not an 80% interval. FR-017's `low ≤ point ≤ high` on totals still holds | T022, T023, T043 |
| W4a. The four spec defaults (R1 additive, R9 category rows, R3 28-day all-store price, R2 ongoing) have not been through `/speckit-clarify` | **GATE G2**: the status (open / confirmed / reversed) is recorded before story work; a reversal stops the affected tasks and sends the work back to `/speckit-plan` with the rework scope from plan.md | T003; final status in T057 |
| W4b. V-O1 (manual `ir.model.fields` / `ir.ui.view` creation through JSON-2 on Odoo 19 Community) unconfirmed | **GATE G1**: the V-O1 spike (plan outline step 0) runs in Phase 2, before the rest of the seed, the extractor and the pipeline. If refused, stop and escalate; only the library (US1 library tasks, US3 library tasks) may continue | T007–T009; blocks T030–T033, the live parts of T021/T038, and T047–T054 |
| F4 ordering (research R13) | **GATE G3**: if F4's tasks are in progress, F5 tasks on shared files run after F4's tasks on those files; either order works functionally | T002 |

### Deviation D1: backtest group `with_contracts` (spec FR-018 wording vs design)

- **Spec wording** (FR-018, US3-2, SC-002): groups are "stores with at least one contract active in the test window" and "stores without".
- **Design** (research R11, contracts/forecast-lib.md `b2b_backtest_comparison`, the single authoritative definition): `with_contracts` = stores with at least one row in the `b2b_known_units` output for the test window (rounded B2B units > 0 on at least one day, FR-015); `without_contracts` = every other store.
- **Cases that differ**: (a) a contract active in the window but excluded by `prepare_contracts` (for example `no_price`, `unknown_category`, `end_before_start`); (b) a contract whose daily units round to 0.0 on every test day. Under the design both put their store in `without_contracts`; under a literal reading of the spec they would be in `with_contracts`.
- **Why the design is kept**: the group is computable from the `b2b` frame alone, and SC-002's `with == without` equality is then exact by construction. A store in case (a) or (b) gets 0 B2B units, so its error with and without B2B is identical either way; only the group membership label differs. Excluded contracts stay visible through the `b2b_contracts_excluded_<reason>` counts.
- **Status**: implemented as an **interpretation of FR-018**, not a spec change. tasks.md does not edit spec.md. The operator may confirm it, or reword FR-018 / SC-002, in a later `/speckit-clarify` or `/speckit-specify` pass. Until then T057 lists D1 as an open deviation.

---

## Phase 1: Setup (gates and baselines before any change)

**Purpose**: Settle sequencing gates and record the baselines that SC-003, SC-005, SC-007 and V-F3 compare against, before anything is edited.

- [ ] T001 **GATE G0 (F3 sequencing)**: run `git status --short` and `git log --oneline -5` and confirm that F3's working-tree changes (`src/pipeline/crm_pipeline.sql`, `odoo/odoo_extract.py`, `tests/pipeline/` including `pipeline_harness.py`, `test_crm_deletes.py` and `fixtures/crm_pipeline_pre_f3.sql`, `tests/odoo/test_reconcile.py`, `specs/003-detect-odoo-deletes/`) are committed or merged on `nsandrin-clean` by the operator. Record the F3 baseline commit SHA and `git hash-object tests/pipeline/fixtures/crm_pipeline_pre_f3.sql` under "Gates" in `specs/005-b2b-known-demand/implementation-report.md` (create the file). Also list the other dirty files present at that time (today: `README.md`, `requirements-test.txt`, `src/01_generate_data.py`, `tests/odoo/conftest.py`, `tests/test_generator.py`); F5 does not edit any of them except `README.md`, whose F5 edits wait until its pending changes are committed. Until G0 is PASS, do not start T026–T034, T046 or any README task (T023, T034, T039, T044, T055); the other tasks may proceed
- [X] T002 **GATE G3 (F4 ordering, research R13)**: read `specs/004-forecast-prediction-intervals/tasks.md` and the state of `src/forecast_lib.py`, `src/04_demand_forecast.py`, `tests/conftest.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md` and `README.md`, and record in `specs/005-b2b-known-demand/implementation-report.md` whether F4 is not started, in progress or landed. If in progress, F5 tasks on those files (T010–T023, T035–T044) start only after F4's tasks on the same file are done. Record which mode the notebook tasks target: point model only (F4 absent; F4 columns omitted, FR-017 applies when F4 lands) or F4 columns present
- [X] T003 **GATE G2 (clarify defaults)**: record in `specs/005-b2b-known-demand/implementation-report.md` the status of the four spec defaults adopted by the plan: R1 additive known demand (not a model input), R9 category-level B2B rows (no product allocation), R3 28-day all-store realized net price, R2 contracts without an end date are ongoing. Status per default: `open` (proceed on the adopted default), `confirmed`, or `reversed`. If any is `reversed`, stop the affected tasks and return to `/speckit-plan` with the rework scope listed in plan.md "Open confirmations" (additive → model input reworks R1, R9, R11, FR-011–FR-013, FR-017, SC-001, SC-003; category rows → product allocation reworks R9, R10 and consumers; price window = `B2B_PRICE_WINDOW_DAYS` only; ongoing → default term changes `prepare_contracts` only)
- [X] T004 Run the offline checks of quickstart.md §1 on the unchanged tree (`ruff check .`, `sqlfluff lint src`, `python -m pytest -q --durations=5`) and record pass/fail, total suite time and the five slowest tests under "Baseline" in `specs/005-b2b-known-demand/implementation-report.md`
- [X] T005 [P] Write the seed characterisation test `test_seed_sequence_unchanged` in a new `tests/odoo/test_seed_b2b.py`: run `odoo/seed_odoo_crm.py` `main()` against a fake Odoo client (monkeypatch `OdooClient`; record every `create` payload in memory; no network) and assert the first 20 `crm.lead` payloads' `name`, `expected_revenue`, `stage_id`, `date_closed` and `tag_ids` equal recorded literals plus the total won/lost/open counts. Obtain the literals by running the test on the **unchanged** seed script and confirm it passes before T008 edits the script (research R5: the existing `rng` draws keep their order and count)
- [ ] T006 [P] [Operator] Before any F5 code reaches the workspace, run the current `src/04_demand_forecast.py` on Databricks; record the backtest metrics (`wape`, `bias` and any F4 metrics present), the dataset 5 output for the forecast weeks and the dataset 6 row count; run `CREATE TABLE workspace.retail_demo.gold_demand_forecast_f5_baseline AS SELECT * FROM workspace.retail_demo.gold_demand_forecast` (quickstart V-F3); write the values under "Baseline" in `specs/005-b2b-known-demand/verification/databricks-run.md` (create the file)

---

## Phase 2: Foundational (V-O1 spike gate and shared library constants)

**Purpose**: Confirm early that Odoo 19 Community accepts manual fields through the API (plan outline step 0, GATE G1), and add the constants that every library story uses. The library part does not depend on the spike outcome.

**⚠️ CRITICAL**: T009 (G1) must be PASS before T030–T033 and T047–T054 start. T010–T011 must be done before any US1 or US3 library task.

- [X] T007 Write `test_ensure_b2b_fields_idempotent` and `test_fields_only_flag` in `tests/odoo/test_seed_b2b.py` against the fake client: the first `ensure_b2b_fields(odoo)` call creates three `ir.model.fields` records on `crm.lead` with `state = 'manual'` (`data-model.md` §1 Opportunity contract fields.`x_b2b_category`: `ttype = 'selection'`, selection key = label, sequence 1–5 in the order Beverages, Snacks, Dairy, Household, Personal Care; .`x_contract_start`: `ttype = 'date'`; .`x_contract_end`: `ttype = 'date'`, help text from contracts/odoo.md) and one `ir.ui.view` named `crm.lead.form.b2b.contract` inheriting `crm.crm_lead_view_form`, and returns their ids; a second call creates nothing and returns the same ids; `--fields-only` exits 0, does not check for existing opportunities and creates no `crm.lead` or other record. Tests fail until T008
- [X] T008 Implement `ensure_b2b_fields(odoo) -> dict[str, int]` and the `--fields-only` flag in `odoo/seed_odoo_crm.py` per contracts/odoo.md (lookup by `model = crm.lead` and `name` first, view by name; the view arch adds the three fields in a "B2B contract" group after the expected-revenue area). Do not yet call it from the default run or change any opportunity values (that is T030). T005 and T007 pass
- [ ] T009 [Operator] **GATE G1 (V-O1 spike)**: on a fresh local Odoo 19 Community database from `odoo/docker-compose.yml` (`ODOO_URL`, `ODOO_DB`, `ODOO_API_KEY` set in the shell, never committed), run `python odoo/seed_odoo_crm.py --fields-only` twice; confirm the fields and view are created through the JSON-2 API with no module, the second run creates nothing, and the "B2B contract" group renders on an opportunity form (fix the xpath in T008 if needed). Record the result under "V-O1 spike" in `specs/005-b2b-known-demand/verification/odoo-run.md` (create the file). **If field or view creation is refused**: stop, send an escalation to the coordinator, and do not start T030–T033 or the operator checks T047–T054; the R4 fallback (a "Category: <name>" CRM tag) covers only the category and needs a coordinator decision, and the date fields have no fallback. Library tasks T010–T020 and T035–T037 may continue
- [X] T010 [P] Write `test_b2b_constants_and_features_unchanged` in a new `tests/test_b2b.py`: `f.B2B_PRICE_WINDOW_DAYS == 28`, `f.DEMAND_RETAIL == "retail"`, `f.DEMAND_B2B == "b2b"`, `f.B2B_EXCLUSION_REASONS` equals the tuple in contracts/forecast-lib.md in that order, and literal asserts that `f.FEATURES`, `f.NUMERIC`, `f.CATEGORICAL` and `f.DEFAULT_PARAMS` equal their current values (FR-011, read the literals from the unchanged `src/forecast_lib.py`). Fails until T011
- [X] T011 Add the constants `B2B_PRICE_WINDOW_DAYS`, `DEMAND_RETAIL`, `DEMAND_B2B` and `B2B_EXCLUSION_REASONS` to `src/forecast_lib.py` (contracts/forecast-lib.md Constants; `data-model.md` §3 Prepared contract exclusion reasons; §6 Forecast row.`demand_type`); `FEATURES`, `NUMERIC`, `CATEGORICAL`, `DEFAULT_PARAMS` and every `train_*` function are not edited. T010 passes

**Checkpoint**: G1 recorded (PASS or escalated), constants in place. User story work can start: US1 library always; US2 only if G0 and G1 are PASS.

---

## Phase 3: User Story 1 - Won contracts raise my store's forecast (Priority: P1) 🎯 MVP

**Goal**: Turn won contracts into daily B2B units per store, category and day, and publish them as separate B2B rows next to the unchanged retail forecast in `gold_demand_forecast`.

**Independent Test**: With hand-made contracts and the fixture sales data (`tests/test_b2b.py`), the total per (store, category, day) with contracts minus without equals the contracts' daily units on every active day (≤ 0.1), every other key is identical, and retail rows from the fixture model are identical with and without B2B input (US1-1 to US1-5, SC-001, SC-003).

### Tests for User Story 1 (write first; they fail until T017–T020)

- [X] T012 [US1] Add `category_prices` tests to `tests/test_b2b.py` (FR-002; `data-model.md` §4 Category average price.`price`, .`source`, .`window_start`, .`window_end`): realized price = Σ `net_revenue` / Σ `units_sold` over the 28 days ending on `price_end`, all stores; rows after `price_end` ignored; window bounds are `price_end − 27` … `price_end`; a category with no units in the window falls back to the mean list `unit_price` with `source = 'list'`; a non-positive realized or list value falls through to the next source; neither positive → `source = 'missing'` and `price` NaN; one row per `products.category`
- [X] T013 [US1] Add `prepare_contracts` tests to `tests/test_b2b.py` (FR-003, FR-004, FR-014; `data-model.md` §2 B2B contract.`store_id`, .`category`, .`monthly_value`, .`status`, .`active`, .`closed_date`, .`start_date`, .`end_date`; §3 Prepared contract.`effective_start`, .`effective_end`, .`price`): one test per reason in `B2B_EXCLUSION_REASONS` in check order (`not_won` covers lost, open and `active = False`), each contract counted once under its first failing reason; `Σ counts[reasons] + counts["used"] == len(opportunities)` and every key present with zeros; missing start → close date and `start_defaulted == 1`; start before close → clamped and `start_clamped == 1`; NULL end → `effective_end` NaT; start after window end and end before window start → `not_in_window`; with `cutoff` given, `closed_date > cutoff` → `after_cutoff`; FR-014: without `cutoff`, a contract whose `closed_date` is after the last sales day (= `price_end`) and whose start is in the horizon is `used`, not `after_cutoff`
- [X] T014 [US1] Add `b2b_known_units` tests to `tests/test_b2b.py` (FR-001, FR-015, US1-1, US1-3, US1-5; `data-model.md` §5 B2B known units.`sale_date`, .`store_id`, .`category`, .`b2b_units`): one contract with a known price gives V / P / days_in_month(d) on each active day; mid-month start; Nov → Dec boundary uses 30 then 31; February 2028 (29 days) and 2027 (28 days); the unrounded sum over a full calendar month = V / P; two contracts for the same store and category are summed before rounding; values rounded to 1 decimal and no row whose rounded value is 0; unique on (`sale_date`, `store_id`, `category`) and sorted by `store_id, category, sale_date`; contracts outside the window give no rows; empty input → empty frame with the same columns and dtypes
- [X] T015 [US1] Add `b2b_forecast_rows` tests to `tests/test_b2b.py` (FR-012, FR-017; `data-model.md` §6 Forecast row.`demand_type`, .`product_id`, .`discount_pct`, .`forecast_units`, .`forecast_p10`, .`forecast_p90`): `demand_type == 'b2b'`, `product_id` None, `discount_pct` NaN, `region` from `stores`, `forecast_units == b2b_units`; output columns are exactly `retail_columns` in order; `forecast_p10`/`forecast_p90` (= `forecast_units`) appear only when they are in `retail_columns`; every `run_values` entry is copied to every row; no `opportunity_id` or customer column in the output
- [X] T016 [US1] Add forecast-level tests to `tests/test_b2b.py` (US1-2, US1-4, SC-001, SC-003, FR-011): train the fixture point model on the `features` fixture's backtest split (reuse F4's `point_model` fixture from `tests/conftest.py` if T002 recorded F4 as landed; otherwise a module-scoped fixture inside `tests/test_b2b.py`, without editing `tests/conftest.py`), predict the horizon, and assert (a) retail predictions are identical with and without B2B input (the B2B functions never touch the model input or `FEATURES`); (b) with a hand-made contract for one fixture store and category, the union of retail rows and `b2b_forecast_rows` output totals per (store, category, day) minus the retail-only totals equals the B2B units within 0.1, and every other (store, category, day) total is identical. Hand-made contracts are built in the test (or in an optional new `tests/fixtures/b2b_contracts.csv`; existing fixture CSVs unchanged)

### Implementation for User Story 1

- [X] T017 [US1] Implement `category_prices(sales, products, price_end, window_days=B2B_PRICE_WINDOW_DAYS)` in `src/forecast_lib.py` per contracts/forecast-lib.md and `data-model.md` §4 Category average price.`price`, .`source`; T012 passes
- [X] T018 [US1] Implement `prepare_contracts(opportunities, stores, prices, window_start, window_end, cutoff=None)` in `src/forecast_lib.py` per contracts/forecast-lib.md, research R12 (known categories = `prices.category`) and `data-model.md` §3 Prepared contract.`effective_start`, .`effective_end`, .`price`; T013 passes
- [X] T019 [US1] Implement `b2b_known_units(contracts, window_start, window_end, decimals=1)` in `src/forecast_lib.py` per research R2 and `data-model.md` §5 B2B known units.`b2b_units` (sum unrounded per store, category and day, then round, keep > 0; `days_in_month` from each `sale_date`); T014 passes
- [X] T020 [US1] Implement `b2b_forecast_rows(b2b, stores, retail_columns, run_values)` in `src/forecast_lib.py` per contracts/forecast-lib.md and `data-model.md` §6 Forecast row.`demand_type`, .`product_id`, .`discount_pct`, .`forecast_p10`, .`forecast_p90`; T015 and T016 pass, and T010 still passes (`FEATURES` unchanged)
- [X] T021 [US1] In `src/04_demand_forecast.py` (after F4's notebook tasks if G3 says in progress): load `net_revenue` from `silver_sales` and `unit_price` from `dim_product` in addition to today's columns (panel building unchanged), load `gold_crm_opportunities` (`opportunity_id, store_id, b2b_category, expected_revenue, status, active, closed_date, contract_start_date, contract_end_date`, renamed to `data-model.md` §2 B2B contract fields); add a B2B step **right after loading and before the backtest and any model registration** (research R12, FR-016) that computes `category_prices(price_end = last sales day)`, `prepare_contracts` on the production window (last sales day + 1 … + 28, no `cutoff`, FR-014) and `b2b_known_units`; print one line per non-zero exclusion reason (opportunity ids may be printed, never written to a table); an exception stops the notebook. Log the run `final` params and metrics from contracts/mlflow-tracking.md "Run `final`" (price params for that window, `b2b_contracts_used`, `b2b_contracts_excluded_<reason>`, `b2b_contracts_start_defaulted`, `b2b_contracts_start_clamped`, `b2b_rows_forecast`, `b2b_units_forecast_total`). The live read of the new columns depends on T033 being deployed
- [X] T022 [US1] In `src/04_demand_forecast.py`: add `demand_type = 'retail'` to the retail forecast frame right after `region` (contracts/gold-demand-forecast.md column order), build B2B rows with `b2b_forecast_rows` using the retail frame's columns and the run's version, run-id and `created_at` values, and write **one** `mode("overwrite")` + `overwriteSchema=true` of the concatenated frame (no second write; an empty B2B frame writes retail rows only). Set the table comment from contracts/gold-demand-forecast.md "Table comment" (without the F4 parts if F4 is absent), adding the caveat for plan-review W3: "Summed forecast_p10 / forecast_p90 over products or row types give a conservative band, not the 10th/90th percentile of the total". Update the notebook's markdown intro to describe the B2B line
- [ ] T023 [US1] In `README.md` (after G0 for this file), add the Demand forecast paragraph **B2B contracts as known demand** per contracts/consumers.md README: the conversion rule and its assumptions (FR-001: steady daily consumption, 28-day all-store realized net category price with list-price fallback, whole value in one category, fulfilled by the serving store, start-date default and clamp to the close date, end date / ongoing), why it is added next to the model rather than learned (research R1), the two row types and how to total them, and the W3 caveat that summed p10/p90 is a conservative band, not a percentile of the total. Leave a marked placeholder for the backtest comparison numbers (filled in T055)

**Checkpoint**: US1 is complete offline: `python -m pytest tests/test_b2b.py` passes, retail rows are unchanged, and B2B rows have the contract shape. The notebook needs US2's columns for a live run.

---

## Phase 4: User Story 2 - Category and start date are structured data from Odoo (Priority: P1)

**Goal**: The category and contract dates are structured Odoo fields, set by the seed, brought in by the extractor with F2/F3 guarantees intact, and exposed on the CRM silver and gold tables.

**Independent Test**: Offline, the seed tests, extractor tests and DuckDB pipeline tests pass, and every F2/F3 test passes with unchanged assertions. On a fresh Odoo (V-O2), 100% of opportunities reach gold with a catalog category matching the name and 100% of won opportunities have `contract_start_date ≥ closed_date` (US2-1, SC-004).

**⚠️ Requires**: G0 (T001) PASS for T026–T033; G1 (T009) PASS for T030–T033.

### Tests for User Story 2 (write first)

- [ ] T024 [P] [US2] Add seed tests to `tests/odoo/test_seed_b2b.py` against the fake client (FR-008, US2-1, US2-2; `data-model.md` §1 Opportunity contract fields.`x_b2b_category`, .`x_contract_start`, .`x_contract_end`): every opportunity's `x_b2b_category` equals the category in its name (`"<customer>: <Category> monthly supply"`); every won opportunity has `x_contract_start ≥ date_closed` and `x_contract_end ≥ x_contract_start` when set; non-won opportunities have no contract dates; the guarantees from contracts/odoo.md hold (≥ 1 won contract starting in 2026-12-01 … 2026-12-28; ≥ 1 ended before 2026-11-01; `NO_ACTIVE_B2B_STORE` S07 has no contract active on any day from 2026-10-01 through 2026-12-28 and no ongoing contract; the horizon-start fallback never picks S07); `ensure_b2b_fields` runs before the first opportunity is created; T005's literals still pass. Fail until T030
- [ ] T025 [P] [US2] Add extractor tests to `tests/odoo/test_odoo_extract.py` using the existing fake client (FR-009, research R6): when `fields_get("crm.lead")` lacks any `x_*` field, `extract_model` raises `MissingOdooFields` whose message names the missing fields and `python seed_odoo_crm.py --fields-only`, before any `search_read`, with no output file, no upload and no state/watermark write, and the run logs `model_result` `status: failed` and `run_summary` `result: failed` and exits 1; an empty selection or date (`False`) is written as JSON `null` and a date as `"YYYY-MM-DD"`; `MODELS["crm.lead"]` ends with the three new fields in order. Do not edit `tests/odoo/conftest.py`. Fail until T031
- [ ] T026 [US2] In `tests/pipeline/pipeline_harness.py`, add `x_b2b_category VARCHAR, x_contract_start VARCHAR, x_contract_end VARCHAR` (nullable, existing fixture builders leave them NULL) to `FIXTURE_TABLES["bronze_odoo_crm_lead"]` (contracts/crm-pipeline.md "Test harness"); no other harness change. Requires G0
- [ ] T027 [US2] In `tests/pipeline/test_crm_deletes.py`, change only the `outputs()` helper (plus a small cached column-list helper) so it projects each `OUTPUT_TABLES` table onto the column list of the frozen pre-F3 SQL in pre-F3 order, using `Pipeline.rows(table, columns=…)`; read the lists from the golden pipeline (`SELECT * … LIMIT 0` on `PRE_F3_SQL`, cached next to `pre_f3_outputs`), not typed by hand (research R16). No assertion, fixture row or test name changes; `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql` is not modified (its hash equals the one recorded in T001). Confirm every test in the file passes on the current, not yet changed `src/pipeline/crm_pipeline.sql`. Requires G0 and T026
- [ ] T028 [US2] Create `tests/pipeline/test_crm_b2b_fields.py` on the DuckDB harness (FR-010, US2-5, research R16; `data-model.md` §1 Opportunity contract fields lakehouse columns `b2b_category`, `contract_start_date`, `contract_end_date`): (a) column guard: each output table's current columns equal the pre-F3 columns followed by exactly silver `[b2b_category, contract_start_date, contract_end_date]`, gold `[b2b_category, contract_start_date, contract_end_date, active]`, `dim_crm_customer` and `gold_store_b2b_monthly` unchanged; (b) silver and gold carry the bronze values, with dates as DATE and NULL for missing; (c) the warn-only `contract_dates_ordered` expectation flags end < start and keeps the row; (d) a won opportunity with contract fields deleted in Odoo (F3 snapshot) leaves silver and gold; (e) the category is not derived from `opportunity_name`. Fails until T032

### Implementation for User Story 2

- [ ] T029 [US2] Run `python -m pytest tests/pipeline -q` after T026–T028 and confirm that only the new `test_crm_b2b_fields.py` tests fail (expected before T032) and every F3 test passes; record the result in `specs/005-b2b-known-demand/implementation-report.md`
- [ ] T030 [US2] In `odoo/seed_odoo_crm.py` (requires G1): add the constants from contracts/odoo.md (`CONTRACT_TERMS_MONTHS`, `CONTRACT_TERM_P`, `ONGOING_SHARE`, `NEXT_MONTH_START_SHARE`, `NO_ACTIVE_B2B_STORE = "S07"`, `NO_ACTIVE_B2B_FROM = date(2026, 10, 1)`, `LATE_START = date(2027, 1, 1)`); call `ensure_b2b_fields` in the default run before creating opportunities; set `x_b2b_category` from the existing `category` variable on every opportunity (`data-model.md` §1 Opportunity contract fields.`x_b2b_category`); draw `x_contract_start` / `x_contract_end` for every won opportunity from `rng_contract = np.random.default_rng([SEED, 5])` (`data-model.md` §1 .`x_contract_start`, .`x_contract_end`), leaving every existing `rng` draw in place and order; apply research R5 in its fixed order (draws → horizon-start fallback excluding S07 → S07 override keyed on the drawn start vs 2026-10-01 → guarantee asserts); extend the summary line with contracts active in the horizon and stores without one; document the rules in the module docstring. T005, T007 and T024 pass
- [ ] T031 [US2] In `odoo/odoo_extract.py` (requires G0 and G1): append `"x_b2b_category"`, `"x_contract_start"`, `"x_contract_end"` to `MODELS["crm.lead"]` fields; add `class MissingOdooFields(Exception)` and the preflight in `extract_model` right after `fields_get`, raising before any `search_read` with the message from contracts/odoo.md, so it goes through F2's existing failure path. `normalize`, `--full`, `--reconcile`, `--approve-snapshot`, `read_ids`, `RECONCILE_MODELS` and watermark code are unchanged. T025 passes
- [ ] T032 [US2] In `src/pipeline/crm_pipeline.sql` (requires G0 and G1), per contracts/crm-pipeline.md: add `x_b2b_category STRING, x_contract_start STRING, x_contract_end STRING` to the `bronze_odoo_crm_lead` `schemaHints`; append `b2b_category`, `contract_start_date` (`CAST(x_contract_start AS DATE)`) and `contract_end_date` (`CAST(x_contract_end AS DATE)`) after `odoo_write_date` in `silver_crm_opportunities`, with the warn-only `CONSTRAINT contract_dates_ordered EXPECT (...)` and the comment addition; append `b2b_category`, `contract_start_date`, `contract_end_date`, `active` after `lost_reason` in `gold_crm_opportunities` with the comment addition. Plain `CAST` only (DuckDB harness), LT01/LT02 layout. T028 passes
- [ ] T033 [US2] Run `python -m pytest tests/odoo tests/pipeline -q` and `sqlfluff lint src`; confirm every existing F2 and F3 test passes with unchanged assertions and the new US2 tests pass; record the result in `specs/005-b2b-known-demand/implementation-report.md`
- [ ] T034 [US2] In `README.md` (after G0 for this file), add the paragraph **Odoo representation of category and contract dates** per contracts/consumers.md README and research R4/R7: options A–D (tag, product line, custom field, custom module), the choice (manual custom fields plus an inherited form view, created by `seed_odoo_crm.py`), why no custom module, the category-only tag fallback, and the rollout for a database seeded before F5 (`seed_odoo_crm.py --fields-only`, fill values, then one `odoo_extract.py --full --volume …`, with the R7 watermark known limit) (US2-4, FR-007, SC-006)

**Checkpoint**: US2 is complete offline; Odoo and Databricks checks are in Phase 7.

---

## Phase 5: User Story 3 - Proof that the B2B line helps and does no harm (Priority: P2)

**Goal**: The backtest compares error with and without B2B units for all stores, stores with contracts and stores without, with no leakage, logged in the existing `backtest` run.

**Independent Test**: On fixture test rows with a hand-made contract for one store only, `b2b_backtest_comparison` reports all groups, and the `without_contracts` group's WAPE and bias with B2B equal those without, exactly (US3-3, SC-002).

### Tests for User Story 3 (write first)

- [X] T035 [US3] Add `b2b_backtest_comparison` tests to `tests/test_b2b.py` (FR-018, US3-2, US3-3, SC-002; `data-model.md` §7 Backtest comparison groups `all`, `with_contracts`, `without_contracts`): build fixture test rows (from the `features` fixture's backtest split with a `forecast` column) and a `b2b` frame for one store; assert keys `b2b_wape_{group}_{with|without}`, `b2b_bias_{group}_{with|without}` and `b2b_stores_{group}`; `with_contracts` holds exactly the stores with a row in `b2b` (Deviation D1: a store whose only contract is excluded, or rounds to 0 units on every day, is in `without_contracts`); `b2b_wape_without_contracts_with == b2b_wape_without_contracts_without` and the same for bias, with `==`, not approx; a group with no stores has its metrics omitted, not NaN; comparison grain is store × category × day
- [X] T036 [US3] Add a no-leakage test to `tests/test_b2b.py` (US3-1, FR-018): with `cutoff` = the split's cutoff, `category_prices(price_end=cutoff)` ignores sales after the cutoff (changing them does not change the price) and `prepare_contracts(..., cutoff=cutoff)` counts contracts closed after the cutoff as `after_cutoff`, so `b2b_known_units` on the test window has no units from them

### Implementation for User Story 3

- [X] T037 [US3] Implement `b2b_backtest_comparison(test, b2b, pred_col="forecast")` in `src/forecast_lib.py` per contracts/forecast-lib.md (the single definition of `with_contracts`, Deviation D1) and `data-model.md` §7 Backtest comparison, reusing the existing `wape` and `bias`; T035 and T036 pass; T010 still passes
- [X] T038 [US3] In `src/04_demand_forecast.py` (after T021–T022; requires G1 for the live columns), after the existing retail backtest (and F4's interval metrics if present) and inside the **same** `backtest` MLflow run: compute `category_prices(price_end=cutoff)`, `prepare_contracts(..., window_start=cutoff+1, window_end=cutoff+28, cutoff=cutoff)`, `b2b_known_units` and `b2b_backtest_comparison(test, b2b)`; log the params, metrics and the `b2b_actuals_note` tag exactly as named in contracts/mlflow-tracking.md "Run `backtest`"; print the comparison table, the FR-019 note text and one line stating the group definition ("with_contracts = stores with at least one B2B units row in the test window; contracts that are active but excluded, or round to 0 units, count as without", Deviation D1); print non-zero exclusion counts. Existing metrics keep their names and values (SC-003)
- [ ] T039 [US3] In `README.md`, extend the **B2B contracts as known demand** paragraph (T023) with the backtest comparison: the three groups and their definition including Deviation D1, the metrics `b2b_wape_*` / `b2b_bias_*`, the FR-019 note that actuals are retail-only so error for stores with contracts includes the B2B units as over-forecast by construction, and the guarantee that stores without contracts are unchanged; keep the numbers placeholder for T055
- [X] T040 [US3] Record Deviation D1 in `specs/005-b2b-known-demand/implementation-report.md` under "Deviations" (spec wording, design definition, the two differing cases, status "interpretation of FR-018, open for operator confirmation"), so `/speckit-analyze` and reviewers find it without reading the code

**Checkpoint**: US1, US2 and US3 complete offline; the backtest comparison is logged in the existing run.

---

## Phase 6: User Story 4 - Planners and Genie see the B2B line (Priority: P3)

**Goal**: Every consumer of `gold_demand_forecast` makes a documented retail-only or retail-plus-B2B choice, with no double count and no silent drop.

**Independent Test**: Against a forecast table that holds B2B rows (V-C1), datasets 5 and 6 and every Genie sample question return the documented result; offline, `sqlfluff lint src` passes on the changed datasets.

- [X] T041 [US4] In `src/03_dashboard_queries.sql`, dataset 5 `actual_and_forecast_weekly` per contracts/consumers.md: add `WHERE demand_type = 'retail'` to the forecast branch, add the third `'b2b_contracts'` branch with the same columns (`SUM(forecast_units) AS units`, and with F4 `units_p10` / `units_p90`) filtered on `demand_type = 'b2b'` and grouped by week and category, keep `ORDER BY week, category, series`, and add the header comment lines (FR-020)
- [X] T042 [US4] In `src/03_dashboard_queries.sql`, dataset 6 `forecast_watchlist`: add `WHERE demand_type = 'retail'` in the subquery and the header comment `-- Retail forecast only (demand_type = 'retail'): B2B rows have no product.`; run `sqlfluff lint src` (FR-020)
- [X] T043 [P] [US4] In `genie/genie_space_setup.md` per contracts/consumers.md "Genie": update the `gold_demand_forecast` data-table row, add the B2B instruction bullet after the forecast bullet (units may be summed across `demand_type`, money never; product questions use retail only; "including business contracts" wording; no customer names), adding the W3 caveat "summed forecast_p10 / forecast_p90 is a conservative band, not a percentile of the total" if F4's columns are present, and add the sample question "How much Household demand does Cordoba Shopping have next week, including business contracts?" (US4-2, FR-021)
- [ ] T044 [US4] In `README.md`: dashboard table row "Actual vs. forecast" gains "B2B contract demand as a separate line"; the Genie paragraph gets the new sample-question count (11 with F4, 10 without) and mentions B2B demand; remove the "Use B2B in the forecast" bullet from "What's next" (contracts/consumers.md README)

**Checkpoint**: All user stories are complete offline.

---

## Phase 7: Polish, cross-cutting checks and operator verification

**Purpose**: Offline regression and scope checks, then the required manual verification (quickstart §3). Until every §3 check is PASS, F5 is reported as "offline-verified, Odoo/Databricks verification pending".

- [ ] T045 Run quickstart.md §1 (`ruff check .`, `sqlfluff lint src`, `python -m pytest -q --durations=5`) and record the result in `specs/005-b2b-known-demand/implementation-report.md` against the T004 baseline: all green, new tests add ≤ ~5 s, CI stays within F1's 5-minute budget (SC-007); no new per-file lint ignore and no new dependency
- [ ] T046 Scope check, recorded in `specs/005-b2b-known-demand/implementation-report.md`: `git status --short` and `git diff --stat` show F5 changes only in the files listed in plan.md "Source Code"; none of the "must not change" files above changed; `git hash-object tests/pipeline/fixtures/crm_pipeline_pre_f3.sql` equals the T001 value; `specs/005-b2b-known-demand/reviews/`, spec.md and the 002–004 specs are untouched
- [ ] T047 [Operator] V-O1 (final) and V-O2: on a fresh local Odoo 19 Community database run `python odoo/seed_odoo_crm.py`, open a won opportunity and check the "B2B contract" group and the printed guarantee counts; then `python odoo/odoo_extract.py --volume …`, a pipeline update, and the V-O2 query from quickstart.md; expected `category_mismatch = 0`, `won_bad_start = 0`, `starts_in_horizon ≥ 1`, `s07_active = 0` (SC-004, US2-1, US2-2). Record in `specs/005-b2b-known-demand/verification/odoo-run.md`
- [ ] T048 [Operator] V-O3: edit one opportunity's category and end date in Odoo, run an incremental extract and the pipeline; gold shows the new values and the watermark moved once (US2-3). Record in `specs/005-b2b-known-demand/verification/odoo-run.md`
- [ ] T049 [Operator] V-O4 backfill rehearsal on a pre-F5 database copy: `seed_odoo_crm.py --fields-only`, then `odoo_extract.py --full --volume …`; every model's watermark ≥ its previous value unless the record holding the previous maximum was deleted (record which case applied, research R7 known limit); the next incremental run misses no change; `crm_reconcile_snapshot_status` shows no snapshot held back by the run. Record in `specs/005-b2b-known-demand/verification/odoo-run.md`
- [ ] T050 [Operator] V-F1 and V-F2: run `src/04_demand_forecast.py` on Databricks; confirm printed exclusion counts, every `b2b_*` param and metric and the `b2b_actuals_note` tag in the `backtest` run and the `final` metrics (FR-018, FR-019); run the V-F2 query and the B2B uniqueness query from quickstart.md (drop F4 columns if F4 is absent): 13,440 retail rows, 1–1,680 B2B rows, all violation counts 0, one distinct value per version / run-id column; check the table comment explains both row types, the NULLs, totals and the summed-p10/p90 caveat. Record in `specs/005-b2b-known-demand/verification/databricks-run.md`
- [ ] T051 [Operator] V-F3: compare with `workspace.retail_demo.gold_demand_forecast_f5_baseline` (T006): 0 differences in retail `forecast_units` (SC-003); for stores with contracts, total − retail = B2B units per (store, category, day) (SC-001); print the B2B share of the total per store for the plausibility review (research R5 scale note); then drop the baseline table. Record in `specs/005-b2b-known-demand/verification/databricks-run.md`
- [ ] T052 [Operator] V-F4: `b2b_wape_without_contracts_with == b2b_wape_without_contracts_without` and the same for bias in MLflow (SC-002); note how many stores fell into each group and whether any store is in `without_contracts` only because of Deviation D1 (active but excluded, or rounded to 0). Record in `specs/005-b2b-known-demand/verification/databricks-run.md`
- [ ] T053 [Operator] V-O5: delete one won opportunity with an active contract in Odoo, run `odoo_extract.py --reconcile`, the pipeline and the forecast; it disappears from `gold_crm_opportunities` and its B2B units disappear from `gold_demand_forecast` (US2-5). Record in `specs/005-b2b-known-demand/verification/odoo-run.md`
- [ ] T054 [Operator] V-C1: run datasets 5 and 6 and every Genie sample question: every dataset returns results, dataset 5 shows three series, dataset 6 returns 20 rows identical to the T006 baseline, and the new Genie question answers with retail + B2B for Household at S05 (SC-005, US4-1). Record in `specs/005-b2b-known-demand/verification/databricks-run.md`
- [ ] T055 Fill the README backtest-comparison placeholder (T023, T039) in `README.md` with the `b2b_wape_*` / `b2b_bias_*` values for the three groups from T050, keeping the retail-only actuals note
- [ ] T056 [Operator] V-D1: time a reviewer finding the conversion rule, its assumptions and the Odoo representation decision (with the custom-module reasoning) in `README.md`; under 2 minutes (SC-006). Record in `specs/005-b2b-known-demand/verification/databricks-run.md`
- [ ] T057 Write the final status in `specs/005-b2b-known-demand/implementation-report.md`: "offline-verified" or "offline-verified, Odoo/Databricks verification pending" (list each V-check not yet PASS); the status of gates G0–G3; Deviation D1 (open or confirmed); the G2 clarify defaults still open; and that `.specify/memory/constitution.md` remains an unapproved template, so the plan's Constitution Check must be re-run once a constitution is ratified

---

## Dependencies & Execution Order

### Gates

| Gate | Task | Blocks until PASS |
|---|---|---|
| G0 F3 committed/merged | T001 | T026–T034, T046, every `README.md` task (T023, T034, T039, T044, T055) |
| G1 V-O1 spike | T009 | T030–T033 and the live parts of T021/T038, T047–T054 |
| G2 clarify defaults recorded | T003 | all story phases (recording `open` is enough to proceed; `reversed` stops the affected tasks) |
| G3 F4 ordering | T002 | F5 tasks on files F4 is editing (T010–T023, T035–T044) wait for F4's tasks on those files |

### Phase Dependencies

- **Setup (Phase 1)**: T001–T004 first; T005 and T006 in parallel with them. T005 must pass before T008.
- **Foundational (Phase 2)**: T007 → T008 → T009 (G1). T010 → T011 run in parallel with T007–T009.
- **US1 (Phase 3)**: after T011. Library tests T012–T016 → T017–T020. Notebook T021 → T022 (after G3). README T023 after G0.
- **US2 (Phase 4)**: after G0 and G1. T024, T025 in parallel; T026 → T027 → T028 → T029; then T030 (seed), T031 (extractor), T032 (pipeline) → T033; T034 after G0.
- **US3 (Phase 5)**: library part (T035–T037) after T019; notebook T038 after T022; T039 after T023; T040 any time after T037.
- **US4 (Phase 6)**: after T022 (B2B rows and `demand_type` exist); T041 → T042 (same file); T043 in parallel; T044 after T039.
- **Polish (Phase 7)**: T045–T046 after all story phases; operator checks T047 → T048 → T049, then T050 → T051 → T052 → T053 → T054 (needs US1–US4 deployed); T055 after T050; T056 after T055; T057 last.

### User Story Dependencies

- **US1 (P1)**: library independent of other stories (hand-made contracts). The live notebook run reads the gold columns from US2.
- **US2 (P1)**: independent of US1 offline; feeds US1's live run. Gated by G0 and G1.
- **US3 (P2)**: uses US1's `category_prices`, `prepare_contracts`, `b2b_known_units` and the notebook B2B step.
- **US4 (P3)**: needs B2B rows and `demand_type` from US1; README text from US3.

### Within Each User Story

- Tests are written first and fail before the code they cover (characterisation tests pass first on unchanged code).
- Library before notebook; notebook before consumers; README text after the behaviour it describes.

---

## Parallel Opportunities

- Phase 1: T005 and T006 alongside T001–T004.
- Phase 2: T010–T011 (library constants) alongside T007–T009 (seed spike).
- After Phase 2: US1 library work (T012–T020, all in `tests/test_b2b.py` / `src/forecast_lib.py`, so sequential within) can run alongside US2 (`odoo/`, `tests/odoo/`, `tests/pipeline/`, `src/pipeline/`).
- Within US2: T024 (`tests/odoo/test_seed_b2b.py`) and T025 (`tests/odoo/test_odoo_extract.py`); then T030, T031 and T032 touch different files and can run in parallel once their tests exist.
- Within US4: T043 (`genie/`) alongside T041–T042 (`src/03_dashboard_queries.sql`).

## Parallel Example: User Story 2

```bash
# Tests in different files, after G0 and G1:
Task: "T024 Seed tests in tests/odoo/test_seed_b2b.py"
Task: "T025 Extractor preflight and null tests in tests/odoo/test_odoo_extract.py"

# Implementation in different files, once their tests are written:
Task: "T030 Seed fields, rng_contract dates, S07 carve-out in odoo/seed_odoo_crm.py"
Task: "T031 Field list and MissingOdooFields preflight in odoo/odoo_extract.py"
Task: "T032 Schema hints, silver/gold columns, expectation in src/pipeline/crm_pipeline.sql"
```

## Parallel Example: User Story 1 alongside User Story 2

```bash
Task: "T012–T020 B2B library tests and functions in tests/test_b2b.py and src/forecast_lib.py"
Task: "T026–T029 Harness columns, outputs() projection and column guard in tests/pipeline/"
```

---

## Implementation Strategy

### MVP First (User Stories 1 and 2, both P1)

1. Phase 1: pass G0, record G2 and G3, take baselines.
2. Phase 2: V-O1 spike (G1) and library constants.
3. US1 library (T012–T020): validate offline with `tests/test_b2b.py`.
4. US2 (T024–T034): validate offline with `tests/odoo` and `tests/pipeline`.
5. US1 notebook (T021–T022): the B2B line reaches `gold_demand_forecast`.
6. **STOP and VALIDATE**: T045 offline; V-O2 and V-F1–V-F3 when the operator runs them.

### Incremental Delivery

1. Setup + Foundational → gates settled.
2. US1 library → offline proof of the rule (SC-001, SC-003).
3. US2 → structured fields end to end (SC-004).
4. US1 notebook → B2B rows in the table (MVP).
5. US3 → backtest comparison (SC-002).
6. US4 → consumers and Genie (SC-005).
7. Polish → operator verification, README numbers, final status.

### If G1 fails

Only US1 and US3 library tasks (T010–T020, T035–T037) continue. Send an escalation to the coordinator with the V-O1 evidence; US2, the notebook's live read and the operator checks wait for the coordinator's decision on the R4 fallback and on the dates.

---

## Notes

- [P] tasks = different files, no dependency on an incomplete task.
- Every task that implements a field constrained in data-model.md cites `data-model.md` and the `§ Entity.field`; the canonical rule lives there or in the cited contract, not in this file.
- No task modifies spec.md, `reviews/specify-review.md`, `reviews/plan-review.md` or `reviews/history/`.
- No task creates a branch, commit, push or PR; the operator decides those.
- Secrets (`ODOO_API_KEY`, Databricks tokens) are set in the shell only and never written to evidence files.
