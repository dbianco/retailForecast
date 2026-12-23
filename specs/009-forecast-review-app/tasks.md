---
description: "Task list for F9: forecast review and approval app"
---

# Tasks: Forecast Review and Approval App

**Input**: design documents in `specs/009-forecast-review-app/`: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md), [reviews/plan-review.md](./reviews/plan-review.md)

**Tests**: included (research.md "Testing", CI coverage gate of 80%, `docs/plan.md` asks for tests per task). Write each story's tests first and see them fail.

**Rules for every task**: source, comments, logs and test names in English; Python 3.9-compatible; bound parameters in all SQL; no secrets in the repository; paths are relative to the repository root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: different file from the other [P] tasks of the phase and no dependency on an unfinished task
- **[US1]–[US4]**: user story of spec.md

---

## Phase 1: Setup (workspace gates)

**Purpose**: research.md and `docs/plan.md` ("Free Edition check") block implementation until these pass. **No task after T009 starts before T009 is done.**

**Who and with what**: T001 is the coordinator's. T002–T008 need a workspace CLI profile chosen by the user (never auto-selected), the user's approval to create resources, a workspace admin to create the `retail-*` groups, and two non-admin test users in different region groups plus one user in no `retail-*` group. An agent cannot run the signed-in-user checks alone.

- [X] T001 (Confirmed by the coordinator on 2026-12-21; recorded in spec.md) Coordinator: confirm or change SC-001 (95% of warm loads), FR-003 (every region-group member may approve) and FR-007 (B2B shown beside, never added); record the answers under "Assumptions" in `specs/009-forecast-review-app/spec.md`
- [X] T002 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) User/admin: provide the profile, create the groups `retail-hq` and `retail-region-{amba,centro,cuyo,noa,patagonia,costa}` and the test users, put the deployer and job identity in `retail-hq`, and deploy and run the current bundle from `main` so `dim_store` has its row filter; record profile name and setup (no tokens, no emails) in a new "Gate results" section of `specs/009-forecast-review-app/research.md`
- [X] T003 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) Create a throwaway trial bundle in `specs/009-forecast-review-app/spike/` (own `databricks.yml` with one `postgres_projects` project without `prevent_destroy`, one `postgres_catalogs` entry, one app with `user_api_scopes`, `postgres` and `sql_warehouse` resources, and one serverless job), following contracts/deployment-and-sync.md; do not touch the root `databricks.yml`
- [X] T004 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) Run gate G1 with the trial app in `specs/009-forecast-review-app/spike/`: with the forwarded user token, a non-admin regional user gets only their regions from `dim_store`; try scope `sql:restricted-query` first, then `sql`; record the scope that works in `specs/009-forecast-review-app/research.md`
- [X] T005 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) Run gate G4 in the same trial app (`is_account_group_member` is true for a member under user authorization) and the deferred F7 gates G1–G7 of `specs/008-region-row-filters/research.md`; record results in `specs/009-forecast-review-app/research.md`
- [X] T006 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) Run gate G2 with the trial bundle: the app's service principal connects to Lakebase and creates a schema, table, view and trigger; record the exact resource, branch, database and endpoint field names and whether `databricks bundle validate` (CLI 1.32.0, as in CI) accepts them in `specs/009-forecast-review-app/contracts/deployment-and-sync.md`
- [X] T007 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) Run gate G3 with the trial bundle: a serverless job reads a view owned by the app's service principal through the registered catalog. Also record (a) the statement that refreshes the catalog metadata so a newly created view is visible at once (check the Databricks docs), and (b) that a regional user and a no-group user are **denied** `SELECT` on both the table and the view in that catalog; write results to `specs/009-forecast-review-app/research.md`
- [X] T008 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) Run gate G5: `INSERT ... WHERE NOT EXISTS` into a table with a row filter as the `retail-hq` job identity; record the result in `specs/009-forecast-review-app/research.md`
- [X] T009 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) Destroy the trial resources (check that this frees the single Lakebase project of Free Edition), delete `specs/009-forecast-review-app/spike/`, and record the verdict in `specs/009-forecast-review-app/research.md`. If G1, G2 or G3 failed: state in `README.md` that F9 needs a full workspace, add no F9 resource to the root `databricks.yml`, and stop and report to the coordinator before any later task. If G3 found unfiltered records readable, stop and report too

