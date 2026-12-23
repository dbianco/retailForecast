-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 10 - Lineage walkthrough (F17)
-- MAGIC
-- MAGIC Three queries over the platform's lineage record, `system.access.table_lineage`: (a) everything downstream of the stream
-- MAGIC table, (b) everything upstream of `gold_daily_sales`, (c) the change impact of `dim_product`. Attach a SQL warehouse and
-- MAGIC run the cells one by one. They only read the lineage record: no business data, and nothing is created, changed or granted.
-- MAGIC **Not run in a workspace yet**, and whether Free Edition offers the lineage record is unknown.
-- MAGIC
-- MAGIC **Permission.** You need `USE CATALOG` on `system`, `USE SCHEMA` on `system.access` and `SELECT` on
-- MAGIC `system.access.table_lineage`, granted by an administrator (a user who is both account admin and metastore admin). This
-- MAGIC permission exposes the lineage of the whole metastore, not only of this demo. No project job grants it; the statements to
-- MAGIC hand to an administrator are in `docs/lineage/README.md`, together with the smoke test and a Catalog Explorer recipe for
-- MAGIC those who cannot get the permission.
-- MAGIC
-- MAGIC **How to read every result.**
-- MAGIC
-- MAGIC - An empty result, or a missing object, means *not recorded*. It never means that nothing depends on it. Lineage is not
-- MAGIC   immediate, and it is lost when an object is renamed.
-- MAGIC - The record keeps history for about a year, so a dropped or no longer read object may still appear. Check `last_seen`.
-- MAGIC - `distance` is the fewest **recorded** steps from the start. A read through a view can also be recorded as a direct step,
-- MAGIC   so it may be smaller than the number of steps in the code.
-- MAGIC - Lineage is per object and run, never per row.

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## (a) What is downstream of the stream table `bronze_sales_stream`?
-- MAGIC
-- MAGIC **What should be there:** `v_sales_comparison_all` and `v_sales_stream_status`, then `v_sales_batch_vs_stream` and
-- MAGIC `v_stream_reconciliation_health`. All four are views: no table is derived from the stream. The topic
-- MAGIC `retail.sales.line.v1` that feeds the table is not recorded automatically
-- MAGIC (`contracts/events/retail.sales.line.v1.md`).

-- COMMAND ----------

WITH RECURSIVE edges AS (
  SELECT
    source_table_full_name AS parent,
    target_table_full_name AS child,
    max_by(target_type, event_time) AS child_kind,
    max(event_time) AS last_seen
  FROM system.access.table_lineage
  WHERE source_table_full_name IS NOT NULL
    AND target_table_full_name IS NOT NULL
    AND source_table_full_name <> target_table_full_name
  GROUP BY source_table_full_name, target_table_full_name
),
walk (node, distance, seen) AS (
  SELECT 'workspace.retail_demo.bronze_sales_stream', 0, array('workspace.retail_demo.bronze_sales_stream')
  UNION ALL
  SELECT e.child, w.distance + 1, array_append(w.seen, e.child)
  FROM walk AS w
  INNER JOIN edges AS e ON e.parent = w.node
  WHERE NOT array_contains(w.seen, e.child)
),
nodes AS (
  SELECT node, min(distance) AS distance
  FROM walk
  GROUP BY node
)
SELECT
  n.distance,
  n.node AS object_name,
  max_by(e.child_kind, e.last_seen) AS object_kind,
  max(e.last_seen) AS last_seen
FROM nodes AS n
INNER JOIN edges AS e ON e.child = n.node
INNER JOIN nodes AS p ON p.node = e.parent
WHERE n.distance > 0
GROUP BY n.distance, n.node
ORDER BY n.distance, object_name;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC **What may be missing and why.**
-- MAGIC
-- MAGIC - No rows at all is a valid result. The views exist only in a workspace that runs the stream ingest and then
-- MAGIC   `01c_stream_reconciliation.sql`, run on demand.
-- MAGIC - `01c` grants to `retail-hq` first. On a workspace without that group (the usual case in `open` access mode) it is
-- MAGIC   expected to stop before creating any view. Without all six region groups it is expected to stop before
-- MAGIC   `v_sales_stream_status`.
-- MAGIC - Whether creating a view is recorded at all has not been checked.
-- MAGIC - This query lists derived objects only, not readers.

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## (b) What is upstream of `gold_daily_sales`, and what wrote each step?
-- MAGIC
-- MAGIC **What should be there:** `silver_sales`, `bronze_sales`, `dim_store` and `dim_product`. `written_by` and `writer_id` say
-- MAGIC what wrote the step (`unrecorded` when nothing is named). `source_kind` describes the source object, never the writer.
-- MAGIC `gold_daily_sales` is never listed as a source, even if the record holds a cycle back to it.

-- COMMAND ----------

WITH RECURSIVE events AS (
  SELECT
    coalesce(source_table_full_name, source_path) AS parent,
    target_table_full_name AS child,
    source_type,
    entity_type,
    entity_id,
    event_time
  FROM system.access.table_lineage
  WHERE coalesce(source_table_full_name, source_path) IS NOT NULL
    AND target_table_full_name IS NOT NULL
),
steps AS (
  SELECT
    parent,
    child,
    source_type,
    entity_type,
    entity_id,
    max(event_time) OVER (PARTITION BY parent, child) AS last_seen
  FROM events
  WHERE parent <> child
  QUALIFY row_number() OVER (
    PARTITION BY parent, child
    ORDER BY CASE WHEN entity_type IS NULL THEN 1 ELSE 0 END, event_time DESC
  ) = 1
),
walk (node, distance, seen) AS (
  SELECT 'workspace.retail_demo.gold_daily_sales', 0, array('workspace.retail_demo.gold_daily_sales')
  UNION ALL
  SELECT s.parent, w.distance + 1, array_append(w.seen, s.parent)
  FROM walk AS w
  INNER JOIN steps AS s ON s.child = w.node
  WHERE NOT array_contains(w.seen, s.parent)
),
nodes AS (
  SELECT node, min(distance) AS distance
  FROM walk
  GROUP BY node
)
SELECT
  n.distance + 1 AS distance,
  s.child AS target_name,
  s.parent AS source_name,
  s.source_type AS source_kind,
  coalesce(s.entity_type, 'unrecorded') AS written_by,
  s.entity_id AS writer_id,
  s.last_seen
