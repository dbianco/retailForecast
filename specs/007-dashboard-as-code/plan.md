# Implementation Plan: Dashboard as Code, Deployed with the Bundle

**Branch**: `feature/F8-dashboard-as-code` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

## Summary

Move the "Retail sales and demand" AI/BI dashboard from hand-building into Git. The definition is one `.lvdash.json` file in `src/dashboards/`, declared as a `dashboards` resource in `databricks.yml` with the catalog and schema variables and a warehouse variable. Datasets use unqualified table names, and the resource's `dataset_catalog` and `dataset_schema` supply the defaults from the bundle variables, so one file works for every catalog and schema. A pytest module checks the file in CI (valid JSON, dataset names and queries match `03_dashboard_queries.sql`, no hard-coded catalog). The existing `bundle-validate` job already covers the resource. The README gets the edit loop.

## Technical Context

**Language/Version**: Python 3.9+ (tests), SQL (Databricks dialect), YAML (bundle), JSON (`.lvdash.json`)

**Primary Dependencies**: Databricks CLI 1.32.0 (pinned in CI), pytest 9.2.0, duckdb 1.4.5 (already in `requirements-test.txt`). No new dependencies.

**Storage**: N/A. Files in Git; the deployed dashboard lives in the workspace.

**Testing**: pytest. A new `tests/test_dashboard_definition.py` reads the JSON and the query file; the dataset queries are executed in DuckDB where `tests/sql_harness.py` already covers the tables.

**Target Platform**: Databricks Free Edition (serverless, one small SQL warehouse).

**Project Type**: Declarative bundle plus notebooks and SQL (no application server).

**Performance Goals**: N/A. Same queries as today.

**Constraints**: CI cannot deploy (spec assumption), so the real deploy is a manual check. The SQL has never run in a workspace. Dashboard `.lvdash.json` is a Databricks-owned format, so edits to it should stay minimal and exports should diff well.

**Scale/Scope**: 1 dashboard, 11 datasets, 3 pages, about 20 widgets.

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template, so there are no ratified principles to gate on. The gate is treated as passed with that note. The project rules in `CLAUDE.md` are applied instead: English source, no change to `data/`, no new build system, CI-visible checks only, and the single join and no-sum rules are untouched (queries are copied unchanged). Re-checked after design: no violations, no complexity to justify.

## Project Structure

### Documentation (this feature)

```text
specs/007-dashboard-as-code/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── bundle-resource.md
│   └── dashboard-file.md
└── tasks.md             # created by /speckit-tasks, not by this command
```

### Source Code (repository root)

```text
databricks.yml                         # + variable warehouse_id (lookup), + resources.dashboards.retail_dashboard
src/dashboards/
└── retail_sales_demand.lvdash.json    # new: full definition, pretty-printed, keys in stable order
src/03_dashboard_queries.sql           # header updated: points to the deployed file, queries use unqualified names
tests/test_dashboard_definition.py     # new: file validity, dataset consistency, portability, DuckDB smoke run
README.md                              # step 11, dashboard section, file table: deploy and edit loop
docs/plan.md                           # F8 status line, "eleven datasets"
CONTRIBUTING.md                        # short note that bundle-validate now includes the dashboard
```

**Structure Decision**: Single repository, no new top-level folders other than `src/dashboards/`, as `docs/plan.md` already prescribes. The test module is added beside the existing SQL tests and reuses `tests/sql_harness.py`.

## Design Decisions (details in research.md)

1. Portability through `dataset_catalog` and `dataset_schema` on the resource, fed by `${var.catalog}` and `${var.schema}`. Queries in the file and in `03_dashboard_queries.sql` drop the `workspace.retail_demo.` prefix.
2. Warehouse through a bundle variable `warehouse_id` with a `lookup: warehouse:` default, so a missing warehouse fails at deploy with a clear message.
3. Source of truth is the JSON file. The query file stays as documentation. A test fails when dataset names or normalized query text differ.
4. Redeploy overwrites UI edits (the bundle owns the dashboard). Documented in the README.
5. Dev target uses `mode: development`, which prefixes the dashboard name and path per user, so several deployers do not collide.
6. Seed: the file is exported once from a workspace dashboard built from the query file with `databricks bundle generate dashboard`, then normalized (variables, stable ordering). If no workspace is available, the file is authored by hand from the query file and the header comments, which list every widget.

## Complexity Tracking

No violations.
