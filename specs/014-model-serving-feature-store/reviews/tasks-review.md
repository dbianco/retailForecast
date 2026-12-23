# Review — tasks — 2026-12-22

verdict: PASS

## Summary
The tasks cover the amended F14 entry, the spec requirements and the plan design, with some omissions in the smoke test, stop rule and runtime setup that implementation should settle.

## Findings
- category: gaps
  severity: warn
  detail: T001 checks S1 to S9 from a notebook with "widgets for catalog, schema, Lakebase project and the two principal ids", but research R11 needs things it has no stated way to do. S4 says "the scratch endpoint is also invoked as the scoring principal", and S6 needs the publisher to connect and "the publisher reads a scratch bundle's notebook" with `run_as` set by the deployer. Neither T001 nor "Workspace prerequisites" provides principal credentials, a scratch bundle, or says to use scratch jobs with `run_as`. T001 should name the mechanism, or those checks will likely end without a result.
- category: coherence
  severity: warn
  detail: T002 says "A `FAIL` stops all later tasks until the user chooses a scope (R11 "If it fails")", but R11 does not stop for every gate. S3 is "change publish design before continuing", S5 "keep the R6 check; if it cannot run, stop", S7 "do not rely on partial-failure safety" and S9 "keep the task" (user decides only if the lookup or start fails). T002 follows FR-001 ("A failed run MUST stop the other implementation tasks"), so the two prior artifacts differ. T002 should say which gates stop.
- category: gaps
  severity: warn
  detail: No task pins the serving environment. plan.md "Primary Dependencies" lists `mlflow>=3.1,<4` and `scikit-learn==1.6.1`, and `src/04_demand_forecast.py` trains the champions with those pins, but T019 logs the pyfunc and T018 pins only the feature client. T019 should require `%pip` pins and the logged model's `pip_requirements`, or the endpoint may fail to load the champion pipelines. Likewise T021 names no way to install `databricks-sdk` and `psycopg` for `python scripts/f14_setup.py` (quickstart steps 2 and 4).
- category: gaps
  severity: warn
  detail: T023 follows contracts/deployment.md "Bundles", whose variables are `lakebase_project` and the two principals only. T017 gives `08` `catalog` and `schema` widgets, but T018/T019 name only `step` (and the scoring principal) for `08b`, and nothing says `serving/` declares and passes `catalog`, `schema` and `lakebase_project`. Without them `08b` would not follow the main bundle's `--var catalog/schema`.
- category: coherence
  severity: warn
  detail: T005 adds only the four tables to `specs/008-region-row-filters/contracts/access-matrix.md`, which states "Nothing else is granted". T019 (scoring principal `SELECT` on the feature table) and T021 (publisher grants) add grants to service principals. The contract should note them, as it does for the F13 observer principal.

## Checklist
- Coverage of F14 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
