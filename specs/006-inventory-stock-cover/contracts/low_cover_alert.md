# Contract: low-cover alert

Query file `src/05b_low_cover_alert.sql`: `SELECT store_name, product_name, stock_on_hand, cover_days FROM workspace.retail_demo.gold_stock_cover WHERE at_risk ORDER BY cover_days`.
Alert condition: row count greater than 0. The threshold is not in the query, it comes from `replenishment_params` through `at_risk`.
Schedule: after the daily job (06:00 America/Argentina/Cordoba plus margin). Notification: the workspace alert page only; external destinations are out of scope.
Test: lower one product's stock in a DuckDB fixture and assert the query returns that product; healthy stock returns no rows.
