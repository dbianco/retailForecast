# Implement review — claude — 2026-12-21

verdict: PASS

## Summary
Branch feature/F8-dashboard-as-code (20 files changed against origin/dbianco, 19 of them outside the F8 spec reviews) matches the contracts and tasks, with only warn-level drift on the three workspace-only tasks ticked without being run.

## Findings
- category: drift
  severity: warn
  detail: tasks.md T011, T013 and T025 are ticked [X] but marked NOT RUN. specs/007-dashboard-as-code/quickstart.md has no "Verified on <date>" note, which T011 and T013 require. This is a documented coordinator decision, the same pattern as F3 T030 and F6 T021, but the dashboard is not yet proven to deploy or render in a workspace (docs/plan.md F8 status says so).
- category: drift
  severity: warn
  detail: T007 and the data-model describe a band between units_low and units_high. src/dashboards/retail_sales_demand.lvdash.json (about line 881) says the band is not drawn, and docs/plan.md and README.md record it. The task allows this fallback, so it is not a defect. README.md still calls the dashboard's forecast line "the forecast line has a band", which contradicts the same row's later sentence.
- category: test-coverage
  severity: warn
  detail: tests/test_dashboard_definition.py::test_dataset_query_runs_in_duckdb (T020) skips every dataset that needs tables outside the stock-cover harness or Databricks-only syntax. Only a few of the 11 queries are likely to execute, so the smoke run adds little beyond the string-equality checks. Skips carry named reasons, as T020 allows.
- category: correctness
  severity: warn
  detail: databricks.yml warehouse_id uses `lookup: warehouse: "Serverless Starter Warehouse"`. A deploy or CI bundle-validate fails if the workspace warehouse has a different name. The variable is overridable with --var, and research R3 deferred the name check to T011.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS

Notes: I did not run pytest or ruff because the environment has no dev dependencies installed. The checks below were done by inspection only.
- Dataset names match across the JSON and the query file.
- All 11 datasets are used by widgets.
- Widget queries refer to defined datasets.
- The databricks.yml block matches contracts/bundle-resource.md.
- data/ is unchanged.
- The "Tasks completed" FAIL reflects only the three ticked-but-not-run tasks above, which are warn-only.
