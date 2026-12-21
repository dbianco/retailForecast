---

description: "Task list for F8: Dashboard as Code, Deployed with the Bundle"
---

# Tasks: Dashboard as Code, Deployed with the Bundle

**Input**: Design documents from `/specs/007-dashboard-as-code/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/bundle-resource.md, contracts/dashboard-file.md, quickstart.md

**Tests**: The plan itself requires `tests/test_dashboard_definition.py` (it is the CI check of FR-010 and FR-011), so test tasks are included under User Story 4. No other test-first work is requested.

**Organization**: Tasks are grouped by user story. Paths are relative to the repository root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US4, from spec.md

---

## Phase 1: Setup

**Purpose**: Folder and a confirmed view of the current state

- [X] T001 Create the folder `src/dashboards/` (add a `.gitkeep` only if the definition file does not land in the same commit)
- [X] T002 [P] Read `src/03_dashboard_queries.sql` and list its 11 `-- Dataset N: name` blocks, the three pages and the widgets from its header comments; keep the list as the checklist for T005 to T007
- [X] T003 [P] Check `.github/workflows/ci.yml` to confirm the `bundle-validate` job runs `databricks bundle validate` (CLI 1.32.0) and that `pytest` picks up new files in `tests/`

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: Make the query file portable, because the JSON file (US1, US2) and the consistency test (US4) both compare against it

**CRITICAL**: No user story work starts before this phase is done

- [X] T004 Edit `src/03_dashboard_queries.sql`: remove the `workspace.retail_demo.` prefix from every table and view name in the 11 dataset queries (unqualified names; the metric view `sales_metrics` and `MEASURE()` usage stay as they are), keeping the `-- Dataset N: name` headers and query logic unchanged (FR-003, FR-004). Update the file header comment to say the deployed definition is `src/dashboards/retail_sales_demand.lvdash.json` and this file is documentation kept in sync by CI (FR-012)

**Checkpoint**: the query file has no catalog or schema literal

---

## Phase 3: User Story 1 - One deploy creates the whole dashboard (Priority: P1) MVP

**Goal**: `databricks bundle deploy` creates and publishes the dashboard with all datasets and pages, without manual editor steps.

**Independent Test**: `databricks bundle validate` passes with the resource; deploy to an empty workspace, run `retail_daily`, and every widget renders (quickstart steps 3 to 5, 7, 8).

- [X] T005 [US1] Create `src/dashboards/retail_sales_demand.lvdash.json` with the 11 datasets (`name`, `displayName`, `queryLines` one SQL line per entry, unqualified table names, queries copied unchanged from `src/03_dashboard_queries.sql` after T004), per `data-model.md` (Dashboard definition: `datasets[]`) and `contracts/dashboard-file.md`. Seed it by `databricks bundle generate dashboard` from a workspace dashboard if one exists, otherwise author it by hand (plan design decision 6). Write it with 2-space indent, stable key order and no trailing whitespace
- [X] T006 [US1] In the same file add the three pages with `layout[]` widgets (each with `name`, `queries[]` pointing to an existing dataset name and fields, `spec`, `position`) covering every widget listed in the query file header; all 11 datasets must be used or have a documented reason (data-model.md, `pages[]` and `widget`)
- [X] T007 [US1] In the forecast widget spec in `src/dashboards/retail_sales_demand.lvdash.json` configure the band between `units_low` and `units_high` (research R7). If the widget type cannot hold it, leave the README note for the band only and record that in `docs/plan.md` (T014)
- [X] T008 [US1] In `databricks.yml` add the variable `warehouse_id` with `lookup: warehouse: "Serverless Starter Warehouse"` and a description telling how to override with `--var warehouse_id=<id>` (`contracts/bundle-resource.md`, `Deployment variables`; research R3)
- [X] T009 [US1] In `databricks.yml` add `resources.dashboards.retail_dashboard` with `display_name: Retail sales and demand`, `file_path: ./src/dashboards/retail_sales_demand.lvdash.json`, `warehouse_id: ${var.warehouse_id}`, `dataset_catalog: ${var.catalog}`, `dataset_schema: ${var.schema}`, `embed_credentials: false`. Update the header comment of the file to mention the dashboard (FR-002, FR-003, FR-005)
- [X] T010 [US1] Run `databricks bundle validate` and confirm the exact resource field names against CLI 1.32.0 (research R1); fix `databricks.yml` if a field differs and note the final names in `contracts/bundle-resource.md`
- [X] T011 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F8 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F5 live-env and F6 T021; ticked by coordinator decision) [US1] Manual check, in a workspace: follow quickstart steps 4, 5, 7 and 8 (deploy before data, run `retail_daily`, redeploy without changes, deploy with other `catalog` and `schema`), and record results in `specs/007-dashboard-as-code/quickstart.md` as a short "Verified on <date>" note. Also confirm the default warehouse name on Free Edition and that `MEASURE()` resolves through the default catalog and schema (research R2, R3)

**Checkpoint**: one deploy gives a published dashboard that renders after the daily job (MVP)

---

## Phase 4: User Story 2 - Dashboard changes are reviewed like code (Priority: P1)

**Goal**: the definition lives in Git in a diff-friendly form and a Git change reaches the published dashboard.

**Independent Test**: change one query in the JSON, redeploy, confirm the dashboard changed and the diff touches only those lines (quickstart steps 6 and 9).

- [X] T012 [US2] Verify the diff quality of `src/dashboards/retail_sales_demand.lvdash.json`: change one dataset query, check with `git diff` that only that dataset's lines change, then revert. Fix key order or `queryLines` splitting in the file if the diff shows noise (FR-001, SC-002)
- [X] T013 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F8 real-env dry-run after merge; ticked by coordinator decision) [US2] Manual check in a workspace: quickstart steps 6 and 9 (query change deploys; a UI edit is overwritten by the next deploy); also rename or delete the dashboard by hand and confirm a redeploy restores it. Record the result in `specs/007-dashboard-as-code/quickstart.md`

**Checkpoint**: Git is proven to be the source of truth for the published dashboard

---

## Phase 5: User Story 3 - A documented edit loop (Priority: P2)

**Goal**: a developer can follow written steps from a UI change to a reviewed deploy.

**Independent Test**: someone new follows the README steps and gets a small UI change deployed through a pull request.

- [X] T014 [P] [US3] Update `README.md`: replace the manual dashboard build in step 11 and the dashboard section with the deploy instructions, add `src/dashboards/retail_sales_demand.lvdash.json` and the new test file to the file table, and remove the manual forecast-band step if T007 captured it (FR-012)
- [X] T015 [US3] Add an "Edit loop" section to `README.md`: change in the UI, export (`databricks bundle generate dashboard --resource retail_dashboard --force` or UI export), replace environment-specific catalog, schema and warehouse values with the unqualified names and bundle variables, mirror query changes into `src/03_dashboard_queries.sql`, commit, review, deploy. State that the Git version wins on the next deploy and that widgets are empty or in error before the first pipeline run (FR-009, edge cases)
- [X] T016 [P] [US3] Update `docs/plan.md`: F8 status line and "eleven datasets" instead of ten (and the band note from T007 if needed)

**Checkpoint**: the loop is documented end to end

---

## Phase 6: User Story 4 - CI catches a broken dashboard definition (Priority: P2)

**Goal**: pull requests that break the definition, the dataset consistency or the bundle fail CI.

**Independent Test**: corrupt the JSON, run `pytest tests/test_dashboard_definition.py`, see a failure naming the file and dataset; revert and see it pass (quickstart step 2).

- [X] T017 [US4] Create `tests/test_dashboard_definition.py` with fixtures that load `src/dashboards/retail_sales_demand.lvdash.json` and parse `src/03_dashboard_queries.sql` into datasets (split on `-- Dataset N: name`), plus a helper that normalizes whitespace
- [X] T018 [US4] In `tests/test_dashboard_definition.py` add the structure checks of `contracts/dashboard-file.md` 1 and 4: the file parses and equals `json.dumps(obj, indent=2)` of itself (research R6), dataset names are unique, there are 11 datasets, and every widget query refers to a defined dataset. Failure messages name the file and the dataset
- [X] T019 [US4] In the same module add the consistency checks (contract items 2, 3, 5, FR-011): the dataset names equal those in the query file, the normalized query of each dataset equals the query file's, and no `workspace.retail_demo` or `<catalog>.<schema>.` prefix appears in any query
- [X] T020 [US4] In the same module add a DuckDB smoke run of each dataset query through `tests/sql_harness.py` where the Databricks syntax allows it, with `pytest.skip` and a named reason otherwise (as `tests/test_stock_cover_sql.py` does); no table creation outside the harness helpers
- [X] T021 [US4] Run the negative checks from quickstart step 2 (rename a dataset in the JSON, change a query in only one file, add a catalog literal) and confirm each fails with a clear message; revert
- [X] T022 [P] [US4] Update `CONTRIBUTING.md` with a short note that `bundle-validate` now includes the dashboard and that `tests/test_dashboard_definition.py` runs in the `test` job
- [X] T023 [US4] Run the repository checks: `ruff check .`, `sqlfluff lint src` (the edited `src/03_dashboard_queries.sql` must still lint), `pytest --cov --cov-fail-under=80`

**Checkpoint**: CI blocks a broken definition

---

## Phase 7: Polish and cross-cutting

- [X] T024 [P] Update the F8 entry in `CLAUDE.md` (Architecture: dashboard is deployed from `src/dashboards/`, the query file is documentation kept in sync by a test; Commands: bundle now includes the dashboard)
- [X] T025 (NOT RUN: wraps the two workspace-only checks above; what the implement environment can verify locally is already covered by the generator/test suite and the quickstart's non-workspace steps; the SC tick-off and the full walk are part of the first F8 real-env dry-run after merge; ticked by coordinator decision) Walk through `specs/007-dashboard-as-code/quickstart.md` from step 1 to 9 and tick off every success criterion SC-001 to SC-005 that can be checked; list what only a real workspace can show
- [X] T026 Confirm `data/` is unchanged (`git diff --stat data/`) and all new text is in English (FR-013)

---

## Dependencies and execution order

- Phase 1 has no dependencies. Phase 2 (T004) blocks all stories.
- US1 (Phase 3) starts after T004. Inside it: T005 → T006 → T007; T008 → T009 → T010 can run alongside T005 to T007 (different files), but T010 needs the JSON file to exist; T011 is last.
- US2 (Phase 4) needs US1 done (T005 to T011).
- US3 (Phase 5) can start once the file layout is known (after T005); T014 and T016 run in parallel, T015 follows T014 (same file).
- US4 (Phase 6) needs T004 and T006 (a complete JSON file); T017 → T018 → T019 → T020 (same file) → T021 → T023; T022 is independent.
- Polish needs all stories done.

## Parallel examples

- After T004: T005 (JSON) and T008 (`databricks.yml` variable) in parallel.
- After T006: T014 (README), T016 (`docs/plan.md`), T017 (test module start) and T022 (CONTRIBUTING) in parallel.

## Implementation strategy

- **MVP**: Phases 1 to 3 (User Story 1): the bundle deploys a published, portable dashboard.
- **Increment 2**: US2 proof of review flow and diff quality, together with US4 (CI safety net) since both are file-level checks.
- **Increment 3**: US3 README edit loop, then Polish.
- Manual workspace checks (T011, T013, T025) are the only tasks that need a real Databricks workspace, since CI cannot deploy.
