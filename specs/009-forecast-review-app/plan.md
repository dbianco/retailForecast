# Implementation Plan: Forecast Review and Approval App

**Branch**: `feature/F9-F10-planner-app-and-health-writeback` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

## Summary

A Streamlit Databricks App shows the weekly forecast per store and category, reading the lakehouse as the signed-in user so F7 row filters decide what each planner sees. Adjustments and approvals are appended to one Lakebase table whose constraints enforce the lock. The database is registered as a read-only catalog, and a job inserts approved lines into `gold_forecast_approved`.

Implementation is blocked on gates G1 to G5 in [research.md](./research.md): user authorization on Free Edition is not confirmed by the docs, and none of this has been run in a workspace.

## Technical Context

**Language/Version**: Python 3.11 (Apps runtime and CI); code stays 3.9-compatible as the repo requires; Databricks SQL

**Primary Dependencies**: Streamlit, `databricks-sql-connector`, `databricks-sdk>=0.81`, `psycopg[binary,pool]`; pinned in `apps/forecast_review/requirements.txt`

**Storage**: Lakebase Postgres (change records); Delta (`gold_forecast_approved`)

**Testing**: pytest; Postgres service container; DuckDB through `tests/sql_harness.py`

**Target Platform**: Databricks Apps, serverless jobs and SQL warehouse

**Project Type**: web app plus a batch copy

**Performance Goals**: a store loads in under 2 seconds in 95% of warm loads

**Constraints**: Free Edition (1 Lakebase project, 3 apps stopping after 24 hours, one 2X-Small warehouse); no secrets in code

**Scale/Scope**: the demo's stores and categories over at most 4 weeks; a handful of concurrent planners

## Constitution Check

`.specify/memory/constitution.md` is the unfilled template, so it sets no gates. The rules of `CLAUDE.md` are applied instead:

| Rule | Plan |
| --- | --- |
| Source, comments, logs and test names in English | Yes |
| Every table with per-store rows has a region column and row filter | `gold_forecast_approved`, set in `05c` before the grant |
| Grants object by object | Yes; no grant on the registered catalog; the app's principal has no lakehouse grant |
| Never sum `expected_revenue` with retail revenue; B2B stays a separate line | B2B units shown beside, never added |
| Free Edition limits considered | Gates G1 to G5; README states the result |

Post-design re-check: passes. One documented exception to F7: Lakebase records are filtered by the app, not by Unity Catalog, because they are reached directly over Postgres.

## Project Structure

```text
specs/009-forecast-review-app/
├── plan.md, research.md, data-model.md, quickstart.md
├── contracts/            # review-service.md, deployment-and-sync.md
└── tasks.md              # /speckit-tasks

apps/forecast_review/
├── app.py                # Streamlit screen only
├── review_service.py     # rules and validation
├── lakehouse.py          # reads as the signed-in user
├── change_store.py       # Lakebase access
├── schema.sql            # Postgres DDL
└── requirements.txt

src/06_sync_approvals.py  # job notebook
src/approval_sync_lib.py  # sync SQL, testable
src/05c_apply_access.sql  # table, filter, grant
databricks.yml            # project, catalog, app, job, task
tests/forecast_review/    # service and Postgres tests
tests/test_approval_sync_sql.py
.github/workflows/ci.yml, pyproject.toml, requirements-test.txt
README.md, CLAUDE.md
```

**Structure Decision**: one app folder with flat modules (the repo's side-by-side import style), the sync next to the other job notebooks. `pyproject.toml` adds the folder to `pythonpath` and coverage (`app.py` omitted).

## Complexity Tracking

No violations.
