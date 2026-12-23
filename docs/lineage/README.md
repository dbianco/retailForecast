# Lineage walkthrough (F17)

Lineage is the platform's own record of which object was read to write which other object, and by what. It is per object
and per run, never per row: nobody traces an individual sale.

**Nothing here has been run in a workspace.** Whether Databricks Free Edition offers the lineage record is unknown; see
[`gates.md`](../../specs/018-uc-lineage-walkthrough/gates.md).

## Permission

The queries read the system table `system.access.table_lineage`. An administrator has to enable access to it: by default
account admins have it, and a user who is both account admin and metastore admin can grant it. Who holds these roles on
Free Edition is unknown, and the steps to enable the `system.access` schema were not checked for this project.

**This permission exposes the lineage of everything in the metastore, not only of this demo.** The table has no
per-user view, so whoever can read it sees the object names and the activity of every other project there.

No job or script of this project runs these statements. Hand them to an administrator, with your own user name:

```sql
GRANT USE CATALOG ON CATALOG system TO `<your-user>`;
GRANT USE SCHEMA ON SCHEMA system.access TO `<your-user>`;
GRANT SELECT ON TABLE system.access.table_lineage TO `<your-user>`;
```

## Smoke test: does this workspace record lineage?

Run one full `retail_daily` first, then paste this query in the SQL editor. It asks what feeds `gold_daily_sales` and what
reads it.

```sql
SELECT
  CASE WHEN target_table_full_name = 'workspace.retail_demo.gold_daily_sales' THEN 'upstream' ELSE 'downstream' END AS direction,
  CASE
    WHEN target_table_full_name = 'workspace.retail_demo.gold_daily_sales' THEN source_table_full_name
    ELSE target_table_full_name
  END AS other_object,
  source_type,
  target_type,
  entity_type,
  entity_id,
  max(event_time) AS last_seen
FROM system.access.table_lineage
WHERE (
    target_table_full_name = 'workspace.retail_demo.gold_daily_sales'
    OR source_table_full_name = 'workspace.retail_demo.gold_daily_sales'
  )
  AND coalesce(source_table_full_name <> target_table_full_name, TRUE)
GROUP BY ALL
ORDER BY direction, other_object;
```

A self-step (the table written from itself) is left out. A row with no `other_object` is a file location or a reader that
wrote nothing; it does not count for either direction.

| Outcome | What to record in `gates.md` (gate L1) |
| --- | --- |
| At least one `upstream` and one `downstream` row with a non-empty `other_object` | PASS, with the date, direction and edge type (`source_type`, `target_type`, `entity_type`) of each, and separately whether any row has `entity_type` `DASHBOARD_V3` or `DBSQL_DASHBOARD`. No dashboard row does not fail the test |
| The query runs and a direction is missing | The rows. Wait and retry once, since lineage is not immediate; then FAIL, and the Catalog Explorer recipe below is the committed path |
| `system.access` is not offered, or no grant can be obtained | The error. The recipe below is the committed path. PASS only with a real Catalog Explorer screenshot showing one upstream and one downstream edge of `gold_daily_sales`, saved in this folder; otherwise FAIL |
| No workspace | NOT RUN |

## Recipe: the same three questions in Catalog Explorer

Use this when you cannot query the lineage record. It is manual: repeat it after every change. The labels below come from
the Databricks documentation and **have not been checked in a workspace**.

For each question: open **Catalog** in the sidebar, find the object under `workspace` > `retail_demo`, open its
**Lineage** tab and click **See Lineage Graph**. The graph shows one level; the plus icon on a node expands the next one.
Click an edge to see its **Lineage details**.

An object you may not see is shown as `masked`: you need `BROWSE` or `SELECT` on it. The person who deployed the demo owns
the objects and sees them. `bronze_sales` and `silver_sales` are granted to no reader group in either access mode;
`dim_store`, `dim_product` and `gold_daily_sales` are.

As with the queries, a missing edge means "not recorded", never "nothing depends on this".

### 1. (a) What is downstream of the stream table?

1. Open `bronze_sales_stream`. It exists only in a workspace that runs the stream ingest.
2. Expand **downstream** until no node has a plus icon, at most two levels.
3. Expect `v_sales_comparison_all` and `v_sales_stream_status`, then `v_sales_batch_vs_stream` and
   `v_stream_reconciliation_health`. All are views; they exist only after `01c_stream_reconciliation.sql` has run, and
   whether creating a view is recorded has not been checked.

Screenshot pending: the downstream graph of bronze_sales_stream (NOT RUN, gates.md)

**The Kafka boundary.** The graph does not record automatically that the topic `retail.sales.line.v1` feeds this table.
That step is written down by hand in the
[event contract document](../../contracts/events/retail.sales.line.v1.md).

### 2. (b) What is upstream of `gold_daily_sales`, and what wrote each step?

1. Open `gold_daily_sales`.
2. Expand **upstream** twice.
3. Expect `silver_sales`, `dim_store` and `dim_product` at the first level and `bronze_sales` at the second. Behind
   `bronze_sales`, `dim_store` and `dim_product` are uploaded files, which the graph may show as paths.
4. For each edge, open its details and note the pipeline, job or notebook that wrote the step, where one is named.

Screenshot pending: the upstream graph of gold_daily_sales (NOT RUN, gates.md)

Screenshot pending: the details of one edge, naming the writer (NOT RUN, gates.md)

### 3. (c) What would a change to `dim_product` affect?

1. Open `dim_product`.
2. Expand **downstream** on every node until no node has a plus icon.
3. Expect `gold_daily_sales`, `gold_promo_lift` and, behind `gold_daily_sales`, `gold_store_b2b_monthly`. Possible:
   `sales_metrics`, `gold_stock_cover`, `dim_product_catalog`, `dim_product_embedding` and the search index
   `dim_product_catalog_index` (the last three only after the catalog search notebook has run).
4. Read forward from `gold_daily_sales`: `gold_store_b2b_monthly` and `sales_metrics` are built from it according to the
   definitions in `src/`. A dashboard that reads it appears only if it was recorded.
5. Check by hand what the graph is expected to miss: the forecast outputs (`gold_demand_forecast` and its history,
   `forecast_accuracy`, `gold_b2b_known_units`, `gold_b2b_quality`), `pos_forecast_features`, the registered models and,
   through the forecast, `gold_forecast_approved` (the approved lines of the forecast
   review app) and part of `gold_stock_cover`.

Screenshot pending: the downstream graph of dim_product (NOT RUN, gates.md)
