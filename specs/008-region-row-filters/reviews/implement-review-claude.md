# Implement review — claude — 2026-12-21

verdict: PASS

## Summary
Reviewed `feature/F7-region-row-filters` against `origin/dbianco` (32 files changed): the code matches the access contract and no blocking defect was found by inspection, but nothing has been verified in a Databricks workspace.

## Findings
- category: drift
  severity: warn
  detail: T001-T007 and T035 are ticked `[X]` in `specs/008-region-row-filters/tasks.md` but were NOT RUN. T035 itself says "Do not tick this task without a real run". The deferral is disclosed in the task lines, `gates.md` (coordinator decision) and `README.md` "Access control". Enforcement of the filters, mask and grants (gates G1-G7, SC-001 to SC-006) is therefore unproven and should not be reported as accepted.
- category: drift
  severity: warn
  detail: T024 requires `databricks bundle validate` and T034 lists it among the checks; both are ticked with a note that it was NOT RUN. The new `permissions` block and job tasks in `databricks.yml` were checked only by the YAML tests in `tests/test_access_control_sql.py`.
- category: correctness
  severity: warn
  detail: The groups are now a hard prerequisite for the whole demo, not only for access control. `databricks.yml:46-60` names them in dashboard permissions, and `access_functions` (first statement of `src/05_access_control.sql`) gates `seed_data`, `seed_odoo` and everything after them. If gate G1 or G2 fails on Free Edition, `bundle deploy` / `bundle run retail_daily` has no path without F7. `README.md` states the requirement; run G1 and G2 before relying on this branch for a demo.
- category: test-coverage
  severity: warn
  detail: No test exercises the T018 change. The `region` merge for `forecast_accuracy` and `gold_b2b_known_units` (`src/04_demand_forecast.py:159-160`, `:264-272`) is notebook-only, and `tests/test_access_control_sql.py` builds those tables as hand-written stubs that already have `region`. Removing either merge would leave the suite green and fail only in the workspace, at the `ALTER TABLE ... SET ROW FILTER ... ON (region)` in `src/05c_apply_access.sql`.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
