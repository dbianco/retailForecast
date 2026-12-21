# Quickstart: validate F8

Prerequisites: `databricks auth login`, a workspace with one SQL warehouse, repo checked out on `feature/F8-dashboard-as-code`.

1. Local checks (same as CI): `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`. Expect `tests/test_dashboard_definition.py` to pass.
2. Break it: change one dataset name in the JSON, run `pytest tests/test_dashboard_definition.py`, expect a failure naming the file and dataset. Revert.
3. `databricks bundle validate`. Expect success with the dashboard resource.
4. Fresh deploy: `databricks bundle deploy`, then open the dashboard. Before data exists, widgets show empty or error states (expected).
5. `databricks bundle run retail_daily`, reload the dashboard. Expect every widget to render (SC-001).
6. Change one query in the JSON and in `03_dashboard_queries.sql`, redeploy, confirm the dashboard changed and the diff touches only those lines (SC-002).
7. Redeploy with no change. Expect no second dashboard.
8. Deploy with `--var catalog=<other>` `--var schema=<other>` on a copy of the data; expect the datasets to read from there (SC-003).
9. Edit the dashboard in the UI, redeploy, confirm the Git version is back (Story 2 scenario 3).

Details: [bundle contract](./contracts/bundle-resource.md), [file contract](./contracts/dashboard-file.md), [data model](./data-model.md).
