# Access contract

Grants are made object by object:

- **Filtered objects** (every row below with a restriction, including `sales_metrics`): `SELECT` to `account users`. A user in none of the seven groups can query them and gets zero rows.
- **Chain-wide objects** (the rows marked chain-wide, FR-013): `SELECT` to the seven groups only.
- **Filtered, seven groups only** (F14): the object has a row filter and `SELECT` goes to the seven groups, never to
  `account users`.
- **Region filter, not granted** (F16): the object has a row filter and no `SELECT` for anyone; readers go through views.
- `USE CATALOG` and `USE SCHEMA`: to `account users`.

Nothing else is granted.

| Object | Built by | Restriction | Applied in |
|---|---|---|---|
| `dim_store` | pipeline | region filter | pipeline SQL |
| `gold_daily_sales` | pipeline | region filter | pipeline SQL |
| `gold_crm_opportunities` | pipeline | region filter | pipeline SQL |
| `gold_store_b2b_monthly` | pipeline | region filter | pipeline SQL |
| `gold_b2b_contracts` | pipeline | region filter | pipeline SQL |
| `dim_crm_customer` | pipeline | any-region filter, email mask | pipeline SQL |
| `gold_customer_health` | pipeline | any-region filter | pipeline SQL |
| `gold_demand_forecast` | notebook | region filter | `05c_apply_access.sql` |
| `gold_demand_forecast_history` | notebook | region filter | `05c_apply_access.sql` |
| `forecast_accuracy` | notebook | region filter | `05c_apply_access.sql` |
| `gold_b2b_known_units` | notebook | region filter | `05c_apply_access.sql` |
| `gold_forecast_approved` | `05c`, filled by `06_sync_approvals.py` (F9) | region filter | `05c_apply_access.sql` |
| `pos_forecast_features` | `05c`, filled by `08_build_feature_table.py` (F14) | region filter, seven groups only | `05c_apply_access.sql` |
| `gold_stock_cover` | view | `WHERE retail_can_see_region(region)` | `05_stock_cover.sql` |
| `sales_metrics` | metric view | through `gold_daily_sales` | none |
| `dim_product`, `dim_promotion`, `gold_promo_lift`, `gold_b2b_quality`, `replenishment_params` | various | chain-wide (FR-013) | none |
| `feature_build_log`, `feature_publish_log`, `feature_deploy_log` | `05c`, filled by F14 | chain-wide (FR-013) | none |
| `v_feature_freshness` | view in `05c` (F14) | chain-wide (FR-013) | none |
| `dim_product_catalog`, `dim_product_embedding` | `05c` creates, filled by `07_catalog_vector_index.py` (F15) | chain-wide (FR-013) | none |
| `gold_opportunity_sentiment_cache`, `gold_weekly_at_risk_digest_cache` | `09_crm_ai_setup.sql`, filled by `09b_crm_ai_fill.py` (F16) | region filter, not granted | `09_crm_ai_setup.sql` |
| `crm_ai_run_log` | `09_crm_ai_setup.sql`, filled by `09b_crm_ai_fill.py` (F16) | chain-wide (FR-013) | none |
| `gold_opportunity_sentiment`, `gold_weekly_at_risk_digest` | view in `09_crm_ai_setup.sql` (F16) | region filter | `09_crm_ai_setup.sql` |

Also: `EXECUTE` is not granted on the functions unless G2 shows that querying needs it.

## F16: AI on CRM notes

`09_crm_ai_setup.sql` also creates `crm_ai_settings`, `v_crm_sentiment_input` and `v_crm_digest_input`. They are internal,
unfiltered in their own definition and granted to no one. F16 grants are in `09c_crm_ai_grants.sql`, or in
`09c_crm_ai_grants_open.sql` in open access mode, never in `05c`.

## Service principals of F14

Also outside the table. `pos_forecast_features` is granted to the scoring principal by `08b_publish_online_features.py`
(`step=deploy`, run by the table's owner), and `scripts/f14_setup.py` grants the publisher principal `SELECT` on it and on
`feature_build_log`, and `SELECT` and `MODIFY` on `feature_publish_log`. The scoring principal is in no `retail-*` group, so
the row filter returns it no rows of the offline table. The online copy in Lakebase has no row filter
(`specs/014-model-serving-feature-store/research.md` R9).

## On-demand stream views (F13)

Outside the table above, which lists what `05c_apply_access.sql` and the pipelines apply. `v_sales_stream_status` and
`v_stream_reconciliation_health` hold no store, product or region rows and are chain-wide (FR-013 of this spec):
`src/01c_stream_reconciliation.sql` grants each to the seven groups, and `src/01d_stream_observer_grants.sql` to the
observer service principal of F13. `v_sales_batch_vs_stream` stays a filtered object. `v_sales_comparison_all` is
internal: it has per-store rows and no filter, and is granted to no one (a test enforces it). These views exist only
after the on-demand `stream_reconciliation` job ran.
