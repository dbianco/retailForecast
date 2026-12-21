# Contract: bundle dashboard resource

```yaml
variables:
  warehouse_id:
    description: SQL warehouse that runs the dashboard queries. Override with --var warehouse_id=<id>
    lookup:
      warehouse: "Serverless Starter Warehouse"

resources:
  dashboards:
    retail_dashboard:
      display_name: Retail sales and demand
      file_path: ./src/dashboards/retail_sales_demand.lvdash.json
      warehouse_id: ${var.warehouse_id}
      dataset_catalog: ${var.catalog}
      dataset_schema: ${var.schema}
      embed_credentials: false
```

- `databricks bundle validate` must pass with this block (CI job `bundle-validate`).
- `databricks bundle deploy` creates or updates and publishes the dashboard; no duplicate on repeat deploys.
- Final field names are confirmed against CLI 1.32.0 during implementation.