FROM steps AS s
INNER JOIN nodes AS n ON n.node = s.child
WHERE s.parent <> 'workspace.retail_demo.gold_daily_sales'
ORDER BY distance, target_name, source_name;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC **What may be missing and why.**
-- MAGIC
-- MAGIC - Behind `bronze_sales`, `dim_store` and `dim_product` are uploaded files, not tables. Where the record holds a file
-- MAGIC   location, `source_name` shows it and the trace ends there.
-- MAGIC - A recorded batch chain is expected to start at the file ingest, not at the source system (for the CRM side, Odoo).
-- MAGIC - The stream does not feed `gold_daily_sales`: the gold tables are fed by the batch files only.

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## (c) What would a change to `dim_product` affect?
-- MAGIC
-- MAGIC `what` is `derived object` (something written from the trace) or `reader` (something that read an object of the trace and
-- MAGIC wrote nothing).
-- MAGIC
-- MAGIC **What should be there:**
-- MAGIC
-- MAGIC - Required: `gold_daily_sales`, `gold_promo_lift` and `gold_store_b2b_monthly` (through `gold_daily_sales`).
-- MAGIC - Possible: `sales_metrics`, `gold_stock_cover`, and `dim_product_catalog`, `dim_product_embedding` and the search index
-- MAGIC   `dim_product_catalog_index`, which exist only after the catalog search notebook is run by hand. Views may not be
-- MAGIC   recorded, and whether the index is recorded at all is unknown.
-- MAGIC - Readers, if recorded: dashboards and queries are not guaranteed to appear. Checks run by the `05c` apply tasks may show
-- MAGIC   as readers. A Genie space cannot be told apart from other readers. A dashboard is listed as a whole, not per widget.

-- COMMAND ----------

WITH RECURSIVE edges AS (
  SELECT
    source_table_full_name AS parent,
    target_table_full_name AS child,
    max_by(target_type, event_time) AS child_kind,
    max(event_time) AS last_seen
  FROM system.access.table_lineage
  WHERE source_table_full_name IS NOT NULL
    AND target_table_full_name IS NOT NULL
    AND source_table_full_name <> target_table_full_name
  GROUP BY source_table_full_name, target_table_full_name
),
walk (node, distance, seen) AS (
  SELECT 'workspace.retail_demo.dim_product', 0, array('workspace.retail_demo.dim_product')
  UNION ALL
  SELECT e.child, w.distance + 1, array_append(w.seen, e.child)
  FROM walk AS w
  INNER JOIN edges AS e ON e.parent = w.node
  WHERE NOT array_contains(w.seen, e.child)
),
nodes AS (
  SELECT node, min(distance) AS distance
  FROM walk
  GROUP BY node
),
derived AS (
  SELECT
    'derived object' AS what,
    n.distance,
    n.node AS object_name,
    max_by(e.child_kind, e.last_seen) AS object_kind,
    CAST(NULL AS STRING) AS reads,
    CAST(NULL AS STRING) AS reader_id,
    max(e.last_seen) AS last_seen
  FROM nodes AS n
  INNER JOIN edges AS e ON e.child = n.node
  INNER JOIN nodes AS p ON p.node = e.parent
  WHERE n.distance > 0
  GROUP BY n.distance, n.node
),
readers AS (
  SELECT
    'reader' AS what,
    n.distance + 1 AS distance,
    CAST(NULL AS STRING) AS object_name,
    coalesce(t.entity_type, 'unrecorded') AS object_kind,
    t.source_table_full_name AS reads,
    t.entity_id AS reader_id,
    max(t.event_time) AS last_seen
  FROM system.access.table_lineage AS t
  INNER JOIN nodes AS n ON n.node = t.source_table_full_name
  WHERE t.target_table_full_name IS NULL
    AND t.target_type IS NULL
  GROUP BY n.distance, t.source_table_full_name, t.entity_type, t.entity_id
)
SELECT * FROM derived
UNION ALL
SELECT * FROM readers
ORDER BY what, distance, object_name, reads;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC **Real dependencies expected to be absent. Check these by hand before a change:**
-- MAGIC
-- MAGIC - The forecast outputs: `gold_demand_forecast` and its history, `forecast_accuracy`, `gold_b2b_known_units`,
-- MAGIC   `gold_b2b_quality`.
-- MAGIC - `pos_forecast_features` and the registered models.
-- MAGIC - Through the forecast, part of `gold_stock_cover`.
-- MAGIC - Through the forecast, `gold_forecast_approved` (approved lines of the forecast review app).
-- MAGIC
-- MAGIC These steps move the data through in-memory processing that the lineage record is not expected to follow.
-- MAGIC
-- MAGIC **Reading forward from `gold_daily_sales`.** `gold_store_b2b_monthly` and `sales_metrics` are built from it (these two
-- MAGIC names come from the definitions in `src/`, because a derived row of the result does not say which object it came from).
-- MAGIC Its recorded readers are the `reader` rows whose `reads` is `workspace.retail_demo.gold_daily_sales`: a dashboard, if
-- MAGIC recorded. Only reader rows can be picked this way.
