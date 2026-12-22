# Implementation Plan: Region-Based Access to Sales and B2B Data

**Branch**: `feature/F7-region-row-filters` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

## Summary

Two SQL UDFs test the asker's account groups against a row's region. Pipeline tables declare the filter (and the email mask) inside their `CREATE OR REFRESH` statement, because that is the only supported way. Notebook-written tables get `ALTER TABLE ... SET ROW FILTER` in a job step, which also grants `SELECT` object by object: filtered objects to `account users` (the filter returns no rows to a user in no group), chain-wide objects to the seven groups only. `SELECT` is never granted on the schema and nothing is granted on the volume, so a table is unreadable until it is filtered and granted. See [research.md](./research.md).

## Technical Context

**Language/Version**: Databricks SQL (Unity Catalog), Lakeflow pipeline SQL, Python 3.11 notebooks
**Primary Dependencies**: pandas and scikit-learn (unchanged); Declarative Automation Bundle
**Storage**: Delta tables, materialized views and views in `workspace.retail_demo`
**Testing**: pytest with the DuckDB harness (`tests/sql_harness.py`), ruff, sqlfluff; manual acceptance with three real non-admin users
**Target Platform**: Databricks Free Edition, serverless
**Project Type**: data platform demo (pipeline, job, dashboard, Genie)
**Performance Goals**: none new; filter functions are plain SQL with no table lookups
**Constraints**: one filter per table; filter functions cannot read filtered tables; filters on pipeline tables only through the pipeline definition; no account console on Free Edition
**Scale/Scope**: 6 regions, 7 groups, 11 filtered objects, 1 masked column

No open NEEDS CLARIFICATION. Platform behaviour that the docs do not prove is listed as gates in research.md (G1 to G7).

## Constitution Check

`.specify/memory/constitution.md` is the unfilled template, so it defines no gates. The repository rules in `CLAUDE.md` apply: English code, Databricks SQL, Free Edition limits, `data/` defects left in place, dashboard JSON and SQL kept in sync. The design meets them. Re-check after Phase 1: unchanged, no violations.

## Project Structure

### Documentation (this feature)

```text
specs/008-region-row-filters/
├── plan.md, research.md, data-model.md, quickstart.md
├── contracts/access-matrix.md
└── tasks.md            # /speckit-tasks
```

### Source Code (repository root)

```text
src/
├── 05_access_control.sql        # new: HQ guard and the functions (before the pipeline)
├── 05c_apply_access.sql         # new: filters on notebook tables, then grants (end of job)
├── pipeline/retail_pipeline.sql # ROW FILTER on dim_store, gold_daily_sales
├── pipeline/crm_pipeline.sql    # email, regions, MASK, ROW FILTER, region on gold_b2b_contracts
├── 04_demand_forecast.py        # region column in forecast_accuracy and gold_b2b_known_units
└── 05_stock_cover.sql           # region predicate in gold_stock_cover
odoo/odoo_extract.py             # add partner email
databricks.yml                   # tasks access_functions, metric_view, apply_access; dashboard permissions
genie/genie_space_setup.md, README.md, CLAUDE.md
tests/                           # harness support for filter and mask clauses; new test_access_control_sql.py
```

**Structure Decision**: existing layout; two new files under `src/`.

Job order: `setup_schema` → `access_functions` → (`seed_data`, `seed_odoo`) → `refresh_pipeline` → (`demand_forecast` → `stock_cover`, `metric_view`) → `apply_access`.

`access_functions` MUST verify, as its first statement, that the identity running it is a member of `retail-hq` (`SELECT assert_true(is_account_group_member('retail-hq'), 'Pipeline owner must be in retail-hq')`) so that a run by the wrong identity fails fast instead of silently producing partial tables in `refresh_pipeline` and `demand_forecast`.

Gates G1–G7 (research.md) are prerequisites, not design work. They run before any code (tasks T001–T007 in tasks.md), require a workspace admin, and block implementation on failure.

## Risks

- **The refreshing identity must be in `retail-hq`.** `gold_store_b2b_monthly` reads the filtered `gold_daily_sales`, and the forecast reads filtered dimensions. The first task fails the job otherwise (it checks the job identity; the pipeline owner must be the same).
- **Free Edition support is unproven** (G1, G2). Run the gates before writing code. If they fail, the README states that the feature needs a full workspace.
- **Filtered objects are open to `account users`**, so the filter is their only protection. A rebuild that drops a filter would expose every region to every account user (G5).
- **Grants that already exist** on the catalog or schema would bypass FR-012 (G4).
- **`gold_promo_lift` and `dim_promotion` stay chain-wide** (FR-013). A regional user sees averages that include other regions, and other regions' planned promotions. This narrows the wording of User Story 1.
- **Extracts made before F7 from a real Odoo have no email** until `odoo_extract.py --full` is run. The committed sample file (`data/odoo/res_partner/`) already has `email` on 150 of 151 records (the empty one is "My Company"), so no new sample file is needed.

## Complexity Tracking

FR-006 names one file, `src/05_access_control.sql`. A second file is needed because the functions must exist before the pipeline runs, while grants need objects that exist only after it. One file run twice would fail on a fresh workspace.
