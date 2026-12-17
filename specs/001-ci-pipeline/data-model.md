# Data Model: F1 CI Pipeline

No database or pipeline table changes. Entities are files and repository settings.

## Check
- Fields: name (`lint` | `test` | `bundle-validate`), trigger (pull_request to `main`), status (success, failure, skipped), log.
- Rule: each check is its own job so each reports separately (FR-002).

## Fixture dataset (`tests/fixtures/`)
- `stores.csv`: columns as in `data/stores/stores.csv`; exactly 2 rows.
- `products.csv`: columns as in `data/products/products.csv`; exactly 3 rows.
- `sales.csv`: columns `sale_date, store_id, product_id, units_sold, unit_price, discount_pct, net_revenue`; 120 consecutive days x 2 x 3 = 720 rows; no deliberate bad rows.
- `promotions.csv`: columns as in `data/promotions/promotions.csv`; only the 3 product ids; at least one region-limited and one chain-wide promotion, one starting after the last sale date.
- Validation: a test asserts the counts 2 / 3 / 120 days.

## Required-check rule (GitHub setting)
- Applies to: branch `main`. Required contexts: `lint`, `test`, `bundle-validate`.
- Not stored in the repo; documented.

## Workspace credential (GitHub secrets)
- `DATABRICKS_HOST`: workspace URL. `DATABRICKS_TOKEN`: personal access token.
- Lives only in repository secrets; read as step env in `bundle-validate`. Rotation steps documented.

## Generator module state
- Constants (`SEED`, `START`, `END`, `PROMO_END`) stay as module constants. `generate(out_dir, seed)` returns the dict of DataFrames (`stores`, `products`, `promotions`, `sales`) as well as writing files, so tests can inspect them without disk.
