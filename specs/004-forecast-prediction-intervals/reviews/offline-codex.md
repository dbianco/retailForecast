# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
I reviewed 10 F4 working-tree files on `nsandrin-clean` against HEAD and the contracts, including three untracked documents read directly, and found four warnings and no offline blockers across 31 completed tasks, with all 46 forecast tests passing.

## Findings
- category: correctness
  severity: warn
  detail: T016/T029 — README.md:201 and src/04_demand_forecast.py:162 promise that a failed run preserves the previous aliases and table. All three aliases move at src/04_demand_forecast.py:200–201 before scoring and the write at line 230. If scoring fails, the three tags agree with each other while the table still references the previous run. Limit the guarantee to training and registration failures, compare tags with the table too, and document rerunning on first deployment when the old table lacks model_set_run_id.

- category: test-coverage
  severity: warn
  detail: T042 — tests/test_forecast.py:173 pins every quantile setting to the point defaults except loss. Any changed setting selected under specs/004-forecast-prediction-intervals/verification/databricks-run.md:204 will fail T015 and T030. Include updating the expected quantile settings from the recorded trial in the tuning instructions while retaining the independent point-model assertion.

- category: test-coverage
  severity: warn
  detail: T034 — specs/004-forecast-prediction-intervals/verification/databricks-run.md:88–92 checks NULLs only in predictions. COUNT(DISTINCT ...) ignores NULLs, so one missing version or run id among otherwise identical rows passes V2 despite FR-016. Include all four provenance columns in the NULL check.

- category: test-coverage
  severity: warn
  detail: T009/T010/T014 — tests/test_forecast.py:221 discards the crossed count in the case that distinguishes counting before rounding from counting afterwards. Assert three crossed rows here. The second and fourth rows also exercise crossings that disappear after rounding, and the fourth must count only once even though both bounds cross.

## Pending work
- T002 — Capture the unchanged Databricks baseline, metrics, data fingerprint, dashboard outputs and forecast snapshot before F4 deployment.
- T033–T041 — Verify coverage, table invariants, point parity, width versus WAPE, dashboard, registry and Genie. Record V1–V7 and whether optional V8 failure and recovery testing ran.
- T042 — If V1 misses 75–85%, run the inner-split trials, record results in the implementation report, repeat offline and live checks after tuning or escalate if no setting qualifies.
- T043–T044 — Fill in README measurements and tested-run details after V1 passes. Keep Databricks verification pending until V1–V7 pass and T043 is complete.
- Resolve the four warnings above before relying on the affected checks and recovery instructions.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
