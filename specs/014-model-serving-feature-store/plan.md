# Implementation Plan: Forecast Serving Endpoint with Online Features

**Branch**: `feature/F14-model-serving-feature-store` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows the F13 plan.

## Summary

After the daily forecast, a notebook writes 56 dates of model inputs per store and product to `pos_forecast_features`.
When the `serving/` bundle is deployed, the daily run ends by starting its refresh job (task `refresh_serving`); a publishing principal copies them into the shared Lakebase project, and a deploy step packages the
three champions as one feature-lookup model behind `retail-demand-forecast`. A view shows how far the online copy is behind.
The workspace path is unproven: a smoke test with nine gates comes first. Decisions: [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3 (3.9 locally, 3.11 in CI), SQL (Databricks dialect)

**Primary Dependencies**: `databricks-feature-engineering>=0.13.0` (workspace only; version pinned at the smoke test),
`mlflow>=3.1,<4`, `scikit-learn==1.6.1`, `databricks-sdk`, `psycopg` (publish readback and setup)

**Storage**: one Delta feature table, two log tables, one view; online copy in Lakebase database `workspace`, schema
`feature_store`

**Testing**: pytest and DuckDB in CI for the build, scorer, view and grants; `bundle validate`; quickstart in a workspace

**Target Platform**: Databricks Free Edition, serverless (may need a full workspace, research R11)

**Project Type**: ML serving step of an existing pipeline

**Performance Goals**: warm call under 2 s, after scale-to-zero under 10 s

**Constraints**: one Lakebase project shared with F9; never the `DEFAULT` profile; `retail_daily` still finishes on a fresh
workspace; point forecast and intervals unchanged

**Scale/Scope**: 56 rows per store and product; one small endpoint

## Constitution Check

There is no constitution. The gates are the rules of `CLAUDE.md`, checked before research and again after design.

| Rule | Result |
| --- | --- |
| Code, comments, messages and tests in English | pass |
| Per-store tables have a row filter and a region column; grants object by object | pass offline; **exception**: the online copy has no filter (below) |
| Never sum `expected_revenue` with retail revenue; B2B out of the response | pass |
| Models stay standard scikit-learn | pass; the wrapper is a pyfunc around them |
| Logic testable without a workspace | pass: `serving_lib.py` is pure pandas |
| Free Edition limits considered | open: gates S1 to S9 |

| Violation | Why needed | Simpler alternative rejected because |
| --- | --- | --- |
| Online copy without row filter | the platform serves lookups by key | no serving without it; access limited as in research R9 |
| Publisher principal in `retail-hq` | the filter applies to the publish read | otherwise nothing is published; it also gives the publisher HQ read of F9's `gold_forecast_approved` (spec FR-012 reads "no explicit grant", research R9) |

## Project Structure

```text
specs/014-model-serving-feature-store/
├── plan.md, research.md, data-model.md, quickstart.md
└── contracts/            scoring-api.md, deployment.md

src/
├── serving_lib.py                     new: window build, request checks, scoring (pandas only)
├── 08_build_feature_table.py          new: notebook, table and build log
├── 08b_publish_online_features.py     new: notebook, step=publish|deploy, pyfunc, lookup mapping
├── 08c_trigger_serving_refresh.py     new: task of retail_daily; finds the serving job by tag, runs and awaits it, or succeeds if absent (R8)
└── 05c_apply_access.sql               changed: tables, filter, view, grants
scripts/
├── f14_smoke_test.py                  new: workspace notebook, gates S1 to S9
└── f14_setup.py                       new: one-time admin setup in two phases (--phase pre, --phase post); grants MODIFY on feature_publish_log to the publisher
tests/
├── test_serving_lib.py                new: includes the deploy decision, update and skip paths, a code change forcing an update (R7), and the deploy identity check (R9)
├── test_serving_trigger.py            new: absent job succeeds, a found job is started and awaited, a failed run fails the task (R8)
├── test_serving_model.py              new: label frame has the three key columns, one row per store and product (R5)
├── test_f14_setup.py                  new: setup grants MODIFY on feature_publish_log to the publisher and nothing wider (R9)
├── test_feature_freshness_sql.py      new: endpoint_matches_online (R7): current after an 'updated' row, current after an
│                                      'unchanged' row for a new build, not current when a publish has no deploy row
└── test_access_control_sql.py         changed: new objects and job order
databricks.yml (two tasks), README.md, CLAUDE.md   changed
.github/workflows/ci.yml               changed: validates serving/ with placeholder variables (deployment contract)
serving/databricks.yml                 new: publish job and serving refresh job, principal variables without defaults (R8)
```

**Structure Decision**: the existing flat `src/` layout; logic in a library beside the notebooks, as `forecast_lib.py`.

## Design

1. **Build** (FR-002 to FR-004): the notebook reads the same four tables as `04_demand_forecast.py` and calls
   `build_panel` and `add_features`; `serving_lib.feature_window` keeps the last 56 dates and adds `feature_date`,
   `last_sales_date`, `build_id`.
2. **Publish** (FR-005, FR-012): research R2 to R4, R9, R10.
3. **Model** (FR-006 to FR-009): `serving_lib.score` does the checks of research R6, then `model_input`, `predict`,
   `round(1)` and `enforce_interval`, the same order as the daily forecast. The pyfunc in `08b` wraps it and ships
   `serving_lib.py`, `forecast_lib.py` and `calendar_constants.py` as code paths.
4. **Deploy** (FR-010, FR-016): research R7.
5. **Freshness** (FR-011): research R10.
6. **Jobs and bundles** (FR-005, FR-013): [deployment contract](./contracts/deployment.md); the `refresh_serving` task starts the `serving/` job in every daily run (research R8); `.github/workflows/ci.yml` validates `serving/`.
7. **README** (FR-014): section "Scoring the forecast from outside Databricks": `curl` recipe, request-to-lookup mapping,
   date range, errors, in-sample note for past dates, cold start, freshness commitment, shared-project prerequisite,
   removal.

## Task order and unverified items

Smoke test script and `gates.md` first (run, or recorded NOT RUN), then library and tests, notebooks, access SQL, bundle, the CI step for `serving/`,
documentation. A failed gate stops the rest until the user picks a scope; NOT RUN does not. All workspace steps go to the
Unverified section of `gates.md`, ticked `[X] NOT RUN` (FR-019).

`docs/plan.md` describes the smoke test without gates S1, S2, S3, S6 and S7; the tasks add one line there pointing to
research R11, and amend its F14 "Touches" line (feature table and endpoint are not bundle resources, deployment contract).

## Spec review warnings

| Warning | Answer |
| --- | --- |
| mapping missing from the README requirement | design item 7 |
| who moves the endpoint to a new champion | R7 |
| publishing identity and `retail_daily` without Lakebase | R8 |
| which identity logs and deploys the served model | the identity that deploys both bundles and runs `retail_daily`, in `retail-hq`; it owns the table, the logs and the champions (R5, R9); the publisher only publishes |
| FR-005, the new-champion edge case and SC-006 with a separate bundle | `refresh_serving` starts the serving job in every daily run and waits for it (R8) |
| freshness of the endpoint, and its limit | `feature_deploy_log` and `endpoint_matches_online` (R7); the view reports the window, not the champion |
| no fallback on Free Edition groups; missing gates | R11 |
| who can read the online copy | R9 |
| lag unit and online side of the view | R10 |
| implementation names in the spec | accepted, the brief fixes them |
