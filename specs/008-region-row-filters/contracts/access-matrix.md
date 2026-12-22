# Access contract

Grants are made object by object:

- **Filtered objects** (every row below with a restriction, including `sales_metrics`): `SELECT` to `account users`. A user in none of the seven groups can query them and gets zero rows.
- **Chain-wide objects** (the last row, FR-013): `SELECT` to the seven groups only.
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
| `gold_stock_cover` | view | `WHERE retail_can_see_region(region)` | `05_stock_cover.sql` |
| `sales_metrics` | metric view | through `gold_daily_sales` | none |
| `dim_product`, `dim_promotion`, `gold_promo_lift`, `gold_b2b_quality`, `replenishment_params` | various | chain-wide (FR-013) | none |

Also: `EXECUTE` is not granted on the functions unless G2 shows that querying needs it.

## On-demand stream views (F13)

Outside the table above, which lists what `05c_apply_access.sql` and the pipelines apply. `v_sales_stream_status` and
`v_stream_reconciliation_health` hold no store, product or region rows and are chain-wide (FR-013 of this spec):
`src/01c_stream_reconciliation.sql` grants each to the seven groups, and `src/01d_stream_observer_grants.sql` to the
observer service principal of F13. `v_sales_batch_vs_stream` stays a filtered object. `v_sales_comparison_all` is
internal: it has per-store rows and no filter, and is granted to no one (a test enforces it). These views exist only
after the on-demand `stream_reconciliation` job ran.
