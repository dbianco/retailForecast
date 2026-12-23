# Quickstart: validate open access mode

## A. Local (no workspace)

1. `pip install -r requirements-dev.txt`
2. `pytest tests/test_enforced_unchanged.py tests/test_open_access_sql.py tests/test_open_access_bundle.py tests/test_access_control_sql.py` — expect all to pass: enforced files unchanged, open functions return true and the mask returns its input, open grants only `account users`, the shared part of the two `05c` files identical, default `enforced`.
3. `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`.

## B. Workspace (NOT RUN until the user names a profile; never `DEFAULT`; see `gates.md`)

1. `databricks bundle validate --profile <name> -t open` (command in [deployment.md](./contracts/deployment.md)); then `deploy` and `bundle run retail_daily` the same way.
2. Expect every task successful, one branch of each pair excluded. Query `gold_customer_health` (rows above 0) and `gold_demand_forecast` (13 440 rows).
3. As a second workspace user, query one gold table: rows above 0 (SC-003).
4. With an invalid value (`--var access_mode=Open`): the check task fails naming the two valid values.
5. On a workspace that has the groups: redeploy with `enforced`, compare row counts before and after (SC-006).

If the workspace refuses a row filter or mask on a pipeline table (G7), record the error text in `gates.md`; do not edit the pipeline SQL.

Contracts: [access-modes.md](./contracts/access-modes.md), [deployment.md](./contracts/deployment.md); data: [data-model.md](./data-model.md).