**Checkpoint**: G1–G5 recorded as passed.

---

## Phase 2: Foundational (blocking prerequisites)

- [X] T010 [P] Update `specs/009-forecast-review-app/contracts/review-service.md` for the plan-review findings: the `request_id` lookup runs right after the store check and before the week check (a retry after a new forecast run returns the saved record), and a unique violation on `request_id` returns the stored record instead of `LineChanged`/`AlreadyApproved`
- [X] T011 [P] Create `apps/forecast_review/requirements.txt` with exact pins of `streamlit`, `databricks-sql-connector`, `databricks-sdk` (>=0.81) and `psycopg[binary,pool]`
- [X] T012 [P] Configure tooling: add `apps/forecast_review` to `pythonpath`, coverage `source` (omit `apps/forecast_review/app.py`) and ruff `src` in `pyproject.toml`; add the `psycopg[binary,pool]` pin of T011 to `requirements-test.txt`
- [X] T013 [P] In `.github/workflows/ci.yml`, give the `test` job (same job name) a `postgres:17` service container with a health check and set `REVIEW_TEST_DSN`
- [X] T014 Create `apps/forecast_review/schema.sql`, idempotent: schema `forecast_review`, table `change_record` with every column, check, unique constraint and index of data-model.md, and its triggers. Implements data-model.md `Change record.id`, `Change record.request_id`, `Change record.store_id`, `Change record.region`, `Change record.category`, `Change record.week_start`, `Change record.version`, `Change record.action`, `Change record.original_value`, `Change record.new_value`, `Change record.model_value`, `Change record.model_low`, `Change record.model_high`, `Change record.reason`, `Change record.forecast_run_id`, `Change record.created_by`, `Change record.created_at`, plus the partial unique index for approve, the "no row after an approve / consecutive version" insert trigger and the `UPDATE`/`DELETE`/`TRUNCATE` rejection
- [X] T015 Add Postgres fixtures in `tests/forecast_review/conftest.py`: skip when `REVIEW_TEST_DSN` is unset, apply `schema.sql` twice (under its advisory lock) to a clean schema per test; and write `tests/forecast_review/test_schema.py` covering every rule of T014 with direct SQL, including approve-then-insert and two approvals of one line
- [X] T016 [P] Create `apps/forecast_review/review_service.py` skeleton: user context (user name, allowed stores), line and record dataclasses, the errors `NotSignedIn`, `NotAllowed`, `InvalidInput`, `AlreadyApproved`, `LineChanged`, `Unavailable`, and the two repository interfaces (lakehouse, change store) from contracts/review-service.md; and in-memory fakes in `tests/forecast_review/fakes.py`

**Checkpoint**: schema tests pass on a real Postgres; `ruff check .` passes.

---

## Phase 3: User Story 1 - Review next week's forecast (Priority: P1) 🎯 MVP

**Goal**: a signed-in planner sees, per category, forecast, low, high, B2B units, status and history for their stores only.

**Independent test**: as a regional user, open one store; each category value equals the weekly sum of `gold_demand_forecast`; another region's store returns nothing; a user in no group sees "you have no stores".

### Tests

- [X] T017 [P] [US1] Write `tests/forecast_review/test_review_read.py` for `list_stores`, `list_weeks`, `get_lines`: no stores; forbidden and unknown store give the same `NotAllowed`; only weeks with all 7 dates, earliest first; no forecast or no complete week; status, current value and version derived from records as in data-model.md "Review line"; history order; database error gives `Unavailable`
- [X] T018 [P] [US1] Write `tests/forecast_review/test_lakehouse.py` with a fake SQL connection: values are bound parameters; a week is the sum of daily `forecast_units`, `forecast_p10`, `forecast_p90`, `b2b_units` by category (join `dim_product` only if the forecast row has no `category`); the user name is `current_user()`; a user with no visible store triggers no other table query (they have no grant on chain-wide tables)

