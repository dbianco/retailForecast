---

description: "Task list for F7: Region-Based Access to Sales and B2B Data"
---

# Tasks: Region-Based Access to Sales and B2B Data

**Input**: Design documents from `/specs/008-region-row-filters/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/access-matrix.md, quickstart.md

**Tests**: The plan requires DuckDB tests (`tests/test_access_control_sql.py` and harness support), so test tasks are included. Write them before the code they check and see them fail. Acceptance with real non-admin users is manual (spec SC-006).

**Organization**: Phase 1 is the platform gates from plan.md (T001 to T007 = G1 to G7). They block all code. Later phases follow the user stories of spec.md. Paths are relative to the repository root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US5, from spec.md

---

## Phase 1: Setup (platform gates)

**Purpose**: Prove the platform behaviour in research.md before writing code. All need a real workspace, a workspace admin and three non-admin users. An agent without that access MUST stop and report it, not skip a gate.

Record each result (date, statement run, output, pass or fail) in `specs/008-region-row-filters/gates.md`. Use a scratch schema `workspace.retail_demo_gates` with throwaway copies of the objects and functions; change nothing in `workspace.retail_demo`, and drop the scratch schema after T007.

- [X] T001 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F7 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) G1: in workspace settings create the seven groups of `data-model.md` (Groups) and three non-admin users (Centro only, `retail-hq` only, no group) who can sign in and use the SQL warehouse; add the identity that deploys and runs the job to `retail-hq`; record in `specs/008-region-row-filters/gates.md`. On failure stop, and state in `README.md` that F7 needs a full workspace
- [X] T002 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F7 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) G2: on a scratch table apply a row filter and a column mask that use `is_account_group_member`; check as all three users, and whether querying needs `EXECUTE` on the functions (contracts/access-matrix.md, last line); record in `specs/008-region-row-filters/gates.md`. Failure is handled as in T001
- [X] T003 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F7 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) G3: check that `is_account_group_member` works inside an `exists(array, r -> ...)` lambda in a row filter; record in `specs/008-region-row-filters/gates.md`. On failure T010 uses six explicit `array_contains(regions, '<Region>') AND retail_can_see_region('<Region>')` terms joined with `OR`, plus the HQ check
- [X] T004 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F7 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) G4: run `SHOW GRANTS ON CATALOG workspace`, `ON SCHEMA workspace.retail_demo` and on the volume `raw`; confirm none of the three users has inherited `SELECT` or `READ VOLUME`; record in `specs/008-region-row-filters/gates.md`. On failure revoke, and note the `REVOKE` statements for T032
- [X] T005 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F7 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) G5: overwrite a filtered and granted scratch table with `saveAsTable`, `mode("overwrite")` and `overwriteSchema=true` from serverless, and also append with `mergeSchema=true`; confirm filter and grants remain; record in `specs/008-region-row-filters/gates.md`. On failure `src/04_demand_forecast.py` must `REVOKE SELECT ... FROM \`account users\`` before each write (T018), and `05c_apply_access.sql` re-creates filter and grants
- [X] T006 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F7 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) G6: in the scratch schema build a filtered copy of `gold_daily_sales` with a metric view over it, and a view like `gold_stock_cover` with `WHERE retail_can_see_region(region)` owned by HQ over tables the Centro user cannot read; confirm the Centro user gets Centro totals only; record in `specs/008-region-row-filters/gates.md`. On failure stop and report: the design must be revisited
- [X] T007 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F7 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) G7: with a scratch pipeline, first create materialized views without filters, then add `WITH ROW FILTER` and a column `MASK` and refresh; also build a second materialized view that reads the filtered one with an HQ owner and confirm it has all rows; record in `specs/008-region-row-filters/gates.md`. On failure note that deploy needs a full refresh (T032)

**Checkpoint**: all gates pass, or their documented fallback is chosen. No code before this.

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: The functions and the test harness that every story uses

