# Contract: dashboard definition file and consistency checks

File: `src/dashboards/retail_sales_demand.lvdash.json`.

Checked by `tests/test_dashboard_definition.py` (runs in the CI `test` job):
1. Parses as JSON and equals its own `indent=2` serialization.
2. Has exactly the datasets named in `src/03_dashboard_queries.sql` (11 today), same order is not required.
3. For each dataset, the whitespace-normalized query equals the one in the query file.
4. Dataset names are unique; every widget query refers to a defined dataset.
5. No `workspace.retail_demo` (or any `<catalog>.<schema>.` prefix) in queries.
6. Failure messages name the file and the dataset.

Edit loop (documented in the README): change in the UI, export (`databricks bundle generate dashboard --resource retail_dashboard --force` or the UI export), restore unqualified names, commit, review, deploy. The Git version wins on the next deploy.
