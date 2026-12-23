# Contract: the three queries of `src/10_lineage_walkthrough.sql`

One SQL notebook, one query per cell, a markdown cell before and after each. The queries read
`system.access.table_lineage` only, and only these columns (FR-003): `source_table_full_name`,
`target_table_full_name`, `source_path`, `source_type`, `target_type`, `entity_type`, `entity_id`, `event_time`.
No `USE CATALOG`, widget, parameter, temporary view or write. The starting object is a literal. Full three-part names
are compared, so objects of another catalog or schema are never mixed in.

`distance` is the fewest **recorded** steps from the start. A view read can be recorded as a direct step from its base
table, so `distance` may be smaller than the number of steps in the code. The path in `seen` stops cycles. `UNION ALL`
is used because a recursive CTE does not take distinct `UNION`.

## (a) Downstream of `bronze_sales_stream`

Columns: `distance`, `object_name`, `object_kind`, `last_seen`. No row for the start. No rows at all is a valid result.

```sql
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
```

## (b) Upstream of `gold_daily_sales`

One row per step (source into target). Columns: `distance` (1 = feeds `gold_daily_sales` directly), `target_name`,
`source_name` (the table name, else the file location), `source_kind`, `written_by` (writer kind, `unrecorded` when
none), `writer_id`, `last_seen`. The writer is the latest event that names one; `source_kind` is never the writer.
A file location ends the walk.

`gold_daily_sales` is never listed as a source: a recorded step from it into an object upstream of it (a cycle through
the start) is left out. A cycle that does not pass through the start is not cut in the result: every recorded step between
reached objects stays, including the one that closes the cycle. For `gold_daily_sales <- t1 <- t2 <- t1` the rows are
`t1` into `gold_daily_sales` (1), `t2` into `t1` (2) and `t1` into `t2` (3). The walk itself still visits each object once.

```sql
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
```

## (c) Change impact of `dim_product`

Columns: `what` (`derived object` or `reader`), `distance`, `object_name` (the derived object; empty for a reader),
`object_kind` (object kind, or the reader's kind), `reads` (what a reader read), `reader_id`, `last_seen`. A reader is an
event with no written object: no target name **and** no target kind. It is never shown as a derived table. Each derived
object appears once; each reader once per object it read.

```sql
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
```

## Text beside the queries

- Before the notebook's first query: permission (research R6), "empty means not recorded, never nothing depends on
  this", history of about a year and `last_seen`, the meaning of `distance`.
- (a): expected objects and preconditions (workspace stream, `01c` run). `01c` grants to `retail-hq` first, so on a
  workspace without that group (the usual case for `open` mode) it is expected to stop before creating a view; without
  all six region groups it is expected to stop before `v_sales_stream_status`. (a) lists derived objects only, not
  readers.
- (b): the four tables; files behind `bronze_sales`, `dim_store`, `dim_product`; a recorded chain is expected to start at the
  file ingest.
- (c): the expected lists of spec "Expected traces", the expected-absent list, and **reading forward from
  `gold_daily_sales`**: what is built from it (`gold_store_b2b_monthly`, `sales_metrics`; these two names come from the
  definitions in `src/`, because a derived row of the result does not say which object it came from) and the readers
  whose `reads` is `gold_daily_sales` (a dashboard, if recorded; only reader rows can be picked this way). Checks run by the `05c` apply tasks may show as readers. A Genie
  space cannot be told apart from other readers. A dashboard is per dashboard, not per widget.
