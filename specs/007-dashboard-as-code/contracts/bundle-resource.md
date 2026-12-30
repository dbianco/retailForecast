# Contract C-B: bundle variables and dashboard resource

**File**: `databricks.yml` | **Requirements**: FR-007 to FR-013, US3

Changes are limited to adding a top-level `variables:` block and a `resources.dashboards` entry (FR-013). The existing `bundle`, `resources.pipelines`, `resources.jobs` and `targets` blocks stay **byte-identical**. The CI workflow is not changed.

## Intended shape (design, not yet applied)

```yaml
variables:
  catalog:
    description: Catalog the dashboard reads from. Must equal the pipeline's catalog and the forecast task's catalog parameter.
    default: workspace
  schema:
    description: Schema the dashboard reads from. Must equal the pipeline's schema and the forecast task's schema parameter.
    default: retail_demo
  warehouse_id:
    description: SQL warehouse the dashboard runs on. Override with --var warehouse_id=<id> on other workspaces.
    lookup:
      warehouse: "Serverless Starter Warehouse"

resources:
  # pipelines: and jobs: unchanged
  dashboards:
    retail_sales_and_demand:
      display_name: Retail sales and demand
      file_path: ./src/dashboards/retail_sales_and_demand.lvdash.json
      warehouse_id: ${var.warehouse_id}
      dataset_catalog: ${var.catalog}
      dataset_schema: ${var.schema}
```

## Rules

| Id | Rule | Check |
| --- | --- | --- |
| C-B1 | `resources.dashboards.retail_sales_and_demand.file_path` points at the C-D file, and that file exists. | [test] for file existence; `bundle validate` [CI/operator, pending] |
| C-B2 | `dataset_catalog` and `dataset_schema` are set from `${var.catalog}` and `${var.schema}`, and nothing in the JSON overrides them (C-D5). | [test] text check; key support in CLI 1.32.0: `bundle validate` [pending] |
| C-B3 | `warehouse_id` comes from `${var.warehouse_id}`, whose default is a name lookup. No literal id appears in `databricks.yml` or the JSON. | [test] text check; lookup resolution: `bundle validate` [pending] |
| C-B4 | The defaults of `var.catalog` and `var.schema` equal the literals `catalog:` and `schema:` of `resources.pipelines.retail_pipeline` and `base_parameters.catalog` and `.schema` of task `demand_forecast`. | [test] (research R3) |
| C-B5 | The pipeline and job blocks are unchanged from `nsandrin-clean` at plan time. | review diff [manual] |
| C-B6 | Deploy creates exactly one dashboard and later deploys update it in place. | [operator] D4, U3 (pending) |
| C-B7 | A deploy over a dashboard edited in the workspace stops with a "modified remotely" error. The operator does **not** use `--force`, and pulls the edits with `databricks bundle generate dashboard --resource retail_sales_and_demand --force` instead. | [operator] U5 (pending) |

## Behaviour by target

- `dev` (the only target, `mode: development`): the deployed name carries the development-mode prefix. Variables use their defaults unless overridden.
- No new target is added (spec Assumptions).

## Not in scope

- Creating a warehouse, permissions beyond the deploy defaults, schedules or subscriptions on the dashboard.
- Moving the metric view into the bundle.
- Switching the pipeline or forecast task to the variables (research R3).