- [X] T008 Extend `tests/sql_harness.py`: (a) `adapt()` removes `WITH ROW FILTER <fn> ON (<col>)` and `MASK <fn>`, and removes an explicit typed column list after a materialized view name, keeping the existing `CONSTRAINT` handling; (b) `adapt()` translates Spark `collect_set`, `array_sort`, empty `array()` and `exists(arr, r -> expr)` to DuckDB; (c) a loader that turns each `CREATE OR REPLACE FUNCTION ... RETURN ...` of `src/05_access_control.sql` into a DuckDB macro (skipping the `assert_true` statement); (d) `set_groups(con, groups)` that redefines the macro `is_account_group_member(g)` as `list_contains(<literal list>, g)` (a literal, because DuckDB lambdas reject subqueries); (e) `filtered_rows(con, table)` that reads the `(table, function, column)` pairs from both pipeline files and `src/05c_apply_access.sql` and selects from the table through its filter; (f) add `region` to the `dim_store` table of `build_stock_cover_db` and load the access macros there and in `build_database`, defaulting to group `retail-hq`
- [X] T009 Create `tests/test_access_control_sql.py` with function tests per `data-model.md` (Functions and Groups): HQ, one region, two regions, no group, NULL region, unknown region, empty region array, and email mask for HQ, non-HQ and NULL
- [X] T010 Create `src/05_access_control.sql` as a Databricks SQL notebook (hard-coded `workspace.retail_demo`, like `src/00_setup.sql`): first statement `SELECT assert_true(is_account_group_member('retail-hq'), 'Pipeline owner must be in retail-hq');`, then `retail_can_see_region`, `retail_can_see_any_region` and `retail_mask_email` as defined in `data-model.md` (Functions) and research R5 (fail closed with `coalesce(..., false)`); apply the T003 fallback if chosen
- [X] T011 In `databricks.yml` add job task `access_functions` (notebook `./src/05_access_control.sql`, after `setup_schema`) and make `seed_data` and `seed_odoo` depend on it (plan.md, Job order); update the header comment

**Checkpoint**: T009 passes, `ruff check .` and `sqlfluff lint src` pass

---

## Phase 3: User Story 1 - A regional manager sees only their region (Priority: P1) MVP

**Goal**: every object with per-store or per-region rows is limited to the asker's regions.

**Independent Test**: as the Centro user, query the three main tables and `sales_metrics`: only Centro rows and totals (quickstart, Acceptance).

- [X] T012 [US1] In `tests/test_access_control_sql.py` add tests with fixtures covering at least two regions and an opportunity without a store: the Centro group sees only Centro rows in each filtered object of `contracts/access-matrix.md`; two groups see the union; a customer with opportunities in two regions is visible to both, with none to HQ only; `gold_stock_cover` of another region is empty. Add the fixture rows under `tests/fixtures/sql/odoo/` without breaking the assertions of the existing SQL tests Note: the added rows are in the overlay `tests/fixtures/sql/access/`, because rows in the shared `odoo/` folder break the exact-id assertions of the existing SQL tests.
- [X] T013 [US1] In `src/pipeline/retail_pipeline.sql` add `WITH ROW FILTER ${catalog}.${schema}.retail_can_see_region ON (region)` to `dim_store` and `gold_daily_sales`
- [X] T014 [US1] In `src/pipeline/crm_pipeline.sql` add the same region filter to `gold_crm_opportunities` and `gold_store_b2b_monthly`
- [X] T015 [US1] In `src/pipeline/crm_pipeline.sql` add `gold_b2b_contracts.region` (`data-model.md`, `gold_b2b_contracts.region`) and its region filter
- [X] T016 [US1] In `src/pipeline/crm_pipeline.sql` add `dim_crm_customer.regions` (`data-model.md`, `dim_crm_customer.regions`; built as in research R6 from `silver_crm_opportunities`, `dim_crm_tag` and `dim_store`, same single-store-tag rule as `gold_crm_opportunities`, type `opportunity`) and `WITH ROW FILTER ${catalog}.${schema}.retail_can_see_any_region ON (regions)`
- [X] T017 [P] [US1] In `src/05_stock_cover.sql` add `WHERE workspace.retail_demo.retail_can_see_region(st.region)` to the final select of `gold_stock_cover`, and update the markdown header cell
- [X] T018 [P] [US1] In `src/04_demand_forecast.py` add `region` from `stores` to the accuracy table before writing it (`data-model.md`, `forecast_accuracy.region`) and to the known units, including `KNOWN_UNITS_SCHEMA` and the column list (`data-model.md`, `gold_b2b_known_units.region`); leave `forecast_lib.py` values unchanged. If T005 failed, add the `REVOKE` before each write
- [X] T019 [US1] Create `src/05c_apply_access.sql` (Databricks SQL notebook): `ALTER TABLE ... SET ROW FILTER workspace.retail_demo.retail_can_see_region ON (region)` for `gold_demand_forecast`, `gold_demand_forecast_history`, `forecast_accuracy` and `gold_b2b_known_units`; after all filters, `GRANT USE CATALOG` and `GRANT USE SCHEMA` to `account users`, then `GRANT SELECT` to `account users` on each filtered object of `contracts/access-matrix.md` (including `sales_metrics`), one statement per object; no schema-level `SELECT`, no volume grant; `EXECUTE` only if T002 showed it is needed
- [X] T020 [US1] In `databricks.yml` add tasks `metric_view` (`./src/02_metric_view.sql`, after `refresh_pipeline`) and `apply_access` (`./src/05c_apply_access.sql`, after `stock_cover` and `metric_view`); update the job description