### Implementation

- [X] T019 [P] [US1] Implement `apps/forecast_review/lakehouse.py`: SQL warehouse connection with the forwarded user token (import the Databricks packages inside the connect function so tests need neither), `current_user()`, visible stores from `dim_store`, reviewable weeks and weekly aggregates of `gold_demand_forecast` with `run_id` and region; catalog, schema and warehouse from env vars
- [X] T020 (Field names from the docs and SDK, not from T006: see gates.md) [P] [US1] Implement `apps/forecast_review/change_store.py`: connection pool to Lakebase with short-lived tokens from `generate_database_credential` (field names as recorded in T006), run `schema.sql` at start under an advisory lock, and read the records of a store and week
- [X] T021 [US1] Implement `list_stores`, `list_weeks`, `get_lines` in `apps/forecast_review/review_service.py` (depends on T019, T020 interfaces)
- [X] T022 [US1] Implement `apps/forecast_review/app.py` (screen only): user context resolved from the forwarded token on each interaction, store and week pickers, one row per category with model value, low–high labelled "approximate, wider than a weekly interval", B2B units, current value, status and history; messages for no stores, no reviewable week, data store waking up or unavailable, and expired token (ask to reload); 60-second per-session cache of forecast reads only, keyed by user
- [ ] T023 (OPEN: only `app.yaml` is written; the `databricks.yml` resources wait for the gates, see gates.md) [US1] Add `apps/forecast_review/app.yaml` (Streamlit start command) and, in the root `databricks.yml`, `postgres_projects.forecast_review` (`prevent_destroy: true`) and `apps.forecast_review` as in contracts/deployment-and-sync.md with the field names from T006, including `CAN_USE` for the seven `retail-*` groups

**Checkpoint**: deploy, `databricks bundle run forecast_review`, run the independent test.

---

## Phase 4: User Story 2 - Adjust a value with a reason (Priority: P1)

**Goal**: a validated adjustment is stored as a new record with user, time, original and new value.

**Independent test**: adjust one value with a reason, reload, read the line's history.

### Tests

- [X] T024 [P] [US2] Write `tests/forecast_review/test_review_adjust.py`: the check order of contracts/review-service.md (as amended by T010); values -1, 1.5, 100001 and blank or 501-character reason refused with nothing stored; 0, 100000 and 500 characters accepted; `original_value` is the previous current value; store, region, category and user come from the server, not the request; stale `shown_version` or `shown_run_id` gives `LineChanged`; repeated `request_id` returns one record, also after a new forecast run
- [X] T025 [P] [US2] Write `tests/forecast_review/test_change_store_write.py` (real Postgres): insert and read back; concurrent writers of one version give one record and `LineChanged`; concurrent identical `request_id` returns the stored record to both; a failed transaction reports `Unavailable` and stores nothing; quotes in a reason are stored literally

### Implementation

- [X] T026 [US2] Add the insert to `apps/forecast_review/change_store.py`: one transaction, bound parameters, map unique and trigger violations to `LineChanged`/`AlreadyApproved`, and `request_id` conflicts to the stored record
- [X] T027 [US2] Implement `adjust` in `apps/forecast_review/review_service.py`, re-reading user and allowed stores and bypassing the forecast cache; fields follow data-model.md `Change record.new_value`, `Change record.reason`, `Change record.original_value`, `Change record.request_id`, `Change record.version`
- [X] T028 [US2] Add the adjust form to `apps/forecast_review/app.py`: one `request_id` per form, shown version and run id sent back, warning when the value is outside low–high (still allowed), warning showing both model values when the current one differs from the one at the last adjustment, reload message on `LineChanged`

