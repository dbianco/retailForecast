# Contract: the documents

## `contracts/events/retail.sales.line.v1.md` (new, FR-012)

The `.avsc` and `.schema.json` files do not change. Sections:

1. **Topic**: `retail.sales.line.v1`; key `basket_id`; producer `adapters/pos-adapter/`; schema files beside this one.
2. **Manual lineage step** (maintained by hand; Unity Catalog does not record it automatically):
   `retail.sales.line.v1` → `workspace.retail_demo.bronze_sales_stream`, by
   `src/pipeline/retail_stream_pipeline.py` (`stream/` bundle), using `stream_ingest_lib.py` and `stream_decode_lib.py`.
   The local path (`src/01b_stream_ingest.py`) writes a Delta table outside Unity Catalog and leaves no lineage.
3. **What depends on that table**: `v_sales_comparison_all`, `v_sales_stream_status`, `v_sales_batch_vs_stream`,
   `v_stream_reconciliation_health` (all from `src/01c_stream_reconciliation.sql`). No gold table, forecast or
   Databricks dashboard. Outside Unity Catalog's derived objects, `v_sales_stream_status` is read by
   `src/stream_lag_lib.py` (lag command and F13 lag exporter in workspace mode) and
   `v_stream_reconciliation_health` by `observability/local/exporters/lag_exporter.py`; both feed the F13 local
   observability stack.
4. **When to update**: a new consumer of the topic or of the table.

## `docs/lineage/README.md` (new, FR-009, FR-010)

- Permission and who grants it (research R6), the warning that it exposes lineage of everything in the metastore, the
  grant statements as text to hand to an admin (never run by this project), and the smoke test query.
- One numbered section per question, (a), (b), (c): object to open in Catalog Explorer, tab Lineage, **See Lineage
  Graph**, direction, how many times to expand, what to expect. (b) names the writer through the edge's details panel.
  (c) also covers reading forward from `gold_daily_sales`.
- Hidden objects show as `masked`: `BROWSE` or `SELECT` is needed; the owner sees them. `bronze_sales` and
  `silver_sales` are granted to no reader group; `dim_store`, `dim_product` and `gold_daily_sales` are.
- **The Kafka boundary**, with a link to `../../contracts/events/retail.sales.line.v1.md`.
- Screenshots: each pending one is one line of text, "Screenshot pending: <what it will show> (NOT RUN, gates.md)".
  Image files are added only when taken from a real workspace; no placeholder image.

## README section "Reading lineage" (FR-011, FR-013, FR-014)

1. How to run: import or open `src/10_lineage_walkthrough.sql`, attach a SQL warehouse, or follow the recipe.
2. "What lineage covers and doesn't": per object and run, never per row; dashboards, Genie spaces and models not
   guaranteed; the queries cannot tell a Genie read apart; nothing is said to be recorded until a run shows it; the
   expected-absent list (forecast outputs, `pos_forecast_features`, models, part of `gold_stock_cover`); renames.
3. The Kafka boundary with the link; the stream does not feed `gold_daily_sales`.
4. Streaming step against batch extract step: topic → `bronze_sales_stream` is a continuous consumer of an event
   contract; Odoo → volume is a scheduled extract (`odoo/odoo_extract.py`, watermark, files pushed in). Neither source is
   recorded automatically: a recorded batch chain is expected to start at the file ingest, a stream chain at
   `bronze_sales_stream`.
5. Access modes: the permission and queries are the same in both; `open` mode has no regional access control. What
   differs for a walker: `dim_product` is granted to the seven retail groups (`enforced`) or to `account users`
   (`open`), and `dim_store` and `gold_daily_sales` rows are filtered only in `enforced`. In either mode `01c` grants to
   `retail-hq` first, so without that group it is expected to stop before creating a view and (a) is empty; all seven
   groups are needed for it to create all four views.
