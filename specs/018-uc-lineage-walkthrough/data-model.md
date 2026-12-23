# Data model: lineage walkthrough

Nothing is created in Unity Catalog. No table, view, job, grant or pipeline changes.

## Read: `system.access.table_lineage` (owned by the platform)

| Column | Use |
| --- | --- |
| `source_table_full_name`, `target_table_full_name` | the two ends of a step |
| `source_path` | name of a source that is a file location |
| `source_type` | kind of the source object; never the writer |
| `target_type` | kind of the written object; NULL with no target name means a read-only event |
| `entity_type` | kind of what ran (writer or reader); NULL shown as `unrecorded` |
| `entity_id` | identifier of what ran, may be NULL |
| `event_time` | `last_seen` of a step, object or reader |

## Derived, inside one query only

| Entity | Fields | Rules |
| --- | --- | --- |
| Step | source (name or location), target, source kind, writer kind, writer id, last seen | one per source and target; self-steps dropped |
| Trace node | object, distance | each once, fewest recorded steps; the start is not listed |
| Consumer | object read, reader kind, reader id, last seen | no target name and no target kind; never listed as derived |

## Manual step (a document, not data)

Topic `retail.sales.line.v1` → `workspace.retail_demo.bronze_sales_stream`
([contracts/documents.md](./contracts/documents.md)).

## Expected lists (test fixture, from the definitions in `src/`)

| Start | Recorded-expected | Possible | Expected absent |
| --- | --- | --- | --- |
| `bronze_sales_stream`, down | none (all four objects are views) | `v_sales_comparison_all`, `v_sales_stream_status`, `v_sales_batch_vs_stream`, `v_stream_reconciliation_health` | every table |
| `gold_daily_sales`, up | `silver_sales`, `bronze_sales`, `dim_store`, `dim_product` | file locations | |
| `dim_product`, down | `gold_daily_sales`, `gold_promo_lift`, `gold_store_b2b_monthly` | `sales_metrics`, `gold_stock_cover`, `dim_product_catalog`, `dim_product_embedding`, `dim_product_catalog_index` | `gold_demand_forecast`, `gold_demand_forecast_history`, `forecast_accuracy`, `gold_b2b_known_units`, `gold_b2b_quality`, `gold_forecast_approved`, `pos_forecast_features`, models `demand_forecast*` |

The pipeline may also record internal objects of its materialized views; unknown until gate L3.
