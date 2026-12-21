# Review — tasks — 2026-12-20

verdict: PASS

## Summary
tasks.md covers every F4 scope item and acceptance criterion and follows the plan decisions, with four warn-level gaps to settle during implementation.

## Findings
- category: gaps
  severity: warn
  detail: T019 says "handle the first run where they do not exist yet" but gives no rule. The plan review asked for one: on the first run after F4, `demand_forecast_p10` and `demand_forecast_p90` have no `champion` alias, so if the point model is not promoted there are no quantile champions to score with. T019 should say what happens (for example, promote the quantile models on first run, or train and score with the fresh versions) and that the paired champions are matched through `paired_point_version`.
- category: gaps
  severity: warn
  detail: T015 verifies coverage (75-85%) on the same 28-day backtest window used to tune `max_iter`, `min_samples_leaf`, `learning_rate` and to fit the `interval_widen_factor` fallback. The check is then in-sample (plan review warning, still open). Add a note on how FR-007 / SC-002 is verified honestly, or accept and document the limitation in README (T021). T015 also names only a "widening" factor, while plan decision 4 says "widening/narrowing"; many zero-unit rows could push coverage above 85% (research R3 risk), which needs narrowing.
- category: coherence
  severity: warn
  detail: SC-003 says a planner can read the range "for any day in the horizon directly from the forecast dashboard". T016 only adds `units_low`/`units_high` to weekly dataset 5 (sums of daily bounds), and R5 says a daily dataset is out of scope. Matches the F4 entry ("Dashboard dataset 5 shows the range as a band") but not the SC-003 wording; no task narrows SC-003 or adds a daily view.
- category: coherence
  severity: warn
  detail: plan.md "Source Code" lists a `train_quantile_model` function in `src/forecast_lib.py`, while Design Decision 1 and tasks T002 extend `train_model` with `loss`/`quantile`. The tasks follow the decision (the right one); the plan's structure comment is stale. Tests (T006) use `train_model(..., loss="quantile", quantile=q)`, which is consistent with T002.

## Checklist
- Coverage of F4 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
