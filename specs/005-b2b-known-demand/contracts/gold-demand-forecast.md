# Contract: `gold_demand_forecast` with B2B rows (F5)

This contract **extends** F4's accepted contract, [specs/004-forecast-prediction-intervals/contracts/gold-demand-forecast.md](../../004-forecast-prediction-intervals/contracts/gold-demand-forecast.md), and does not edit it. If F5 is built before F4, the F4 columns below simply do not exist yet (research R13). The table is still written by `src/04_demand_forecast.py` with `mode("overwrite")` and `overwriteSchema=true`, in **one** write of retail plus B2B rows.

## Columns

| Column | Spark type | Status vs F4 | Retail row | B2B row |
|---|---|---|---|---|
| `sale_date` | DATE | unchanged | forecast day | forecast day |
| `store_id` | STRING | unchanged | | serving store (store tag) |
| `product_id` | STRING | **nullable** | product | **NULL** |
| `category` | STRING | unchanged | product category | contract category |
| `region` | STRING | unchanged | | store's region |
| `demand_type` | STRING | **new**, NOT NULL | `'retail'` | `'b2b'` |
| `discount_pct` | DOUBLE | **nullable** | planned discount | **NULL** |
| `forecast_units` | DOUBLE | unchanged | point forecast, 1 decimal | B2B units, 1 decimal, > 0 |
| `forecast_p10` | DOUBLE | F4 | low estimate | `= forecast_units` |
| `forecast_p90` | DOUBLE | F4 | high estimate | `= forecast_units` |
| `model_version` | BIGINT | unchanged | point model version | same value as retail rows |
| `model_version_p10`, `model_version_p90` | BIGINT | F4 | | same values as retail rows |
| `model_set_run_id` | STRING | F4 | | same value as retail rows |
| `created_at` | TIMESTAMP | unchanged | | same value |

Column order: F4's order, with `demand_type` inserted right after `region`. No customer name, customer id or opportunity id appears in any row (FR-012; access by region is F7).

## Guarantees

F4's guarantees, as they read with F5:
1. Every row: `0 ≤ forecast_p10 ≤ forecast_units ≤ forecast_p90`, no NULL in the three columns. **All rows** (FR-017).
2. One distinct `model_set_run_id`, `model_version`, `model_version_p10` and `model_version_p90`. **All rows.**
3. The table is overwritten only after the model set is registered and aliased (F4 R13). B2B units are computed before any registration (F5 R12), so a B2B failure leaves the old table and the old aliases in place (FR-016). Repair round 2: this includes building the B2B table rows (`b2b_forecast_rows`) and checking them (`validate_b2b_rows`), which happen in the same pre-registration step; after the aliases move, only the run values are added to those rows before the single overwrite. A failure of that overwrite itself (for example a Spark write error) is the F4 case covered by the recovery note in the notebook (section 3).
4. `forecast_units` on **retail rows** equals a run without F5 on the same data (FR-011, SC-003, US1-4).

New with F5:
5. `product_id IS NULL` ⇔ `demand_type = 'b2b'`, and `discount_pct IS NULL` ⇔ `demand_type = 'b2b'`.
6. Uniqueness: (`sale_date`, `store_id`, `product_id`) on retail rows; (`sale_date`, `store_id`, `category`) on B2B rows.
7. B2B rows exist only for days with units > 0 (FR-015). There are at most stores × categories × 28 (1,680 on demo data).
8. Retail row count is unchanged: 13,440 on demo data. F4's V2 check "13,440 rows" reads as `COUNT_IF(demand_type = 'retail')`.
9. **Total** demand for any (store, category, day) = `SUM(forecast_units)` over all rows with that store, category and day, with no filter on `demand_type`. The same holds for `forecast_p10` and `forecast_p90` (FR-013).

## Table comment

```
Daily unit forecast for the next 28 days. demand_type = 'retail': one row per store and product (model forecast;
forecast_p10 / forecast_p90 = 10th / 90th percentile of daily units, do not sum them over several days as an 80%
interval). demand_type = 'b2b': one row per store and category with units from won Odoo B2B contracts (monthly value
/ average category price / days in month); product_id and discount_pct are NULL and p10 = p90 = forecast_units.
Total demand for a store and category = SUM(forecast_units) over both types. Models: <MODEL_NAME> v<version>,
<MODEL_NAME>_p10 v<version_p10>, <MODEL_NAME>_p90 v<version_p90>; MLflow run <run_id>.
```
Before F4, the parts about p10 and p90 and the extra versions are left out. The wording may change, but it must explain both row types, the NULLs and how to total them (FR-013).

## Before the F5 CRM columns are deployed (repair round 1)

Until the CRM pipeline change (T032) is live, `gold_crm_opportunities` has no `b2b_category`, `active`, `contract_start_date` or `contract_end_date`. The notebook checks the table's columns before reading it. If any is missing (or the table does not exist), it skips the B2B step: it prints and warns `B2B known demand skipped: ...` with the missing column names, tags the `backtest` and `final` runs with `b2b_skipped_reason`, logs zero B2B counts and writes retail rows only. Retail values, the retail row count (13,440 on demo data, F4 V2) and every F4 metric are the same as without F5; the table still has `demand_type` (`'retail'` on every row), so datasets 5 and 6 work. This is not a B2B computation failure in the sense of FR-016: any error after the columns are found still stops the run before registration. Offline evidence: `tests/test_notebook_b2b.py`.

## Consumers

Dataset 5 (changed: retail and B2B as separate series), dataset 6 (retail only, explicit filter) and Genie (instructions and one sample question) are covered in [consumers.md](./consumers.md). F6 and F9 later must filter on `demand_type` for product-level use, and may add B2B rows for store and category totals.