**Checkpoint**: US1 and US2 independent tests pass.

---

## Phase 5: User Story 3 - Approve and lock the week (Priority: P1)

**Goal**: an approved store-category-week records value, user and time and cannot change.

**Independent test**: approve a line, then try to edit and approve it again from the screen, through the service and with direct SQL.

- [X] T029 [P] [US3] Write `tests/forecast_review/test_review_approve.py`: approve open and adjusted lines; approved value is the adjusted value, else the model value rounded half up (x.5 goes up), also above 100000; adjust or approve after approval gives `AlreadyApproved` and changes nothing; a new forecast run leaves the recorded approved and model values; stale version or run gives `LineChanged`
- [X] T030 [US3] Implement `approve` in `apps/forecast_review/review_service.py` with `decimal` `ROUND_HALF_UP` (not `round`); fields follow data-model.md `Change record.action`, `Change record.new_value`, `Change record.reason`, `Change record.model_value`
- [X] T031 [US3] Add the approve button to `apps/forecast_review/app.py`; show no editing controls for approved lines

**Checkpoint**: US1–US3 independent tests pass; `pytest --cov --cov-fail-under=80` passes.

---

## Phase 6: User Story 4 - Approved numbers in the lakehouse (Priority: P2)

**Goal**: approved lines appear exactly once in `gold_forecast_approved`, filtered by region.

**Independent test**: approve an adjusted line, run `retail_sync_approvals` twice, query as HQ and as a regional user.

### Tests

- [X] T032 [P] [US4] Write `tests/forecast_review/test_approved_view.py` (real Postgres): one row per approve record, unapproved lines absent, latest adjust supplies `latest_reason`, `adjusted_by`, `adjusted_at`, column names equal the target table's except `synced_at`
- [X] T033 [P] [US4] Write `tests/test_approval_sync_sql.py` (DuckDB through `tests/sql_harness.py`): inserts only missing (`store_id`, `category`, `week_start`), second run inserts 0, existing rows unchanged, missing source view succeeds with a message, missing catalog or any other error fails
- [X] T034 (The `sync_approvals` job-order expectation is not added: it needs T039, which is open) [P] [US4] Extend `tests/test_access_control_sql.py`: add `gold_forecast_approved` to `NOTEBOOK_TABLES`, raise the declared-filter count from 11 to 12, allow `CREATE TABLE IF NOT EXISTS workspace.retail_demo.gold_forecast_approved` among the repeatable statements, and expect task `sync_approvals` depending on `apply_access` in `test_job_order`; add its row (filtered, applied in `05c_apply_access.sql`) to `specs/008-region-row-filters/contracts/access-matrix.md`

### Implementation

- [X] T035 [US4] Add view `forecast_review.approved_line` to `apps/forecast_review/schema.sql`; output columns follow data-model.md `Approved forecast.store_id`, `Approved forecast.region`, `Approved forecast.category`, `Approved forecast.week_start`, `Approved forecast.model_value`, `Approved forecast.forecast_p10`, `Approved forecast.forecast_p90`, `Approved forecast.approved_value`, `Approved forecast.was_adjusted`, `Approved forecast.latest_reason`, `Approved forecast.adjusted_by`, `Approved forecast.adjusted_at`, `Approved forecast.approved_by`, `Approved forecast.approved_at`, `Approved forecast.forecast_run_id`
- [X] T036 [P] [US4] In `src/05c_apply_access.sql`: `CREATE TABLE IF NOT EXISTS workspace.retail_demo.gold_forecast_approved` (all data-model.md "Approved forecast" columns, including `Approved forecast.synced_at`), then `SET ROW FILTER ... ON (region)` with the other filters, then `GRANT SELECT ON TABLE` to `account users`; update the header comment
- [X] T037 [P] [US4] Create `src/approval_sync_lib.py` with the insert-only SQL (`INSERT ... SELECT ... WHERE NOT EXISTS`, setting `Approved forecast.synced_at` from data-model.md; key `Approved forecast.store_id`, `Approved forecast.category`, `Approved forecast.week_start`) and the source-view-missing check
- [X] T038 (No refresh statement was recorded because T007 did not run: see gates.md) [US4] Create notebook `src/06_sync_approvals.py` (widgets for catalog, schema, review catalog): refresh the catalog metadata with the statement recorded in T007 before looking for the view, run `approval_sync_lib`, print source and inserted row counts
- [ ] T039 (OPEN: waits for the gates, see gates.md) [US4] In `databricks.yml`: variable `review_catalog` (default `retail_review`), `postgres_catalogs.forecast_review`, job `retail_sync_approvals` (`max_concurrent_runs: 1`, queue enabled) and task `sync_approvals` (`run_job_task`, after `apply_access`) in `retail_daily`; no grant on the registered catalog

