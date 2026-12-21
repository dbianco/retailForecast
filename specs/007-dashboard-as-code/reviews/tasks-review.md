# Review — tasks — 2026-12-21

verdict: PASS

## Summary
The task list covers every F8 scope item and acceptance criterion and follows spec, plan and contracts, with warn-level items about task order (bundle validation and warehouse lookup come late), an unverified multi-deployer edge case and an unassigned SC-005 check.

## Findings
- category: gaps
  severity: warn
  detail: T008 adds `lookup: warehouse: "Serverless Starter Warehouse"` to `databricks.yml`, but the name is only confirmed in T011, the last task of US1. Lookups resolve at `databricks bundle validate`, so a wrong name makes the CI `bundle-validate` job fail for every PR (plan-review warn, research R3 "Open"). Add a step before T008 that confirms the warehouse name (for example `databricks warehouses list`), or make T008 use a safe default and the lookup an override.
- category: gaps
  severity: warn
  detail: The plan review asked for a `databricks bundle validate` spike first so the resource shape is not guessed. T010 runs it only after T005 to T009 have been written against unconfirmed field names (`dataset_catalog`, `dataset_schema`, `embed_credentials`, `file_path`). Move the validate run (with a stub definition file) before T008/T009, or note that T010 may force rework of T008/T009.
- category: coverage
  severity: warn
  detail: The spec edge case "Several people deploy to the same workspace with different catalogs: each deployment keeps its own dashboard" and SC-003 (two deployments, identical content) rely on `mode: development` of the `dev` target (`databricks.yml` line 98, which exists). No task verifies the per-user name prefix or a second deployment. T011 only tests one other catalog and schema. Add this to T011 or T013.
- category: coverage
  severity: warn
  detail: US3 independent test and SC-005 (a new developer completes the edit loop in under 30 minutes) have no task. T015 writes the loop, and T025 ticks "every success criterion that can be checked" without a step for SC-005. Add an explicit dry-run of the edit loop (`bundle generate dashboard`, restore unqualified names, diff) or list SC-005 as workspace-only in T025.
- category: gaps
  severity: warn
  detail: T005 leaves the seed method open ("from a workspace dashboard if one exists, otherwise author it by hand"), which the plan also left open (design decision 6). T007 and T014 are conditional on the widget type supporting the forecast band (R7). These are acceptable, but the implementer must decide at T005 and record the choice, since T006 (about 20 widgets) is large when hand-authored. Consider splitting T006 per page.
- category: coherence
  severity: warn
  detail: Dependencies say T014 and T016 can run in parallel after T006, but both depend on the T007 outcome (band note) and T016 on the final dataset count. This is a small ordering inconsistency; T007 should come before them (it does in the phase order, but the parallel example "After T006" omits it).

## Checklist
- Coverage of F8 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
