# F17 research notes (from the specify stage)

Read on 2026-12-23. Nothing was run in a workspace.

## Documentation

Sources: <https://docs.databricks.com/aws/en/admin/system-tables/lineage>,
<https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-lineage>,
<https://docs.databricks.com/aws/en/admin/system-tables/>,
<https://docs.databricks.com/aws/en/getting-started/free-edition-limitations>.

- `system.access.table_lineage` has, among others, `source_table_full_name`, `target_table_full_name`, `source_path`,
  `target_path`, `source_type`, `target_type`, `entity_type`, `entity_id`, `entity_run_id`, `entity_metadata`,
  `event_time`, `event_date` and `direct_access`.
- `source_type` and `target_type` describe the object: `TABLE`, `PATH`, `VIEW`, `MATERIALIZED_VIEW`, `METRIC_VIEW`,
  `STREAMING_TABLE`.
- `entity_type` is `NOTEBOOK`, `JOB`, `PIPELINE`, `DASHBOARD_V3`, `DBSQL_DASHBOARD` (deprecated), `DBSQL_QUERY` or NULL.
  No `MODEL` value is listed. Genie is identified by `entity_metadata.genie_space_id`.
- A read-only event has a source type and no target type; a write-only event the reverse.
- Base tables reached through a view have `direct_access = false`, so a closure can contain shortcut edges.
- Retention is a rolling 395 days. No latency figure is given. Lineage is lost on renames.
- Querying a system table needs `USE CATALOG`, `USE SCHEMA` and `SELECT` granted by an admin. No per-principal view of
  lineage exists. The catalog browser needs `BROWSE` or `SELECT`; objects without it show as masked.
- External assets can be registered by hand (external lineage). That page was not read.
- Neither the lineage pages nor the Free Edition limitations page says whether any of this works on Free Edition.
- Not stated: whether `CREATE VIEW` or a metric view records an edge. The enable steps for the `system.access` schema
  were not read verbatim.

## Code

- Readers of `bronze_sales_stream`: only `src/01c_stream_reconciliation.sql` (`v_sales_comparison_all`,
  `v_sales_stream_status`; then `v_sales_batch_vs_stream`, `v_stream_reconciliation_health`). Writer in a workspace:
  `src/pipeline/retail_stream_pipeline.py` (`stream/` bundle). The local table of `01b_stream_ingest.py` is not in Unity
  Catalog.
- `01c` starts with `GRANT ... TO retail-hq` and has no open-mode variant. That it fails without the group is inferred,
  not run.
- `gold_daily_sales` reads `silver_sales`, `dim_store`, `dim_product` (`src/pipeline/retail_pipeline.sql`). Derived from
  it: `gold_store_b2b_monthly` (`crm_pipeline.sql`), `sales_metrics` (`02_metric_view.sql`).
- Also reading `dim_product`: `gold_promo_lift`, `gold_stock_cover` (`05_stock_cover.sql`), `dim_product_catalog`
  (`07_catalog_vector_index.py`; `dim_product_embedding` is built from it in `mode=fallback`).
- `04_demand_forecast.py` and `08_build_feature_table.py` read `silver_sales` and `dim_product` with `toPandas()` and
  write the results from pandas. That this breaks lineage is an expectation to verify.
- `05c_apply_access*.sql` only reads these tables in checks (possible read-only events).
- Dashboard datasets read `gold_daily_sales` and `dim_product` (`src/dashboards/retail_sales_demand.lvdash.json`).
- `contracts/events/retail.sales.line.v1.md` and `docs/lineage/` do not exist.

---

# Plan decisions (2026-12-23)

Documentation checked again at planning: the four pages above (lineage table page dated 2026-12-16) and
<https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-cte>. Nothing was run in a workspace.

## R1. Columns of `system.access.table_lineage`

