---

description: "Task list for F14: forecast serving endpoint with online features"
---

# Tasks: Forecast Serving Endpoint with Online Features (F14)

**Input**: Design documents in `specs/014-model-serving-feature-store/`: spec.md, plan.md, research.md (R1 to R11),
data-model.md, contracts/, quickstart.md, reviews/plan-review.md

**Tests**: Included (plan "Testing"). In each phase, write the tests first and see them fail.

**Layout**: follows the F13 `tasks.md`. `.specify/` has no scripts or templates; do not reinitialise it.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/014-model-serving-feature-store`.

Rules for every task:

- Code, comments, messages and test names in English. Python stays 3.9 compatible.
- CI tests need no workspace, Spark, MLflow or `databricks-sdk`: libraries take clients as arguments, and scripts and
  notebooks import those packages only where they are used.
- No command, script or example uses the `DEFAULT` Databricks profile.
- A workspace step that was not run is listed in the "Unverified items" section of `FEATURE/gates.md` as `NOT RUN`, and
  its task is ticked `[X] NOT RUN` with a pointer to that line (FR-019). Ticking it never means it passed.
- Verify `databricks-feature-engineering`, Lakebase and serving API calls against current Databricks documentation before
  writing them; none has been tried here.

## Workspace prerequisites (for T002 and later live steps; no local task needs them)

The user or an admin provides these; without them the live steps are `NOT RUN`:

1. A named CLI profile chosen by the user.
2. The shared Lakebase project, created once by hand:
   `databricks postgres create-project retail-demo --profile <name>` (research R3).
3. The publisher and scoring service principals; the publisher is a member of `retail-hq`, the scoring principal is in
   no `retail-*` group (research R9).
4. The account groups of F7, with the person running the steps in `retail-hq`.

## Decisions taken here

| # | Point | Decision | Tasks |
| --- | --- | --- | --- |
| D1 | Plan review: the smoke test needs objects nothing creates | "Workspace prerequisites" above; T001 stays the first task | T001, T002 |
| D2 | Plan review: `FEATURES` may change while the table already exists | A test ties the `05c` columns to `FEATURES`; the README says to drop both tables and rerun | T004, T025 |
| D3 | Plan review: `docs/plan.md` amendments | T032 | T032 |
| D4 | The trigger logic of `08c` must be testable | It lives in `src/serving_lib.py` with an injected jobs client; more than one job with the tag is an error | T012, T016, T020 |
| D5 | `.env` names for the local call (FR-015) | `FORECAST_ENDPOINT_URL`, `FORECAST_ENDPOINT_TOKEN`, so no Databricks tool picks them up by itself | T003, T025 |
| D6 | `lakebase_project` in `serving/` | Default `retail-demo`; only the two principal variables have no default | T023 |

---

## Phase 1: User Story 1 - Know whether the platform can do it (P1)

**Goal**: one run says whether publish, lookup and serving work on Free Edition, or records that it was not run.

**Independent test**: read `FEATURE/gates.md`: every gate S1 to S9 has a result or `NOT RUN`.

- [X] T001 [US1] **First task.** Create `scripts/f14_smoke_test.py`, a serverless notebook (`# Databricks notebook
  source`) with widgets for catalog, schema, Lakebase project and the two principal ids, no defaults for the principals.
  It checks gates S1 to S9 of the table in `FEATURE/research.md` R11 as laid out in `FEATURE/quickstart.md` "Workspace"
  step 1, using only objects named `f14_smoke_*`, including a two-row table keyed `(k, d)` by strings, with a row filter
  and no time series designation. Each gate prints `PASS` or `FAIL` with the error; cleanup runs in a `finally`, deletes
  every scratch table, online table, model, endpoint and job, and never the project. S9 is checked both with and without
  the tagged scratch job. Add the file to `per-file-ignores` in `pyproject.toml` (E402, E501). Create
  `FEATURE/gates.md` with a top section "Unverified items" and a table of S1 to S9.
- [X] T002 NOT RUN (gates.md U1) [US1] Ask the user for a profile and the prerequisites above. If given, run the notebook as a member of
  `retail-hq`, confirm no `f14_smoke_*` object is left and the project still exists, and record each gate (command,
  output, verdict, date) and the client version to pin in `FEATURE/gates.md`. Otherwise record S1 to S9 as `NOT RUN`.
  **A `FAIL` stops all later tasks until the user chooses a scope** (R11 "If it fails"); `NOT RUN` does not stop local
  work.

## Phase 2: Foundational (blocks US2 and US3)

**Purpose**: the tables, their access rules and the window builder.

- [X] T003 [P] In `pyproject.toml` add `scripts` to pytest `pythonpath` and ruff `src`. In the root `.env.example` add
  `FORECAST_ENDPOINT_URL` and `FORECAST_ENDPOINT_TOKEN`, empty, with a one-line comment (D5).
- [X] T004 [P] Extend `tests/test_access_control_sql.py` for `pos_forecast_features`, `feature_build_log`,
  `feature_publish_log` and `feature_deploy_log`: add the first to `NOTEBOOK_TABLES`; add a contract restriction that
  means "region filter, seven groups only" and grants to the seven groups, never `account users`; allow the new
  `CREATE TABLE IF NOT EXISTS` statements; update the expected count of declared filters (13 to 14). Add a test that the
  `05c` columns of `pos_forecast_features` are exactly `forecast_lib.FEATURES` plus `feature_date`, `last_sales_date`
  and `build_id` (D2), with the types of `FEATURE/data-model.md`.
- [X] T005 [P] Add the four tables to the table of `specs/008-region-row-filters/contracts/access-matrix.md`:
  `pos_forecast_features` with the restriction of T004, applied in `05c_apply_access.sql`; the three logs chain-wide.
- [X] T006 In `src/05c_apply_access.sql` (after T004 and T005) add `CREATE TABLE IF NOT EXISTS` for the four tables, the
  `retail_can_see_region ON (region)` filter on the feature table before any grant, and the grants to the seven groups.
  Primary key and nullability per research R1. Columns, each as `data-model.md` defines it:
  - `data-model.md` pos_forecast_features.store_id, pos_forecast_features.product_id,
    pos_forecast_features.feature_date, pos_forecast_features.category, pos_forecast_features.region,
    pos_forecast_features.store_format, pos_forecast_features.lag_28, pos_forecast_features.lag_35,
    pos_forecast_features.lag_42, pos_forecast_features.lag_49, pos_forecast_features.lag_364,
    pos_forecast_features.mean_28_lag28, pos_forecast_features.mean_7_lag28, pos_forecast_features.discount_pct,
    pos_forecast_features.dow, pos_forecast_features.month, pos_forecast_features.day_of_year,
    pos_forecast_features.is_holiday, pos_forecast_features.is_xmas_peak, pos_forecast_features.last_sales_date,
    pos_forecast_features.build_id
  - `data-model.md` feature_build_log.build_id, feature_build_log.last_sales_date, feature_build_log.row_count,
    feature_build_log.built_at
  - `data-model.md` feature_publish_log.build_id, feature_publish_log.last_sales_date,
    feature_publish_log.first_feature_date, feature_publish_log.last_feature_date, feature_publish_log.row_count,
    feature_publish_log.published_at
  - `data-model.md` feature_deploy_log.build_id, feature_deploy_log.action, feature_deploy_log.model_version,
    feature_deploy_log.point_version, feature_deploy_log.p10_version, feature_deploy_log.p90_version,
    feature_deploy_log.first_date, feature_deploy_log.last_date, feature_deploy_log.code_hash,
    feature_deploy_log.deployed_at

  Extend `tests/sql_harness.py` only if DuckDB cannot run the statements.
- [X] T007 [P] Create `tests/test_serving_lib.py` with window tests over a small panel built by
  `forecast_lib.build_panel` and `add_features`: exactly 56 dates from `last_sales_date - 27` to `last_sales_date + 28`;
  one row per store, product and date, none before a store's `open_date`; values equal to those of `add_features`;
  `data-model.md` pos_forecast_features.feature_date as `YYYY-MM-DD` text; NaN lags kept.
- [X] T008 Create `src/serving_lib.py` (pandas only) with `feature_window(features, last_sales_date, build_id)` returning
  the columns of `data-model.md` `pos_forecast_features` (FR-002, FR-003; T007).

**Checkpoint**: `pytest` and `sqlfluff lint src` pass; the tables have their access rules.

## Phase 3: User Story 2 - Get a forecast from three identifiers (P1) 🎯 MVP

**Goal**: `{store_id, product_id, sale_date}` in, `{forecast_units, p10, p90}` out, refreshed by the daily run.

**Independent test**: locally, scoring a future row of the built window equals the daily forecast computed the same way
and every error of `FEATURE/contracts/scoring-api.md` is raised with no number; in a workspace, quickstart steps 2 to 7.

### Tests (write first)

- [X] T009 [US2] In `tests/test_serving_lib.py`, scoring with three small fitted pipelines: for future rows the result
  equals `04_demand_forecast.py` section 4 (`model_input`, `predict`, `round(1)`, `enforce_interval`); in-window past
  dates give `0 <= p10 <= forecast_units <= p90`; the checks of research R6 run in that order with the messages of
  `FEATURE/contracts/scoring-api.md`, including a missing field, a bad date, both window edges, a missing row (empty
  `category` and `dow`), a missing feature column, and several records where one fails; NaN lags alone are accepted.
- [X] T010 [US2] In `tests/test_serving_lib.py`, deploy helpers: `update` or `unchanged` over
  `data-model.md` demand_forecast_serving.point_version, demand_forecast_serving.p10_version,
  demand_forecast_serving.p90_version, demand_forecast_serving.first_date, demand_forecast_serving.last_date and
  demand_forecast_serving.code_hash (each alone forces an update, as does no served version); a change in any of the three
  code files changes the hash; a non-owner of the feature table is refused with the message of research R9; the publish
  readback check rejects a wrong row count, first or last date, `last_sales_date` or `build_id`.
- [X] T011 [P] [US2] `tests/test_serving_model.py`: the label frame has `store_id`, `product_id`, `sale_date` and one
  dummy label column, one row per store and product at the window's first date (research R5); the looked-up feature
  names are `FEATURES` without `store_id` and `product_id`.
- [X] T012 [P] [US2] `tests/test_serving_trigger.py` with a fake jobs client: no job tagged
  `retail_role=serving_refresh` succeeds without starting anything; a found job is started and awaited; a failed,
  cancelled or refused run raises with its message; two tagged jobs raise (D4).
- [X] T013 [P] [US2] `tests/test_f14_setup.py` with fake clients: a missing profile or `DEFAULT` exits 2; `--phase pre`
  grants nothing on the feature table or logs; `--phase post` fails (exit 1) without the feature table and otherwise
  grants the publisher `SELECT` on the feature table and `feature_build_log`, `SELECT` and `MODIFY` on
  `feature_publish_log`, and no other write (research R9).
- [X] T014 [P] [US2] In `tests/test_access_control_sql.py::test_job_order` add `build_feature_table` (after
  `apply_access`) and `refresh_serving` (after `build_feature_table`), with their notebook paths, and assert that
  `databricks.yml` names no service principal and no Lakebase object.

### Implementation

- [X] T015 [US2] In `src/serving_lib.py` add the request checks and `score` (T009; FR-006 to FR-009).
- [X] T016 [US2] In `src/serving_lib.py` add `code_hash`, the deploy decision, `check_deploy_identity`, the readback
  check, the label frame and the trigger function (T010 to T012; research R5, R7 to R10).
- [X] T017 [US2] Create `src/08_build_feature_table.py`: widgets `catalog` and `schema`; read the four tables as
  `04_demand_forecast.py` does; `build_panel`, `add_features`, `feature_window`; a new `build_id`; `INSERT OVERWRITE`
  the feature table with an explicit column list (never `overwriteSchema`, research R1); then append one row to
  `feature_build_log`.
- [X] T018 [US2] Create `src/08b_publish_online_features.py` with widget `step` and the request-to-lookup mapping of
  `FEATURE/contracts/scoring-api.md`. `publish`: `fe.get_online_store` for the project, `publish_table` with
  `publish_mode="SNAPSHOT"` to `<catalog>.feature_store.pos_forecast_features`, revoke `PUBLIC` on the Postgres schema,
  read the online copy back, and append `feature_publish_log` with the observed values only if the check passes
  (research R2 to R4, R9, R10). Pin the client version recorded by T002, else `>=0.13.0`.
- [X] T019 [US2] In `src/08b_publish_online_features.py` add `step=deploy` and the pyfunc around `serving_lib.score`
  (research R5 to R7, `FEATURE/contracts/deployment.md` "`08b` behaviour"): check table ownership first; compare the
  three `@champion` versions, published window and `code_hash` with the served version's tags; when different, log
  `demand_forecast_serving` with `FeatureLookup(lookup_key=["store_id", "product_id", "sale_date"])`, request and
  response signature only, `serving_lib.py`, `forecast_lib.py` and `calendar_constants.py` as code paths, the tags of
  `data-model.md` "Registered model", and `INVALID_PARAMETER_VALUE` for request errors; create or update endpoint
  `retail-demand-forecast` (Small, scale to zero) and wait; set `CAN_QUERY` for `retail-hq` and the scoring principal
  only, and grant that principal `SELECT` on the feature table (FR-010, FR-016). Append `feature_deploy_log` (`updated`
  or `unchanged`) only when the endpoint is verified current; otherwise fail the task and append nothing.
- [X] T020 [US2] Create `src/08c_trigger_serving_refresh.py`: call the trigger function of `serving_lib` with the SDK
  jobs client, log the outcome, fail when it raises.
- [X] T021 [US2] Create `scripts/f14_setup.py` (`--profile`, `--phase pre|post`, the two principal ids; exit codes 0, 1,
  2) per `FEATURE/contracts/deployment.md` "One-time setup" and research R9, plus any project grant T002 showed to be
  needed. A Postgres grant that needs an object not yet created is NOT applied by any step (the `publish` step only revokes `PUBLIC`): the output says that gate S6 shows whether one is needed; the departure is recorded in `gates.md`.
- [X] T022 [US2] In `databricks.yml` add `build_feature_table` and `refresh_serving` (`timeout_seconds: 3600`) to
  `retail_daily` with `catalog` and `schema` parameters, and update the header comment (T014).
- [X] T023 NOT RUN (gates.md U8) [P] [US2] Create `serving/databricks.yml` per `FEATURE/contracts/deployment.md` "Bundles" (D6), syncing
  `../src` as `stream/databricks.yml` does, with target `dev` as default and `timeout_seconds` within the caller's 3600.
  Run `databricks bundle validate` there only with a profile the user named; else record `NOT RUN`.
- [X] T024 [P] [US2] In `.github/workflows/ci.yml` add the step "Validate serving bundle" to `bundle-validate`, like the
  stream one, with all-zero placeholder ids for `publisher_service_principal` and `scoring_service_principal` and a
  comment "for validation only: never deployed".
- [X] T025 [US2] Add to `README.md` the section "Scoring the forecast from outside Databricks" (FR-014, plan design item
  7): the `curl` recipe reading `.env` (D5) with the body of `FEATURE/contracts/scoring-api.md`; three request fields
  only; the mapping table; the 56-date range anchored on the last sales day; past dates are in-sample; the errors; cold
  start; features at most one daily run behind; the shared project prerequisite; the setup and deploy order of
  `FEATURE/quickstart.md` with one deploying identity; the previous-window behaviour (research R7); removal without
  deleting the project; recreating both tables when `FEATURES` changes (D2).
- [X] T026 NOT RUN (gates.md U2 to U5) [US2] Workspace check, `FEATURE/quickstart.md` steps 2 to 7: record SC-002 to SC-005, the 20 sampled keys,
  the errors, the unauthenticated call, the permissions of both principals (FR-016) and that F9's objects are untouched
  in `FEATURE/gates.md`; otherwise record each as `NOT RUN`.

**Checkpoint**: MVP complete locally; the daily run still finishes without `serving/` deployed.

## Phase 4: User Story 3 - Trust that the served features are current (P2)

**Goal**: one view says whether the online features and the endpoint match the latest data.

**Independent test**: DuckDB tests of the view; in a workspace, quickstart step 8.

### Tests (write first)

- [X] T027 [P] [US3] `tests/test_feature_freshness_sql.py`, running the view statement of `05c` in DuckDB over stub
  `silver_sales` and logs: `data-model.md` v_feature_freshness.online_sales_date,
  v_feature_freshness.offline_sales_date, v_feature_freshness.lag_days, v_feature_freshness.unpublished_builds,
  v_feature_freshness.endpoint_build_id, v_feature_freshness.endpoint_matches_online and
  v_feature_freshness.is_current. Cases, one row each: never published; current after an `updated` row and after an
  `unchanged` row for a new build; a build without a publish (lag 1 build, even with no new date); a publish without a
  deploy row (not current); new sales without a publish.

### Implementation

- [X] T028 [US3] Add `v_feature_freshness` (chain-wide) to
  `specs/008-region-row-filters/contracts/access-matrix.md` and allow its `CREATE OR REPLACE VIEW` statement in
  `tests/test_access_control_sql.py`.
- [X] T029 [US3] In `src/05c_apply_access.sql` create the view after the tables and before the grants, then grant it to
  the seven groups (T027, T028; research R7, R10). Extend `tests/sql_harness.py` only if a function needs translating.
- [X] T030 [US3] In the F14 section of `README.md` document the query, each column, and what the view cannot see: a
  champion promoted by hand before the next deploy (research R7); after a failed publish, rerun it (research R2).
- [X] T031 NOT RUN (gates.md U6) [US3] Workspace check, `FEATURE/quickstart.md` step 8 (SC-006, and the view after one failed publish); record
  in `FEATURE/gates.md`, otherwise `NOT RUN`.

## Phase 5: Polish

- [X] T032 [P] In `docs/plan.md`, F14 entry: add one line that the smoke test also checks gates S1, S2, S3, S6 and S7
  (`FEATURE/research.md` R11); amend "Touches": no feature table or endpoint bundle resources, jobs in `serving/`
  (`FEATURE/contracts/deployment.md`). Keep the changes already in the file.
- [X] T033 [P] Update `CLAUDE.md` (commands, job task order, F14 architecture bullet, what is not verified),
  `README.md` ("Files and next steps" table) and `CONTRIBUTING.md` (serving bundle validation).
- [X] T034 Run `ruff check .`, `sqlfluff lint src` and `pytest --cov --cov-fail-under=80`; confirm with `git diff` that
  `data/`, the pipeline SQL, `src/forecast_lib.py` and `src/04_demand_forecast.py` are unchanged and that no token or
  `.env` value is in any file; record in `FEATURE/gates.md`.
- [X] T035 Check `FEATURE/gates.md` against FR-019: smoke test, publishing, endpoint, permissions, latency, freshness and
  `bundle validate` each either have recorded evidence or a `NOT RUN` line that its task points to.

---

## Dependencies & Execution Order

- T001, then T002. A failed gate stops everything after it.
- Phase 2: T003, T004, T005 and T007 in parallel; T004 and T005 → T006; T007 → T008.
- US2: needs Phase 2. T009 → T010 (same file) beside T011 to T014 → T015 → T016 → T017 → T018 → T019; T020 after T016;
  T021, T023 and T024 after their tests or contracts; T022 after T017 and T020; T025 after T019 to T023; T026 last.
- US3: needs Phase 2 only, so it can run beside US2: T027 → T028 → T029 → T030 (after T025, same file) → T031.
- Polish: after the stories.

## Parallel Examples

- Phase 2: T003, T004, T005, T007.
- US2: T011, T012, T013, T014 (tests); T023 and T024.
- US3: T027 while US2 is in progress.
- Polish: T032 and T033.

## Implementation Strategy

MVP is Phases 1 to 3: the smoke test (or its `NOT RUN` record) and the scoring path. Stop and validate there. Then US3,
which adds the freshness view, then polish. Workspace tasks (T002, T026, T031) stay `NOT RUN` until the user names a
profile and the prerequisites exist. Commit only when the owner asks.
