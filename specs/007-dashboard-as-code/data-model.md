# Data model: Dashboard as code (F8)

**Date**: 2026-12-28 | **Plan**: [plan.md](./plan.md) | **Research**: [research.md](./research.md)

F8 adds **no data objects** (FR-013). The entities below are configuration and evidence artefacts. Part A lists the tables the dashboard reads. Every one is created by a file on `nsandrin-clean`, and none has been observed in a workspace. Part B lists objects that exist only in the F4 to F6 designs and are **not available**.

## Part A: actual tables and views read by the ten datasets

The catalog and schema come from `var.catalog`/`var.schema` (defaults `workspace`/`retail_demo`); queries in the definition are unqualified (research R2). The columns listed are the ones the dataset reads, taken from `src/03_dashboard_queries.sql`.

| Object | Kind | Created by (on this branch) | In the bundle? | Columns the datasets read | Datasets |
| --- | --- | --- | --- | --- | --- |
| `gold_daily_sales` | pipeline table | `src/pipeline/retail_pipeline.sql` | yes (pipeline) | `sale_date`, `net_revenue`, `units_sold`, `gross_margin`, `category` | 1, 5 |
| `sales_metrics` | metric view | `src/02_metric_view.sql` (hand-run) | **no** | dims `sale_month`, `category`, `region`, `store_name`, `store_format`, `sale_date`; measures `revenue`, `gross_margin`, `units_sold`, `margin_pct`, `promo_revenue_share` | 2, 3 |
| `gold_promo_lift` | pipeline table | `retail_pipeline.sql` | yes (pipeline) | `category`, `discount_pct`, `promo_days`, `lift_pct` | 4 |
| `gold_demand_forecast` | table written by notebook | `src/04_demand_forecast.py` | yes (job task 2), only once run | `sale_date`, `category`, `forecast_units`, `store_id`, `product_id` | 5, 6 |
| `forecast_accuracy` | table written by notebook | `src/04_demand_forecast.py` | yes (job task 2), only once run | `store_id`, `product_id`, `category`, `wape`, `bias` | 6 |
| `dim_store` | pipeline table | `retail_pipeline.sql` | yes (pipeline) | `store_id`, `store_name` | 6 |
| `dim_product` | pipeline table | `retail_pipeline.sql` | yes (pipeline) | `product_id`, `product_name` | 6 |
| `gold_crm_opportunities` | pipeline table | `src/pipeline/crm_pipeline.sql` | yes (pipeline), rows need CRM files | `region`, `stage`, `status`, `expected_revenue`, `weighted_revenue`, `industry`, `days_to_close`, `lost_reason` | 7, 9, 10 |
| `gold_store_b2b_monthly` | pipeline materialized view | `crm_pipeline.sql` | yes (pipeline) | `month`, `region`, `retail_revenue`, `b2b_new_monthly_contract_value`, `b2b_deals_won` | 8 |

Notes:
- `gold_store_b2b_monthly` coalesces B2B values to 0 (`crm_pipeline.sql` lines 687–689). Without CRM data, dataset 8 shows a B2B line at **0**, which is not evidence of CRM data.
- None of these objects is created by `databricks bundle deploy` alone. Deploy creates the pipeline and job definitions, and a pipeline run or forecast run creates the tables.

## Part B: planned only (F4–F6 designs), NOT available

The definition MUST NOT reference these (FR-002, contract C-D4). The offline test greps for these names.

| Planned object | Source design | Kind |
| --- | --- | --- |
| `forecast_p10`, `forecast_p90` | F4 `specs/004-forecast-prediction-intervals` | columns on `gold_demand_forecast` |
| `model_set_run_id` (run identifier) | F4 | column on `gold_demand_forecast` |
| band version of dataset 5 | F4 | dataset change |
| `demand_type` (B2B marker) and B2B forecast rows | F5 `specs/005-b2b-known-demand` | column/rows on `gold_demand_forecast` |
| category on the CRM tables | F5 | column |
| `silver_inventory`, `gold_stock_cover` | F6 `specs/006-inventory-stock-cover` | tables |
| `stock_cover_watchlist` (eleventh dataset) | F6 | dataset |

When those features are built, their dashboard changes go through the F8 edit loop, and the drift test (C-D3) forces the JSON and the SQL copy to change together.

## Part C: F8 configuration entities

### Dashboard definition (`src/dashboards/retail_sales_and_demand.lvdash.json`)

| Field | Rule |
| --- | --- |
| `datasets[]` | exactly 10; `displayName` ∈ the ten names, each once (C-D2) |
| `datasets[].queryLines` | joined text equals the SQL-file query after normalisation (C-D3); unqualified table names only (C-D4) |
| `datasets[].catalog` / `.schema` | absent (C-D5) |
| `pages[]` | exactly 3: retail sales (datasets 1–4), forecast (5–6), B2B (7–10) (C-D6) |
| widgets | per [contracts/dashboard-definition.md](./contracts/dashboard-definition.md) §Widgets; KPI comparisons per FR-005 |
| forbidden content | no warehouse id, URL, e-mail, user name, token (C-D7) |
| layout | canonical JSON (C-D8) |

### Deployment variables (`databricks.yml` → `variables`)

| Variable | Default | Used by |
| --- | --- | --- |
| `catalog` | `workspace` | dashboard `dataset_catalog` |
| `schema` | `retail_demo` | dashboard `dataset_schema` |
| `warehouse_id` | lookup `warehouse: "Serverless Starter Warehouse"` | dashboard `warehouse_id` |

Rule: the defaults of `catalog`/`schema` equal the literals in the pipeline (`catalog`, `schema`) and in the forecast task (`base_parameters.catalog`, `.schema`) (C-B4, research R3).

### Deployed dashboard (in a workspace)

- One per bundle target. The display name is "Retail sales and demand", plus the development-mode prefix on target `dev`.
- States: `absent` → (deploy) → `published` → (definition changed + deploy) → `published` (same id) → (edited in workspace) → `drifted` → (deploy) **refused** unless `--force` → (generate + commit + deploy) → `published`.

### Operator checklist result

| Field | Values |
| --- | --- |
| step id | B1…V6 (see [contracts/operator-checklist.md](./contracts/operator-checklist.md)) |
| date | ISO date |
| environment type | e.g. "Free Edition, fresh workspace"; **no** URL, user or e-mail |
| outcome | `passed` \| `failed` \| `pending` |
| reason | required when `failed` or `pending` |

Rule: a step that was not run is `pending`; nothing is `passed` without an operator having run it.
