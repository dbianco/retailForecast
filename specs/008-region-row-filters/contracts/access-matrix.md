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
