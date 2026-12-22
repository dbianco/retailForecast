# Contract: bundle resources and sync

## `databricks.yml`

| Resource | Content |
| --- | --- |
| `postgres_projects.forecast_review` | the one Lakebase project (default `production` branch); `lifecycle.prevent_destroy: true` |
| `postgres_catalogs.forecast_review` | `catalog_id: ${var.review_catalog}` (default `retail_review`), `postgres_database: databricks_postgres`, that branch |
| `apps.forecast_review` | `source_code_path: ./apps/forecast_review`; `user_api_scopes`; resources `postgres` (`CAN_CONNECT_AND_CREATE`) and `sql_warehouse` (`CAN_USE`, `${var.warehouse_id}`); env: warehouse id, Lakebase endpoint name, catalog, schema; `CAN_USE` for the seven `retail-*` groups |
| `jobs.retail_sync_approvals` | task `sync` = `src/06_sync_approvals.py`; `max_concurrent_runs: 1`, queue enabled |
| `jobs.retail_daily` | new task `sync_approvals` (`run_job_task`), depends on `apply_access` |

Exact field values (branch and database resource names, endpoint name) are confirmed in gate G2.

## App start

The app runs `schema.sql` (idempotent, under an advisory lock): schema `forecast_review`, table, indexes, triggers, view.

## Sync

- Source: `<review_catalog>.forecast_review.approved_line`. Target: `gold_forecast_approved`.
- Inserts rows whose (`store_id`, `category`, `week_start`) is not in the target; sets `synced_at`.
- Source view missing (the app never started): prints so and succeeds. Any other error, including a missing catalog, fails the task.
- Prints the number of source and inserted rows.

## `05c_apply_access.sql`

`CREATE TABLE IF NOT EXISTS gold_forecast_approved`, then `SET ROW FILTER ... ON (region)`, then `GRANT SELECT ON TABLE` to `account users`.
