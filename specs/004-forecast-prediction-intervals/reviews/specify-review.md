# Review — specify — 2026-12-20

verdict: PASS

## Summary
The spec covers every point of the F4 entry (low/high per row, ordering, coverage metric, dashboard band, model registration, Genie instructions) with only minor, justified implementation naming.

## Findings
- category: leakage
  severity: warn
  detail: FR-003 and the checklist note name the columns `forecast_p10` and `forecast_p90`. These are a data contract named in the F4 request, so this is acceptable, but they are identifiers rather than behaviour.
- category: leakage
  severity: warn
  detail: The Assumptions section mentions "Databricks Free Edition (serverless, one small warehouse)", and FR-009/FR-012 refer to model registry, aliases and "the platform's standard model serving". These are platform constraints, not languages or frameworks. The spec does not name quantile loss, scikit-learn or MLflow, which is correct. Consider rewording the Free Edition line as a generic resource constraint.
- category: coverage
  severity: warn
  detail: The F4 entry says the coverage metric is "logged to MLflow" and names "dashboard dataset 5". The spec states these tech-agnostically ("recorded with the other metrics of the evaluation run", "the forecast dashboard dataset"). The plan stage must map them to MLflow and dataset 5 explicitly.
- category: gaps
  severity: warn
  detail: FR-007 and SC-002 make 75-85% coverage a hard requirement, while the Assumptions say tuning is in scope until it is met. Plan should define how tuning stays inside the Free Edition limits. No [NEEDS CLARIFICATION] or TBD markers remain.

## Checklist
- Coverage of F4 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
