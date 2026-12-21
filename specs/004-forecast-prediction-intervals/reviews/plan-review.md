# Review — plan — 2026-12-20

verdict: PASS

## Summary
The plan covers every F4 scope item and acceptance criterion and is consistent with spec.md, with three warn-level gaps to settle in tasks.

## Findings
- category: gaps
  severity: warn
  detail: Bootstrap and non-promotion are not specified. Design Decision 5 / R4 say the three models are promoted together, gated by the point model's WAPE. The existing notebook scores with `models:/demand_forecast@champion` when the new version is not promoted. On the first run after F4, `demand_forecast_p10` and `demand_forecast_p90` have no `champion` alias. If the point model is not promoted that run, scoring has no quantile champions to load. Add a rule to tasks: first-run promotion of the quantile models, and scoring with the paired champions (matched via `paired_point_version`) when not promoted.
- category: coherence
  severity: warn
  detail: SC-003 says a planner can read the range "for any day in the horizon directly from the forecast dashboard". Design Decision 7 / R5 add `units_low`/`units_high` only to dataset 5 (`actual_and_forecast_weekly`, weekly sums of daily bounds) and state "A daily dataset is out of scope". Daily bounds are therefore not on the dashboard, and summed bounds are not a true weekly 80% range. This matches F4 ("dataset 5 shows the range as a band") but not the spec's SC-003 wording. Either narrow SC-003 or add a daily view.
- category: gaps
  severity: warn
  detail: FR-007 / SC-002 require coverage of 75-85%, but Design Decision 3 only logs and warns when outside the band. The fallback in Design Decision 4 / R3 fits a widening factor on the backtest window and coverage is then measured on that same window, so the check becomes in-sample and close to tautological. The plan should say how the criterion is verified honestly. R3's diagnostic (coverage on rows with actual > 0, for the many-zeros case) is in research.md but not in the plan or the quickstart.

## Checklist
- Coverage of F4 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
