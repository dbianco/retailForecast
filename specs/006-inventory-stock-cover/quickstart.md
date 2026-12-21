# Quickstart: validate F6

Prerequisites: `pip install -r requirements-dev.txt`.

1. Generate and check the inventory: `python src/01_generate_data.py ./data`, then `git status data/sales` shows no change (SC-007) and `data/inventory/` exists.
2. Run the checks: `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`. Expect the new `tests/test_inventory_generator.py` and `tests/test_stock_cover_sql.py` to pass (invariants in [inventory_csv.md](./contracts/inventory_csv.md), cases in [stock_cover.md](./contracts/stock_cover.md) and [low_cover_alert.md](./contracts/low_cover_alert.md)).
3. Workspace dry-run: `databricks bundle validate`, `deploy`, `run retail_daily`. Expect `silver_inventory` with no dropped rows, then `SELECT COUNT(*), COUNT(DISTINCT store_id, product_id) FROM gold_stock_cover` giving 480 and 480.
4. Create the alert from the query file, run it, expect the at-risk pairs listed; confirm the alert feature works on Free Edition (research R6) and record the result in the README.
5. Add dataset 11 to the dashboard and check the lowest cover sorts first (SC-004).
