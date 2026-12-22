# Implementation Plan: Customer Health Score Written Back to Odoo

**Branch**: `feature/F9-F10-planner-app-and-health-writeback` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

## Summary

The CRM pipeline gets one more gold view, `gold_customer_health`, with a four-point rule per company. A script outside Databricks,
`odoo/odoo_writeback.py`, reads it as a `retail-hq` member and sets exactly one `Health: <level>` contact tag per company through the
JSON-2 API, writing only differences, with a dry run and a dedicated Odoo account. Health tags are excluded from the industry logic.
Decisions and their reasons are in [research.md](./research.md).

## Technical Context

**Language/Version**: Python (runs on 3.9) for scripts; Databricks SQL for the pipeline

**Primary Dependencies**: `requests`, `databricks-sdk` (both already in `odoo/requirements.txt`); no new dependency

**Storage**: Unity Catalog (materialized view); Odoo `res.partner.category`

**Testing**: pytest with the fake Odoo session and a fake table reader; DuckDB through `tests/sql_harness.py`; ruff, sqlfluff

**Target Platform**: Databricks Free Edition (serverless pipeline, one SQL warehouse); the write-back on the extract's machine

**Project Type**: data pipeline plus command-line script

**Performance Goals**: a run over 150 companies under 2 minutes (SC-006)

**Constraints**: no connection from Databricks to Odoo; no custom Odoo module; no key in the repository or logs; F7 row filters

**Scale/Scope**: about 150 companies and 700 opportunities

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template, so it sets no gates. The repository rules in `CLAUDE.md` were used
instead, before and after design:

| Rule | Result |
|---|---|
| Every table with per-region rows has a row filter and a region column; grants object by object | Pass (`regions`, filter, grant in `05c`); D4 records the cross-region totals |
| Retail revenue and `expected_revenue` are never summed | Pass |
| Odoo writes are not retried unless safe | Pass: tag link and unlink are idempotent (D7) |
| Code, logs and tests in English; redacted JSON logs; exit codes 0/1/2 | Pass |
| CI checks and 80% coverage of `odoo/` | Pass by plan: both new scripts are tested |

## Project Structure

### Documentation (this feature)

```text
specs/010-customer-health-score/
├── spec.md  plan.md  research.md  data-model.md  quickstart.md
├── contracts/writeback-cli.md
└── tasks.md            # /speckit-tasks
```

### Source Code (repository root)

```text
src/pipeline/crm_pipeline.sql   # gold_customer_health; health tags excluded from industry
src/05c_apply_access.sql        # GRANT SELECT on gold_customer_health
odoo/odoo_writeback.py          # new: read score, plan changes, apply, CLI
odoo/setup_writeback.py         # new: tags, group, access rows
odoo/odoo_client.py             # write(); status on OdooAuthError
odoo/.env.example               # ODOO_WRITEBACK_API_KEY, DATABRICKS_WAREHOUSE_ID
tests/sql_harness.py            # translate array_except
tests/test_customer_health_sql.py          # new
tests/test_sql_harness.py, tests/test_access_control_sql.py   # new table
tests/fixtures/sql/odoo/        # health tag and scoring cases
tests/odoo/test_writeback.py, tests/odoo/test_setup_writeback.py   # new
specs/008-region-row-filters/contracts/access-matrix.md       # new row
README.md  CLAUDE.md            # rule, account setup, test database, running and scheduling (cron line)
```

**Structure Decision**: extend the existing `odoo/` scripts and the single pipeline. `databricks.yml` does not change (D6).

## Implementation order

1. Industry fix (D5) with its test; it must be deployed before any health tag reaches Odoo.
2. `gold_customer_health`, grant, access matrix and SQL tests (story 1, usable alone).
3. Client changes, write-back planning and dry run, then apply (stories 2 and 3).
4. Setup script, documentation, then the live gates G1 to G6 in [quickstart.md](./quickstart.md).

## Risks

- Nothing here has run against a live Odoo or workspace; gates G1 to G6 must pass before writing to the real database.
- A region user sees company totals that include other regions (D4).
- A company with no win in either period and open pipeline scores `medium` (D3); the sales team should confirm.
- Running against a test database that is not a duplicate of the source would tag the wrong companies.

## Complexity Tracking

No violations.
