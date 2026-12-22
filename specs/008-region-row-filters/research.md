# Research

Sources are pages under `https://docs.databricks.com/aws/en/`, read on 2026-12-21. Nothing was run in a workspace.

## R1. Free Edition
- **Decision**: proceed, behind gates G1 and G2.
- **Rationale**: `getting-started/free-edition-limitations` lists no restriction on row filters or masks. It says there is no account console and no account APIs. `admin/users-groups/manage-groups` and `/users` say a workspace admin can add account groups and users from workspace settings. That this works on Free Edition is inferred, not stated.
- **Alternative**: workspace-local groups. Rejected: legacy, and `is_account_group_member` does not see them.

## R2. Mechanism
- **Decision**: table-level row filters and column mask.
- **Rationale**: the feature asks for them, and they apply per table.
- **Alternatives**: ABAC policies (recommended by the docs for many tables; need governed tags, availability on Free Edition unknown); dynamic views (would rename what the dashboard, metric view and Genie read).

## R3. Pipeline tables
- **Decision**: `WITH ROW FILTER` and `MASK` in `crm_pipeline.sql` and `retail_pipeline.sql`.
- **Rationale**: `ldp/unity-catalog`: filters and masks on materialized views and streaming tables are added, changed or dropped through `CREATE OR REFRESH`. Refreshes run the functions as the pipeline owner; queries run them as the asker.

## R4. Notebook tables
- **Decision**: `ALTER TABLE ... SET ROW FILTER` after the job writes them, followed by the grants.
- **Rationale**: `filters-and-masks/manually-apply`: filters are kept when a table is replaced. Grants come after filters, so the first write is never readable by regional users. No placeholder tables are needed.

## R5. Function design
- **Decision**: `retail_can_see_region(region STRING)`: true for `retail-hq`, else `is_account_group_member(concat('retail-region-', lower(region)))`, wrapped in `coalesce(..., false)`. A NULL or unknown region is HQ only, and a new region works once its group exists.
- **Constraint**: a filter function cannot read a table that has a filter (`filters-and-masks`). So every filtered table carries its own region instead of looking it up in `dim_store`.

## R6. Customers in several regions
- **Decision**: `dim_crm_customer.regions ARRAY<STRING>`, built in the pipeline from `silver_crm_opportunities`, store tags and `dim_store` (same store-tag rule as `gold_crm_opportunities`, type `opportunity`). `retail_can_see_any_region(regions)` uses `exists(...)`.
- **Alternative**: the filter looks up `gold_crm_opportunities`. Not allowed (R5). If G3 fails, list the six regions with `array_contains`.

## R7. Dashboard, metric view, Genie
- Dashboard: already `embed_credentials: false`. `dashboards/caching`: individual data permissions give a per-user cache. Add `CAN_READ` for the seven groups to the bundle resource.
- Genie: `genie/set-up`: data access uses the asker's permissions, filters apply per user, and the asker needs `SELECT` on every attached object. Share the space with the groups.
- Genie value matching is off for filtered tables according to the knowledge store pages (search summary, not read in full). Check it, turn it off for `gold_stock_cover` and `sales_metrics`, and recreate a space that was set up before the filters.
- Metric view: queries the filtered source (G6). `02_metric_view.sql` is not in the job today; add it, or the grant has nothing to apply to.

## R8. Protecting everything else (FR-012)
- **Decision**: `GRANT USE CATALOG` and `USE SCHEMA` to `account users`; per-object `SELECT` only, to `account users` on filtered objects and to the seven groups on chain-wide ones. No `SELECT` on the schema, and no grant on the volume, bronze, silver, `crm_latest_snapshot`, `dim_crm_tag`, `dim_crm_industry` or `gold_crm_deleted_records`.
- **Rationale**: a user in no group must get zero rows, not permission denied (User Story 2, SC-003), which also exercises the filters' fail-closed path.
- A grant to a missing group fails the task, so a missing group never widens access.

## Gates to run before implementing
| Gate | Check | If it fails |
|---|---|---|
| G1 | Workspace admin can create the 7 groups and add 3 users who can sign in | Stop; README says full workspace needed |
| G2 | A filter and a mask work on a scratch table; `is_account_group_member` is true for a member | Same as G1 |
| G3 | `is_account_group_member` works inside an `exists` lambda | Six explicit `array_contains` terms |
| G4 | `SHOW GRANTS` on catalog and schema give the test users (including the no-group one) no inherited `SELECT` | Revoke, and document it |
| G5 | A `saveAsTable` overwrite with `overwriteSchema` keeps the filter and grants | Revoke `SELECT` before the write and re-create filter and grants after it |
| G6 | A regional user gets filtered totals through the metric view and `gold_stock_cover` | Grant filtered alternatives; revisit design |
| G7 | The pipeline accepts the clauses on existing materialized views and `gold_store_b2b_monthly` is complete for an HQ owner | Full refresh |
