# Quickstart: validating B2B known demand

Prerequisites: `pip install -r requirements-dev.txt`; for the workspace steps, the bundle deployed and the sample data loaded (README steps).

## 1. Unit checks (local, no Databricks)

```bash
ruff check . && sqlfluff lint src && pytest --cov --cov-fail-under=80
```
Expect new tests for: the daily-units rule (28, 29, 30, 31-day months, mid-month start, several contracts), unusable-contract reasons, product split sums, and "stores without contracts get identical retail and total forecasts".

## 2. By-hand reproduction (SC-004)

Pick a row of `gold_b2b_contracts`. Compute `monthly_value / avg_category_price / days_in_month` and compare with `gold_b2b_known_units.b2b_units` for that store, category and a day after the start date (one contract only that day).

## 3. Acceptance scenario (SC-001)

1. Run the forecast notebook once; save the category total for a store with no contract.
2. Load the sample extract that includes a won contract starting inside the 28-day window (`data/odoo/`), run pipeline and notebook.
3. For active days, `SUM(forecast_total) - SUM(forecast_units)` for that store and category is 90% to 110% of the contract's daily units.

## 4. Backtest (SC-002)

In the MLflow run `backtest`, check `wape_retail_only` equals `wape_with_b2b` for `no_contract_stores` (relative difference <= 1%); contract-store figures are reported only.

## 5. Data quality (SC-006)

Query `gold_b2b_quality`; add a contract without a category tag in Odoo, re-extract, and confirm it appears under `no_category` and no forecast value changes.
