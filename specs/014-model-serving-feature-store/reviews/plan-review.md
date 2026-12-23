# Review — plan — 2026-12-22

verdict: PASS

## Summary
The plan and its design files cover the amended F14 entry and follow the spec, with declared departures and a few omissions to settle in tasks; nothing has been tried in a workspace.

## Findings
- category: gaps
  severity: warn
  detail: The smoke test needs objects that no earlier step creates. quickstart.md step 1 publishes "into `retail-demo`" (S1), has "the publisher connecting to the project" (S6) and invokes "as the scoring principal" (S4), but the quickstart has no step that creates the project (research R3: "created once by hand", `databricks postgres create-project retail-demo`), and the two service principals and their `retail-hq` membership appear only in contracts/deployment.md ("created by the admin"), with no point in the order. Tasks should put these prerequisites before T001.
- category: coherence
  severity: warn
  detail: F14 "Touches" says "`databricks.yml` (feature table and serving endpoint resources; no Lakebase project)", and FR-013 says the table, publishing and endpoint MUST be declared with the bundle where it supports the resource. The plan declares neither table nor endpoint as a resource (contracts/deployment.md: "Not in either bundle"). The departure is explained (no model version on a fresh workspace; `05c` creates the table) and plan.md "Task order" says the tasks amend that line of `docs/plan.md`; tasks must include it, with the line pointing to gates S1, S2, S3, S6 and S7 (research R11).
- category: gaps
  severity: warn
  detail: Research R1 creates the table once ("contents replaced with `INSERT OVERWRITE`") and `05c` uses `CREATE TABLE IF NOT EXISTS`, while FR-003 ties the columns to `FEATURES` in `src/forecast_lib.py`. If `FEATURES` changes, neither the offline table nor the online copy gets the new column and the build or the predict-time check fails. No document says how to recreate them; the README removal or upgrade notes should.

## Checklist
- Coverage of F14 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
