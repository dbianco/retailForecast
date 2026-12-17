# Data Model: F1 CI Pipeline

No persisted data model changes. Entities from the spec map to:

## Check
- A GitHub Actions job: `lint`, `test`, `bundle-validate`.
- Result: success, failure or skipped (fork PRs, `bundle-validate` only).
- Failure detail: file and line (ruff, sqlfluff), test name (pytest), CLI error text (bundle).

## Fixture dataset (test-only, built in `tests/conftest.py`)
- `stores`: 2 rows, columns `store_id, store_name, city, region, store_format, size_sqm, open_date`.
- `products`: 3 rows, columns `product_id, product_name, category, brand, unit_price, unit_cost`.
- `sales`: 2 x 3 x 120 days, columns `sale_date, store_id, product_id, units_sold, unit_price, discount_pct, net_revenue`; a few days removed on purpose to test gap filling.
- `promotions`: 1 row with `product_id, region, start_date, end_date, discount_pct` (end date after the last sale date).
- Rules: seeded, deterministic, no file written.

## Workspace credential
- GitHub secrets `DATABRICKS_HOST` and `DATABRICKS_TOKEN`, scoped to an environment. Never in files, never echoed.

## Generator interface (new module `retail_datagen`)
- `generate(seed) -> GeneratedData(stores, products, promos, sales)`
- `write_all(data, out_dir)` writes the same file layout as today.
- Invariant: output equals current `data/` (stores, products, promotions, monthly sales CSVs).
