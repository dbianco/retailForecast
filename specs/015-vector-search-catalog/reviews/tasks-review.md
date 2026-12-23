# Review — tasks — 2026-12-23

verdict: PASS

## Summary
The tasks cover every point of the F15 entry and resolve all six plan-review warnings (D1 to D6); only warn-level inconsistencies remain, mainly the T002 stop rule, the bundle deviation and missing pointers for U2, U3 and U7.

## Findings
- category: coherence
  severity: warn
  detail: T002 says a `FAIL` on V1 or V2 "stops the primary-path tasks (T015, T016, T024)". T015 is the notebook that also holds `mode=fallback`, so this stops the fallback too. T024 is the `git diff` confirmation, not a primary-path task. The Dependencies section says "T015, T016 and the index path of T012". Spec FR-001 and User Story 1 scenario 3, and the F15 entry, make the fallback the committed path on failure. Fix: T002 should name only the `mode=index` part of T015, the index path of T012 and T016's index run, and say the fallback proceeds without a scope question.
- category: coherence
  severity: warn
  detail: The F15 entry "Touches" lists `databricks.yml (Vector Search endpoint + index resources)`, and spec FR-015 says the primary path "MUST be declared in the project bundle where the bundle supports the resource". D2, T020 and T024 make `databricks.yml` unchanged, and plan R3 says a bundle resource is not known to work. The reasoning is recorded in the plan, but no task amends FR-015 in the spec. T003 amends only FR-013, User Story 3 and Assumptions. Add FR-015 to T003 (wording such as "no bundle resource; created by the notebook") and note the deviation from the F15 "Touches" line in T023.
- category: gaps
  severity: warn
  detail: FR-017 requires each NOT RUN task to point to its `gates.md` line. U2 (SC-002 latency, 20 queries), U3 (SC-003 top-3 relevance) and U7 (`bundle validate`) have no task that records them. T002 records only V1 to V5. T016 records U5 and U6, T021 records U4, and T022 only keeps the list. T028 then checks that each item has "a NOT RUN line that its task points to". Add a task (or extend T016) that runs and records the 20 and 10 sample queries, or point U2 and U3 at one. Update U7 in T022 and point T024 at it.
- category: gaps
  severity: warn
  detail: The contract `search-api.md` defines app settings: `DATABRICKS_PROFILE` rejected when `DEFAULT` or empty, `CATALOG` and `SCHEMA` matching `^[A-Za-z0-9_]+$`, and the `CATALOG_SEARCH_MODE` default. No task creates the settings loader or tests it. T014 only writes `.env.example`; T009, T010 and T011 do not cover it. FR-012 and FR-017 ("never DEFAULT") therefore have no test. Add a settings module (for example `apps/catalog_search/settings.py`) and a test, or state where it lives.
- category: gaps
  severity: warn
  detail: T019 has `05c` create `dim_product_catalog` with `CREATE TABLE IF NOT EXISTS` and "the same columns as the notebook". It does not say to include `delta.enableChangeDataFeed = true`, which T015 sets and which the Delta Sync index needs (data-model.md). `05c` runs after the pipeline and can create the table first, so the notebook's `IF NOT EXISTS` would then be a no-op and the table would lack change data feed. Add the table property to T019 and to the T020 comparison.
- category: coverage
  severity: warn
  detail: Contract `search-api.md` says ties are ordered by `product_id`, but T009 only tests "sorted by descending score". A tie-order case is missing. The contract also lists the `too_long` and `expired` statuses; T009 covers both in prose.
- category: coherence
  severity: warn
  detail: T004 adds `apps/catalog_search` to the pytest `pythonpath` and coverage sources only. `pyproject.toml` has a second path list at line 14 (`src = [...]`, ruff) that names `apps/forecast_review`; it needs the new path too. The plan's "Task order" paragraph still lists a "bundle" step although D2 removes it (T003 does not edit that paragraph).

## Checklist
- Coverage of F15 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
