# Contract: forecast tables

## gold_demand_forecast (one row per store, product, day; latest run)

Existing columns unchanged: sale_date, store_id, product_id, category, region, discount_pct, forecast_units, forecast_p10, forecast_p90, model_version, created_at, run_id.

New:
- `b2b_units` DOUBLE, >= 0, rounded to 1 decimal. 0 for stores without active contracts.
- `forecast_total` DOUBLE = `forecast_units` + `b2b_units`.

Guarantees: `forecast_units`, `forecast_p10`, `forecast_p90` are identical to the values produced without this feature; `0 <= p10 <= forecast_units <= p90` still holds; for each store, category and day, the sum of `b2b_units` over products equals `gold_b2b_known_units.b2b_units` (within rounding of 0.1 per row).

## gold_b2b_known_units

store_id STRING, category STRING, sale_date DATE, b2b_units DOUBLE, contract_count INT, run_id STRING.

## gold_b2b_contracts (pipeline view)

See data-model.md. `usable = false` rows have `unusable_reason` set and never produce units.

## Dashboard and Genie

Dataset 5 in `03_dashboard_queries.sql` shows retail (`forecast_units`) and B2B (`b2b_units`) as separate series; no query adds `expected_revenue` to retail revenue. Genie instructions document `b2b_units` and `forecast_total`.
