# Contract: smoke test (T001, FR-001)

Run in a SQL editor by the walker after one full `retail_daily` run. It is a query to paste, not a script in the repo;
`docs/lineage/README.md` carries it. Columns: those of FR-003 only.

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

A self-step (the table written from itself) is left out, so it cannot count as either direction. Rows with no other
table (a file location or a reader) stay, for the dashboard check.

| Outcome | Record in `gates.md` |
| --- | --- |
| At least one `upstream` and one `downstream` row with a non-empty `other_object` | PASS, with direction and edge type (`source_type`, `target_type`, `entity_type`) of each, and separately whether any row has `entity_type` `DASHBOARD_V3` or `DBSQL_DASHBOARD` |
| Query runs, a direction is missing | Record the rows; wait and retry once (latency is not documented); then FAIL, recipe is the committed path |
| `system.access` not offered or no grant obtainable | Name the error; recipe is the committed path. PASS only with a real Catalog Explorer screenshot showing one upstream and one downstream edge of `gold_daily_sales`, as `docs/plan.md` says; otherwise FAIL |
| No workspace | `[X] NOT RUN`, pointer to "Unverified" |