Confirmed on the documentation page: `source_table_full_name`, `target_table_full_name`, `source_path`, `target_path`
(strings), `source_type`, `target_type` (`TABLE`, `PATH`, `VIEW`, `MATERIALIZED_VIEW`, `METRIC_VIEW`,
`STREAMING_TABLE`), `entity_type` (`NOTEBOOK`, `JOB`, `PIPELINE`, `DASHBOARD_V3`, `DBSQL_DASHBOARD` deprecated,
`DBSQL_QUERY`, NULL), `entity_id` (string or NULL), `event_time` (timestamp, UTC), `direct_access` (boolean: false for a
dependency found through view expansion). Read-only event: source type set, target type NULL. Write-only: the reverse.
Which columns exist on Free Edition is unverified (gate L1).

- **Decision**: read `source_table_full_name`, `target_table_full_name`, `source_path`, `source_type`, `target_type`,
  `entity_type`, `entity_id`, `event_time`. This widens the F17 entry's list by `source_path` and `target_type`.
- **Rationale**: without the path, the step into `bronze_sales`, `dim_store` and `dim_product` has no name; the target
  kind is the documented test for a read-only event.
- **Alternatives**: show file steps by kind only (the walker cannot tell which files); test `target_table_full_name IS
  NULL` alone (counts a write to a path as a reader).

## R2. Recursion

`WITH RECURSIVE` is documented for Databricks SQL and Runtime 17.0 and later: default 100 levels, 1,000,000 rows, and
only `UNION ALL` in the grammar (distinct `UNION` is listed as an error). Whether the Free Edition warehouse accepts it is
unverified (gate L2).

- **Decision**: recursive CTE over distinct edges, a `seen` array against cycles, `min(distance)` per node.
- **Rationale**: any depth, no repeated rows, the graph has a few dozen edges.
- **Alternatives**: a fixed number of self-joins (not "any depth"); a Python loop (the entry asks for SQL). If L2 fails,
  the recipe is the path; the queries are not rewritten without a new decision.

## R3. Distance and shortcut edges

- **Decision**: do not read `direct_access`; `distance` means fewest recorded steps and the text says so.
- **Rationale**: filtering on it could drop the only recorded step into a view; the set of objects is the answer, the
  number is a hint.

## R4. One row per step, readers

- **Decision**: (b) keeps per step the latest event that names a writer, with the latest time of the step; (a) and (c)
  keep one row per object; (c) keeps one row per reader and object read.

## R5. Views, metric view, pandas, index

Not documented: whether `CREATE VIEW`, a metric view or a Vector Search index records an edge. The data-lineage page says
lineage is captured for Spark DataFrame and Databricks SQL interfaces and that RDDs are not captured; pandas is not
named, so "the forecast outputs are absent" stays an expectation (gates L3 to L6).

## R6. Permission

`USE CATALOG` on `system`, `USE SCHEMA` on `system.access`, `SELECT` on `system.access.table_lineage`. By default account
admins have access; a user who is both account admin and metastore admin can grant it. The table has no per-principal
view, so the grant exposes the lineage of the whole metastore. Enable steps for the schema were not read. Who holds these
roles on Free Edition is unknown (gate L1).

## R7. Catalog Explorer

Catalog, open the table, tab **Lineage**, **See Lineage Graph** (one level shown; plus icon expands), click an edge for
**Lineage details**. `BROWSE` or `SELECT` is needed on a table; hidden objects show as `masked`.

## R8. Testing without a workspace

- **Decision**: a test runs the three notebook queries in DuckDB against made-up rows (table name replaced, `array(`
  to `list_value(`), and a second test derives the expected lists from the SQL definitions in `src/`, with four
  objects built from Python added by hand: `bronze_sales_stream` and the three catalog-search objects.
- **Checked at planning** (prototype, DuckDB 2.0.1, not the pinned 1.4.5): the four queries in `contracts/` run, return
  no rows on an empty table, stop on a cycle, keep a shortcut edge, and parse with the repo's sqlfluff settings.
  This says nothing about the Databricks engine.
- **Checked after the tasks review** (Python prototype of the graph rule on the current `src/`): without
  `bronze_sales_stream` added by hand its downstream closure is empty; with it, the three closures match
  `data-model.md`.
