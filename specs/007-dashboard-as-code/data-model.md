# Data Model: Dashboard as Code

No tables are added or changed. The entities are files and settings.

## Dashboard definition (`src/dashboards/retail_sales_demand.lvdash.json`)
- `datasets[]`: `name` (matches the dataset name in `03_dashboard_queries.sql`), `displayName`, `queryLines[]` (SQL, unqualified table names).
- `pages[]`: three pages, each with `name`, `displayName`, `layout[]` of widgets with `position` and `widget`.
- `widget`: `name`, `queries[]` (each refers to a dataset name and fields), `spec` (type, encodings, band settings).
- Rules: dataset names unique; every widget query refers to an existing dataset; no catalog or schema literal in any query; file equals its own 2-space pretty-print.

## Deployment variables (`databricks.yml`)
- `catalog` (default `workspace`), `schema` (default `retail_demo`): existing.
- `warehouse_id`: new, lookup of the Free Edition serverless warehouse, overridable.

## Dashboard resource (`retail_dashboard`)
- `display_name`: "Retail sales and demand".
- `file_path`, `warehouse_id`, `dataset_catalog`, `dataset_schema`, `embed_credentials`.
- State: created or updated and published on each deploy; the Git file wins over workspace edits.

## Query file (`src/03_dashboard_queries.sql`)
- 11 blocks headed `-- Dataset N: name`; kept as documentation; must match the JSON (name and normalized query).
