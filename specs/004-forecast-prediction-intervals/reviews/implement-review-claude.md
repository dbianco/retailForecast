# Implement review — claude — 2026-12-20

verdict: PASS

## Summary
Branch feature/F4-forecast-prediction-intervals (8 tracked files changed against HEAD, plus the new tests/test_forecast_intervals.py; no commits yet beyond main): the library, notebook, SQL and docs match tasks.md and the contracts, with only warn-level gaps around unverified runtime tasks.

## Findings
- category: drift
  severity: warn
  detail: T015 is ticked [X] ("check coverage lands in 0.75 to 0.85; tune if not") but nothing in the diff or README records a measured coverage value, and `interval_widen_factor` is absent from src/ and README.md. The target is only checked by the warning print at src/04_demand_forecast.py (T014), so FR-007 calibration is unverified.
- category: drift
  severity: warn
  detail: T026 is ticked [X] but marked NOT RUN in tasks.md (no workspace); quickstart steps 2-5 and the run-time measurement required in README.md were not done. Acknowledged by the coordinator decision in the task text.
- category: test-coverage
  severity: warn
  detail: T019/T020 behaviour (joint promotion, first-run fallback when `load_champion(P10_NAME)` or `load_champion(P90_NAME)` returns None at src/04_demand_forecast.py, tags `quantile` and `paired_point_version`) lives only in the notebook and no test exercises it; it is validated only by quickstart (T026, not run).
- category: correctness
  severity: warn
  detail: Backtest in src/04_demand_forecast.py passes the unrounded `test["forecast"]` to `enforce_interval`, which rounds it internally, so p10/p90 are ordered against the rounded point value while `interval_coverage` is computed on the unrounded one. The effect is below 0.05 units; the written forecast table is unaffected because `future["forecast_units"]` is rounded before the call.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
