# Review — plan — 2026-12-28

verdict: PASS

## Summary
The plan and its companion artifacts cover every point of the F4 entry, match spec.md and the local code on nsandrin-clean, settle both choices the spec left open (clip in R2, three registered models in R4) and resolve all five specify-review warnings; the findings below are warnings only.

## Findings
- category: coherence
  severity: warn
  detail: research.md R8 item 1 says the characterisation test is "written and committed before any library change". In this workflow, commits are the operator's decision (planning runs with no commits). To prove SC-003, the test only has to be written and passing on the unchanged library before `forecast_lib.py` is edited, which is how plan.md "Implementation outline" step 1 already words it. Tasks should order it first and should not require a commit.
- category: coherence
  severity: warn
  detail: data-model.md §2 and contracts/forecast-lib.md promise `forecast_units == round(max(point, 0), 1)`, "the same value today's notebook writes". Today the notebook uses pandas/NumPy `.round(1)` with no floor (src/04_demand_forecast.py:134). The floor changes nothing, because Poisson predictions are > 0, but values stay byte-identical (V4, US1-5) only if `order_intervals` also uses NumPy rounding (round half to even on the float array), not `decimal` or another rounding mode. The forecast-lib contract should state this, or the US1-5 test in quickstart §2 should compare against `np.round(point, 1)` on fixture predictions, not only on hand-made values.
- category: coherence
  severity: warn
  detail: research.md R11 uses each pair's backtest `wape` as the measure of "sales vary a lot from day to day" (spec US1 scenario 3). That is a reasonable proxy and matches the F4 "Why" ("products with a high backtest error"). But it is error, not demand variability: a pair can be volatile yet well predicted. V3 should say it checks width against backtest error, so a reviewer does not read it as a direct test of the variability wording in US1-3.
- category: gaps
  severity: warn
  detail: contracts/mlflow-tracking.md and R13 move the three `champion` aliases one call at a time. If the run fails after the first or second move, the aliases point to a mixed set while the table keeps the old set. The contract covers this (consumers check that the `model_set_run_id` tags are equal), and V8 tests only a failed p90 registration. A short recovery note would close it: re-run the notebook, or point the aliases back to the versions whose tag matches the table's `model_set_run_id`. This does not block tasks.
- category: gaps
  severity: warn
  detail: SC-001 (75–85% coverage) can still only be confirmed by the manual Databricks run (quickstart V1). If it misses, R12 allows tuning on an inner split and otherwise escalates. That is a sound, bounded plan, but F4 cannot be closed offline, and the plan says so: "offline-verified, Databricks verification pending". Tasks must include the manual V1–V8 task and the README coverage fill-in that depends on it.

## Checklist
- Coverage of F4 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
