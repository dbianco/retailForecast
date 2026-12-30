# Review — specify — 2026-12-28

verdict: PASS

## Summary
The spec covers every point of the F4 entry in docs/plan.md, its "Current State" notes match the local code, and nothing blocks planning; the findings below are warnings only.

## Findings
- category: leakage
  severity: warn
  detail: The spec names platforms and tools outside the data contracts that F4 itself names. FR-013 says "run without Databricks", FR-023 says "Tests MUST NOT need Databricks, MLflow tracking servers or live services", the Assumptions say "Databricks Free Edition" and "the existing scientific Python stack", and Current State names the experiment `retail-demand-forecast`. The column names `forecast_p10`/`forecast_p90`/`forecast_units`, the `champion` alias and the dataset numbers are fine, because F4 and the current contracts name them, and the checklist note explains this. The platform and tool names would read as tech-agnostic if written as "without the hosted platform or tracking service". This does not block planning.
- category: coverage
  severity: warn
  detail: User Story 3, scenario 3 requires that "the dataset comment and widget description" explain the band, but the repo has no dashboard-as-code file. `src/03_dashboard_queries.sql` holds only the dataset SQL, and dashboard-as-code is F8. FR-019 asks only for the dataset comment. The plan should treat the widget description as a manual or README step, or drop it, so the tasks do not point at a file that does not exist.
- category: gaps
  severity: warn
  detail: User Story 1, scenario 3 ("the range of the variable product is wider relative to its point forecast than the range of the steady product") is a statistical expectation, not a fixed contract, and could be flaky on a fixture of 2 stores, 3 products and 120 days. The plan should say how it is checked (for example on demo-data aggregates, not as a strict unit test), or mark it as a check you inspect by hand.
- category: gaps
  severity: warn
  detail: SC-001 / User Story 2, scenario 2 (75–85% coverage) can only be confirmed by running on demo data. The checklist notes already say the quantile models may need tuning or calibration. The plan should decide whether calibration is in scope, and if so how it keeps FR-002 (the point model stays unchanged) and FR-004 (one ordering rule shared by the backtest and the published forecast).
- category: gaps
  severity: warn
  detail: FR-008 and the "Model version traceability" edge case need each row to identify the low, point and high model versions. Today `gold_demand_forecast` has a single integer `model_version` (src/04_demand_forecast.py:137). The schema change, whether that is one column for a combined model or extra version columns, depends on the FR-014 registration choice. The plan must settle both together and check that dataset 6 and Genie still work (FR-020).

## Checklist
- Coverage of F4 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
