# Review — specify — 2026-12-22

verdict: PASS

## Summary
The spec covers the F14 entry as amended for decisions Q1 and Q2, with nothing run in a workspace; the warnings are points to settle during planning.

## Findings
- category: leakage
  severity: warn
  detail: The spec names tools, files and APIs, e.g. Lakebase, Postgres role, "`curl`", "`FEATURES` in `src/forecast_lib.py`", "`fe.get_online_store`", "`postgres_projects.forecast_review`", "`src/08_build_feature_table.py`", "`databricks.yml`" (US2, FR-003, FR-012 to FR-014, Q2, "Notes for planning"). Not blocking because the F14 entry fixes most of them as scope; the checklist leaves the three related items unchecked.
- category: coverage
  severity: warn
  detail: F14 says "The request-to-lookup mapping is explicit in `src/08b_publish_online_features.py` and documented in the README". The spec puts the mapping in that file ("Notes for planning"), but the README contents listed in FR-014 (recipe, date range, errors, cold start, freshness) omit it and no other requirement asks for it.
- category: gaps
  severity: warn
  detail: The edge case "A new champion is promoted: the endpoint moves to it in the same run" has no FR, acceptance scenario or success criterion. FR-004 and FR-005 cover only the table and the online copy, and FR-008 says "the three champion models" without saying who repackages and redeploys the served model when the aliases move (`src/04_demand_forecast.py` section 5, after the tables are written). US2 scenario 1 and SC-003 (served numbers equal `gold_demand_forecast`) depend on it. Plan must define the step, and what happens if it fails.
- category: gaps
  severity: warn
  detail: FR-005 requires publishing "as part of the same run", while FR-012 requires a separate publishing service principal and makes the shared Lakebase project a prerequisite that F14 does not create. The spec does not say how one daily run uses that identity, or what `retail_daily` does in a workspace without the project or principal (the edge cases say only that on quota or endpoint limits "the rest of the daily job is unaffected"). Plan must say whether the new steps are optional and whether their failure fails the run.
- category: gaps
  severity: warn
  detail: The spec's "Groups on Free Edition" risk says FR-016, FR-017 and the `retail-hq` invoke rule are "not satisfiable" there and that "a filtered table may publish no rows", but gives no fallback. FR-001 checks publication of a filtered table, yet none of US1's acceptance scenarios does, nor the check that the shared scale-to-zero project can be the online store, and the F14 smoke pass criterion in `docs/plan.md` names neither. Plan should add pass criteria for both and state what F14 does if either fails.
- category: coherence
  severity: warn
  detail: FR-017 applies the F7 rule to the feature table, but the online copy holds the same per-store rows without a row filter. The Assumptions limit only endpoint invoke rights, and FR-012 bars F14's principal from F9's objects but not F9's roles from schema `feature_store` in the shared project. Plan should state who can read the online copy, directly or through its catalog.
- category: gaps
  severity: warn
  detail: The freshness "lag" has no defined unit. US3 scenario 2 wants "the online date, the offline date and a lag above zero", SC-006 counts "runs behind" and FR-014 says "at most one daily run behind", while the data is static and a run may bring no new sales date. Plan must define how the lag is computed and how the view reads the online side.

## Checklist
- Coverage of F14 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: FAIL
- No open gaps for next stage: PASS
