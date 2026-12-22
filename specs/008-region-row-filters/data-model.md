# Data model

## Groups
`retail-hq` and `retail-region-{amba,centro,cuyo,noa,patagonia,costa}`. Created and filled by a workspace admin.

## Functions (`workspace.retail_demo`)
| Function | Returns true or value when |
|---|---|
| `retail_can_see_region(region STRING)` | HQ, or member of the region's group. NULL gives false for non-HQ |
| `retail_can_see_any_region(regions ARRAY<STRING>)` | HQ, or member of any listed region's group. Empty gives false for non-HQ |
| `retail_mask_email(email STRING)` | email for HQ, `***` otherwise (NULL stays NULL) |

## Column changes
| Object | Change | Source |
|---|---|---|
| `bronze_odoo_res_partner` | `email STRING` schema hint | extract |
| `dim_crm_customer` | `email STRING` (masked), `regions ARRAY<STRING>` (sorted, distinct, possibly empty) | pipeline |
| `gold_b2b_contracts` | `region STRING` | from `gold_crm_opportunities` |
| `gold_b2b_known_units` | `region STRING` | `dim_store` by `store_id` |
| `forecast_accuracy` | `region STRING` | `dim_store` by `store_id` |

## Invariants
- HQ row counts and totals are unchanged (SC-002).
- The six regional results plus the rows with NULL region equal the HQ result (SC-004).
- A customer with opportunities in two regions is visible to both; with none, to HQ only.
- `forecast_units`, `forecast_p10`, `forecast_p90` are unchanged.