**Checkpoint**: all four independent tests pass.

---

## Phase 7: Polish and cross-cutting

- [X] T040 [P] Update `README.md`: architecture, setup, who can do what, app restart after 24 hours, the sync (daily and on demand), how to verify, the gate results, and the two exceptions to F7 (Lakebase records are filtered by the app; the registered catalog holds unfiltered records and has no grants) (FR-019)
- [X] T041 [P] Update `CLAUDE.md` (app, sync, job order, tests needing `REVIEW_TEST_DSN`) and `CONTRIBUTING.md` (running Postgres tests locally, as in quickstart.md)
- [X] T042 [P] Add to `specs/009-forecast-review-app/quickstart.md` a check row: a regional user and a no-group user cannot query `<review_catalog>.forecast_review.change_record` or `approved_line`
- [X] T043 (done 2026-12-23: Local block on a private Postgres 17, 1155 passed, 11 skipped, coverage 95.97%; `databricks bundle validate --profile DEFAULT` OK for targets `dev` and `open`, read-only; no secret found in `apps/forecast_review/` or `databricks.yml`) Run the "Local" block of `specs/009-forecast-review-app/quickstart.md` plus `databricks bundle validate --profile <PROFILE>`, and check that no secret is in `apps/forecast_review/` or `databricks.yml` (FR-014)
- [X] T044 (NOT RUN: no live Databricks workspace step in the implement environment; deferred to the first F9 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007 and F8 T011/T013/T025; ticked by coordinator decision, see gates.md) With the user's approval and test users, run every "Workspace" check of `specs/009-forecast-review-app/quickstart.md` (SC-001 to SC-006) and record the results, including anything not run, in `specs/009-forecast-review-app/research.md`

---

## Dependencies and execution order

```text
Gates (T001–T009) → Foundational (T010–T016) → US1 → US2 → US3 → US4 → Polish
```

- Inside Phase 1, in order; T004–T008 share the trial bundle.
- T014 before T015. T016 before the story tests.
- **US1** needs only Foundational. **US2** needs US1 (lines, screen). **US3** needs US2 (shared write path T026). **US4** needs US3 for its end-to-end test; T032–T037 need only Foundational and can be built alongside US1–US3 (T035 shares `schema.sql`, so not at the same time as another schema change).
- Within a story: tests, then implementation. `review_service.py`, `change_store.py`, `app.py` and `databricks.yml` are shared across stories, so their tasks are sequential.

## Parallel examples

- Foundational: T010, T011, T012, T013 together
- US1: T017 and T018, then T019 and T020
- US2: T024 and T025
- US3: only T029 is marked; the other two tasks follow it
- US4: T032, T033, T034 together; then T036 and T037

## Implementation strategy

1. **Gates first**. A failure in G1–G3 ends the work with a README note; there is no fallback that weakens FR-002.
2. **MVP**: Phases 1–3 (read-only review, region-safe).
3. Add US2, then US3: together they are the audit trail that orders need.
4. Add US4 and Polish. Commit after each task or logical group.
