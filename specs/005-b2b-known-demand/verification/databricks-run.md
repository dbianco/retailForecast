# F5 Databricks verification: pending operator

Status: **pending operator**. No Databricks step has been run. Do not fill any value here from an offline or smoke run.

## Baseline before any F5 code reaches the workspace (tasks.md T006)

1. Run the current `src/04_demand_forecast.py` from the workspace **as deployed before F5** and record its backtest metrics (`wape`, `bias`, `naive_wape`, `naive_bias`, `weekly_wape`, `promo_days_wape`, `promo_days_naive_wape` and the F4 interval metrics if present).
2. Record the dataset 5 output for the forecast weeks.
3. Save **all 20 rows** of dataset 6, not only the count (tasks-review warn 2: T054 compares the rows):
   `CREATE TABLE workspace.retail_demo.forecast_watchlist_f5_baseline AS <dataset 6 query>`.
4. `CREATE TABLE workspace.retail_demo.gold_demand_forecast_f5_baseline AS SELECT * FROM workspace.retail_demo.gold_demand_forecast` (quickstart V-F3).
5. Keep both baseline tables until T054 (V-C1) is recorded, then drop them. T051 says to drop the forecast baseline at its end; dropping only after T054 keeps the comparison possible (tasks-review warn 2).

| Item | Result |
|---|---|
| Baseline run date, MLflow run ids | pending operator |
| Backtest metrics | pending operator |
| Dataset 5 forecast weeks | pending operator |
| Dataset 6 rows saved (table name) | pending operator |
| `gold_demand_forecast_f5_baseline` created (row count) | pending operator |

## V-F1 to V-F4, V-C1, V-D1 (T050–T052, T054, T056)

pending operator: run after US1–US4 are deployed (this needs the CRM columns from T032, which is blocked by G0 and G1). Use the V-F2 query and the B2B uniqueness query from quickstart.md §3 (F4 columns are present on this branch). Expected: 13,440 retail rows, 1 to 1,680 B2B rows, every violation count 0, one distinct value per version or run-id column, `b2b_wape_without_contracts_with == b2b_wape_without_contracts_without` and the same for bias, dataset 5 with three series, dataset 6 = the saved 20 baseline rows, and the new Genie question answered with retail + B2B for Household at S05.

| Check | Result |
|---|---|
| V-F1 run succeeded, exclusion counts printed, every `b2b_*` param/metric and the `b2b_actuals_note` tag present | pending operator |
| V-F2 invariants | pending operator |
| V-F3 retail differences vs baseline; total − retail = B2B units; B2B share per store | pending operator |
| V-F4 SC-002 equality; stores per group; any store in `without_contracts` only because of Deviation D1 | pending operator |
| V-C1 datasets 5, 6 and Genie | pending operator |
| V-D1 README reviewer time | pending operator (README F5 paragraphs are blocked by G0) |
