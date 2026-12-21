# Contract: dashboard dataset 11 — `stock_cover`

Reads `workspace.retail_demo.gold_stock_cover` joined to `dim_store` and `dim_product` for the labels.

Columns (in order):

- `store_name` STRING
- `product_name` STRING
- `category` STRING
- `stock_on_hand` INT
- `cover_days` DOUBLE, NULL when average forecast demand is zero
- `days_used` INT
- `suggested_order_units` INT
- `at_risk` BOOLEAN

Order: `cover_days` ASC, NULLs last, then `store_name`, `product_name`. The ascending-with-NULLs-last rule is what lets US5 and SC-004 ("identify every pair with under 3 days of cover in under one minute") hold: the first rows on the dashboard are always the riskiest ones, pairs with undefined cover sit at the bottom and are not confused with at-risk pairs.

Scale: 480 rows per day (12 stores × 40 products), one snapshot per latest inventory date.

Reproducibility: the DuckDB test in `tests/test_stock_cover_sql.py` runs this query against the committed `data/inventory/` and `data/sales/` fixtures and asserts the top-10 rows byte-for-byte, so a drift in either the generator or the view surface here first. The generator tests (`tests/test_inventory_generator.py`) cover the regeneration-vs-committed risk: sales hashes for seed 42 and inventory determinism.
