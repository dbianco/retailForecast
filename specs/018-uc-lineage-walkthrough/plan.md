# Implementation Plan: Unity Catalog lineage walkthrough

**Branch**: `feature/F17-uc-lineage-walkthrough` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows the F15 and F16 plans, with no
constitution check.

## Summary

One SQL notebook with three recursive queries over `system.access.table_lineage`, a Catalog Explorer recipe, a contract
document for the manual step topic → `bronze_sales_stream`, and a README section on what lineage does and does not show.
Nothing in the platform is created or changed. The queries are tested in DuckDB on made-up records. Whether Free Edition
offers the system table is unknown, and every workspace step is NOT RUN ([gates.md](./gates.md)).

## Technical Context

**Language/Version**: SQL (Databricks dialect, `WITH RECURSIVE`); Python 3 for tests only

**Primary Dependencies**: none new

**Storage**: none; reads one system table

**Testing**: pytest and DuckDB through `tests/sql_harness.py` helpers, offline; workspace gates

**Target Platform**: Databricks Free Edition SQL warehouse, both access modes

**Project Type**: documentation and read-only SQL

**Performance Goals**: a walker reads the three results in under 15 minutes (SC-002, unmeasured)

**Constraints**: read only; no grant from project code; no `DEFAULT` profile; no fabricated screenshot

**Scale/Scope**: a few dozen objects

## Rules checked (CLAUDE.md)

| Rule | Result |
| --- | --- |
| Code, comments and test names in English | pass |
| Row filters and object-by-object grants for new tables | not applicable: no object is created |
| F7b: no claim of regional control in `open` mode; pinned enforced files unchanged | pass: no `.sql` file that exists is edited |
| `expected_revenue` never summed with retail revenue | not applicable: no business data is read |
| Logic testable without a workspace | pass: research R8 |
| Free Edition limits considered | open: gates L1, L2 |

## Project Structure

```text
specs/018-uc-lineage-walkthrough/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, gates.md
└── contracts/            queries.md, smoke-test.md, documents.md

src/10_lineage_walkthrough.sql            new: notebook, three queries with text; run by hand, not in databricks.yml
docs/lineage/README.md                    new: permission, smoke test query, recipe, pending screenshots
contracts/events/retail.sales.line.v1.md  new: manual lineage step; schema files unchanged
README.md                                 changed: section "Reading lineage"
CLAUDE.md                                 changed: one Architecture bullet for F17
tests/lineage/                            new: query tests, expected-list drift test, document tests
```

**Structure Decision**: no library; the logic is the SQL itself and the tests read it from the notebook.

## Design

1. **Queries** (FR-002 to FR-008): [contracts/queries.md](./contracts/queries.md); research R1 to R4. Both traces and the
   readers come from the one table. Each cell stands alone, so the edge CTE is repeated in (a) and (c).
2. **Smoke test** (FR-001): [contracts/smoke-test.md](./contracts/smoke-test.md).
3. **Recipe, contract document, README** (FR-009 to FR-013): [contracts/documents.md](./contracts/documents.md);
   research R6, R7.
4. **Claims** (FR-014): dashboards, Genie spaces and models "not guaranteed"; Kafka "not recorded automatically"; no
   regional access control statement for Free Edition.
5. **Access modes** (FR-015): no file differs by mode. Permission and queries are the same. Differences for a walker:
   `dim_store` and `gold_daily_sales` rows are filtered only in
   `enforced`; `dim_product` is granted to the seven groups or to `account users`; `01c`, and so (a), depends on the
   retail groups existing, whatever the mode. F16 objects are in none of the three traces; its tasks read `gold_crm_opportunities`.
6. **Tests** (FR-016):
   - `test_lineage_queries.py`: load the cells of the notebook, run in DuckDB on made-up records
     (only the columns of R1, no write or grant; empty table, depth of 3, shortcut edge, cycle and self-step, two writers, null writer, file step, reader with no
     target, write to a path that is not a reader, same name in another schema).
   - `test_lineage_expected.py`: build the object graph from every `CREATE` of a table or view in `src/**/*.sql` (the
     metric view by its `source:` line) and compare the closures with the lists of [data-model.md](./data-model.md).
     Four objects are built from Python, so the test adds them by hand and checks that their builder still names them:
     `bronze_sales_stream` (`pipeline/retail_stream_pipeline.py`; its parent is the topic, so it has none here), and
     `dim_product_catalog`, `dim_product_embedding` and `dim_product_catalog_index`
     (`07_catalog_vector_index.py`, with their parents). Every code file under `src/`, `apps/`, `scripts/`,
     `observability/`, `stream/`, `serving/`, `odoo/` and `adapters/` that names a traced object must be in a classified list (builds, only
     reads, Python writer), so a new consumer file fails the test. Limit: a new object that an already classified
     Python file writes is not detected, nor is anything outside those folders (Genie, the workspace UI).
   - `test_lineage_documents.py`: links resolve, the smoke test query names only the columns of R1, the recipe
     has three sections and references no missing image, no `DEFAULT` profile.

## Task order and risks

T001 is the smoke test record (run, or `[X] NOT RUN`); NOT RUN does not stop the rest. Then the notebook and its tests,
the drift test, contract document, recipe, README, CLAUDE.md.

- Free Edition may not offer the system table or the grant; then the recipe is the committed path. The Catalog Explorer
  view may also be unavailable; `gates.md` records it and the documents still ship.
- A short result read as full impact: the expected-absent list sits beside query (c) and in the README.
- The recursive syntax is checked only against DuckDB and sqlfluff (gate L2).

## Specify review warnings

| # | Warning | Resolution |
| --- | --- | --- |
| 1 | "upstream tables are not granted" is false for two of them | spec Assumptions corrected; [contracts/documents.md](./contracts/documents.md) states which are granted |
| 2 | FR-003 has no field for a file step | FR-003 widened with source location (and target kind); research R1 |
| 3 | shortcut edges change distances | FR-004 defines distance as fewest recorded steps; FR-016 and tests include a shortcut; text beside (a), (c); research R3 |
| 4 | no forward reading from `gold_daily_sales` | FR-002 and a Findings row; text beside (c), recipe section (c) |
| 5 | recipe does not link the contract document | FR-010 requires it |
| 6 | smoke test direction, edge type, screenshot pass | US1 scenarios 1 and 3, SC-001; contracts/smoke-test.md |
| 7 | search index missing from the expected traces | added to "other objects" of (c) as possible; gate L6 |
| 8 | Genie space cannot be identified | default "no" made final; FR-014 and Open Questions |
