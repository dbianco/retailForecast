# Data model: Open access mode

No table, column or file format is added or changed. The mode only changes function bodies and the readers of existing objects.

## Access mode (deploy-time setting)

| Name | Where | Values | Default |
| --- | --- | --- | --- |
| `access_mode` | bundle variable, passed to `access_mode_check` and to the two condition tasks; also a widget of `06_sync_approvals.py` and a flag of `odoo_writeback.py` | `enforced`, `open` | `enforced` |
| `dashboard_readers` | bundle variable (complex) | list of `{level: CAN_READ, group_name}` | the seven `retail-*` groups |

Never inferred from the workspace; any other value stops the run (FR-002).

## Access functions (same names and signatures in both modes)

| Function | `enforced` | `open` |
| --- | --- | --- |
| `retail_can_see_region(region STRING) -> BOOLEAN` | `retail-hq`, or the group of the region; else false (null region: HQ only) | true for every input, null included |
| `retail_can_see_any_region(regions ARRAY<STRING>) -> BOOLEAN` | `retail-hq`, or the group of any listed region | true for every input, null and empty array included |
| `retail_mask_email(email STRING) -> STRING` | email for `retail-hq`, `***` for others, null stays null | the input, unchanged |

## Grant set

| Objects | `enforced` | `open` |
| --- | --- | --- |
| filtered objects (14) | `account users` | `account users` |
| chain-wide objects (`dim_product`, `dim_promotion`, `gold_promo_lift`, `gold_b2b_quality`, `replenishment_params`, the F14 table and logs, `v_feature_freshness`, the two F15 tables) | seven groups | `account users` |
| `USE CATALOG`, `USE SCHEMA` | `account users` | `account users` |
| schema or volume `SELECT` | never | never |

## State

`enforced` to `open`: group grants stay, `account users` grants are added (widens access). `open` to `enforced`: functions regain their bodies, group grants are added, nothing is dropped (D7).