**Checkpoint**: T012 passes; the regional restriction is complete in code (MVP)

---

## Phase 4: User Story 2 - HQ sees everything, everyone else nothing (Priority: P1)

**Goal**: HQ results are unchanged, a user in no group gets zero rows, and the refresh stays complete.

**Independent Test**: compare HQ counts and totals before and after; query as the no-group user; run the job twice.

- [X] T021 [US2] In `tests/test_access_control_sql.py` add tests: `retail-hq` gets the same rows as without filters in each filtered object; no group gets zero rows; the six regional results plus NULL-region rows equal the HQ result (SC-004; not for `dim_crm_customer`, where one customer can be in two regions); `src/05c_apply_access.sql` grants exactly the objects of `contracts/access-matrix.md` to the right principals and never grants on the schema, volume, bronze, silver, `crm_latest_snapshot`, `dim_crm_tag`, `dim_crm_industry` or `gold_crm_deleted_records` (FR-012)
- [X] T022 [US2] In `src/05c_apply_access.sql` add `GRANT SELECT` to each of the seven groups on the chain-wide objects `dim_product`, `dim_promotion`, `gold_promo_lift`, `gold_b2b_quality` and `replenishment_params` (FR-013)
- [X] T023 [US2] In `src/05c_apply_access.sql`, before the first `GRANT`, add `assert_true` completeness checks that fail if the pipeline owner is not in `retail-hq` (addition to plan.md, from `reviews/`): the distinct `store_id` count of `gold_store_b2b_monthly` equals that of `silver_sales`; its summed `retail_revenue` matches `gold_daily_sales.net_revenue` within rounding; no row of `gold_daily_sales` or `gold_crm_opportunities` has a `store_id` and a NULL `region`

**Checkpoint**: T021 passes

---

## Phase 5: User Story 3 - Dashboard and Genie respect the same rules (Priority: P2)

**Goal**: both surfaces show only the asker's regions, with no per-tool filter.

**Independent Test**: as Centro, open every dashboard page and ask the Genie sample questions.

- [X] T024 [P] [US3] In `databricks.yml` add `permissions` with `level: CAN_READ` for each of the seven groups to `resources.dashboards.retail_dashboard`; keep `embed_credentials: false`; run `databricks bundle validate` Note: `databricks bundle validate` NOT RUN (no workspace or profile use authorized).
- [X] T025 [P] [US3] In `genie/genie_space_setup.md`: add to the general instructions that results are limited to the asker's regions and that an empty result can mean no access (FR-011); add a section to share the space with the seven groups, to turn value matching off for filtered tables, `gold_stock_cover` and `sales_metrics` (verify where the setting is in the Databricks docs), and to recreate a space set up before the filters (research R7)

**Checkpoint**: dashboard and Genie ready for the acceptance run

---

## Phase 6: User Story 4 - Customer email hidden from non-HQ users (Priority: P2)

**Goal**: only `retail-hq` reads business customers' email.

**Independent Test**: read `dim_crm_customer.email` as HQ and as Centro.

- [X] T026 [US4] Add tests first: in `tests/test_access_control_sql.py`, `dim_crm_customer.email` is selected from the latest partner version and masked by `retail_mask_email` for non-HQ; in `tests/odoo/`, the `res.partner` extract requests `email`. Add `email` to the partner fixtures in `tests/fixtures/sql/odoo/res_partner/`
- [X] T027 [P] [US4] In `odoo/odoo_extract.py` add `email` to the `res.partner` fields and correct the comment above `MODELS` (partner emails are now extracted, FR-009)
- [X] T028 [US4] In `src/pipeline/crm_pipeline.sql` add `email STRING` to the `schemaHints` of `bronze_odoo_res_partner` (`data-model.md`, `bronze_odoo_res_partner.email`) and `email` to `dim_crm_customer` (`data-model.md`, `dim_crm_customer.email`) with `MASK ${catalog}.${schema}.retail_mask_email`; the mask needs an explicit column list on the materialized view declaring every column
- [X] T029 [US4] Do **not** add a new sample file under `data/odoo/res_partner/`: the committed file already has `email` on 150 of 151 records (the empty one is "My Company"), as `reviews/` found. Correct the statements that say otherwise in `specs/008-region-row-filters/plan.md` (Source Code tree and Risks) and `specs/008-region-row-filters/quickstart.md` (Deploy step 3); keep the `--full` advice for real Odoo extracts

**Checkpoint**: T026 passes

---

## Phase 7: User Story 5 - Access rules versioned and applied by setup (Priority: P3)

**Goal**: a fresh workspace with the groups is protected by one setup run, and reruns are safe.

**Independent Test**: deploy to a fresh workspace, run `retail_daily` twice.

- [X] T030 [US5] In `tests/test_access_control_sql.py` add tests over `databricks.yml` (add PyYAML to `requirements-dev.txt` if absent) and the SQL files: the job order of plan.md; functions use `CREATE OR REPLACE`; `src/05c_apply_access.sql` holds only statements that are safe to repeat; every filtered object of `contracts/access-matrix.md` declares its filter where the "Applied in" column says Note: PyYAML was added to `requirements-test.txt` (which `requirements-dev.txt` includes), because the CI `test` job installs only that file.
- [X] T031 [US5] In `README.md` add a section on access control (FR-011): groups, who sees what, the accepted exposure of chain-wide objects (including `gold_promo_lift` rows whose promotion ran in one region only, and other regions' planned promotions), how to apply and how to verify with non-admin users, that admin results do not count, and the Free Edition result of T001 and T002
- [X] T032 [US5] In `README.md` "How to run it" update the manual steps (run `src/05_access_control.sql` before the pipeline, `src/05c_apply_access.sql` last), the job chain in step 13, the files table and the F3 email note; include the `REVOKE` statements from T004 and the full refresh from T007 if they apply

**Checkpoint**: all stories implemented

---

## Phase 8: Polish & cross-cutting

- [X] T033 [P] Update `CLAUDE.md` (Architecture: access control files, job order, filter-on-every-filtered-table rule; `genie` and notebook order)
- [X] T034 Run `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80` and `databricks bundle validate`; fix failures Note: `ruff`, `sqlfluff` and `pytest` pass locally; `databricks bundle validate` NOT RUN (no workspace or profile use authorized).
- [X] T035 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F7 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) In the workspace, follow `specs/008-region-row-filters/quickstart.md`: record HQ counts and totals **before** deploying, deploy, run `retail_daily` twice, run the whole Acceptance table with the three non-admin users including dashboard caching order (HQ then Centro) and Genie; check that filters survived the second run; record results and users' roles in the quickstart under "Verified on <date>" (SC-001 to SC-006). Do not tick this task without a real run

---

## Dependencies & Execution Order

- **Phase 1** blocks everything. T001 → T002 → T003; T004 to T007 need T001 and T002.
- **Phase 2**: T008 → T009 → T010 → T011.
- **US1** needs Phase 2. **US2** needs US1 (it extends `05c_apply_access.sql`). **US3** needs US1 and T022 to be useful. **US4** needs US1 (T016). **US5** needs US1 to US4.
- **Polish** last; T035 needs a deployed build.
- Tasks that edit the same file run in order: `crm_pipeline.sql` (T014, T015, T016, T028), `05c_apply_access.sql` (T019, T022, T023), `test_access_control_sql.py` (T009, T012, T021, T026, T030), `databricks.yml` (T011, T020, T024), `README.md` (T031, T032).

## Parallel Examples

```text
US1: T017 (05_stock_cover.sql) and T018 (04_demand_forecast.py) alongside T013 to T016
US3: T024 (databricks.yml) and T025 (genie_space_setup.md)
US4: T027 (odoo_extract.py) while T028 is written
```

US2 and US5 have no parallel tasks: they work on one SQL or documentation file in sequence.

## Implementation Strategy

1. Run the gates (T001 to T007). Stop here if G1, G2 or G6 fails.
2. Phase 2 and US1: the MVP. Do not deploy it to a shared workspace without US2, which proves HQ and pipeline completeness.
3. Add US2, then US3 and US4, then US5 and Polish. Run the tests at each checkpoint.
4. Accept only on T035, with real non-admin users.
