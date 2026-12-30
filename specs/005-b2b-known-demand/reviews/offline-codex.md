# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
Round 3 on `nsandrin-clean` covered 18 working-tree files (nine source, consumer and test files, tasks, report, two verification records and five revised contracts) and found 0 blocking issues and 2 warnings after both repair rounds.

## Findings
- category: correctness
  severity: warn
  detail: T021/T022, src/forecast_lib.py:410,419,422. I replaced one field at a time in a valid one-row frame with pd.NA using pandas string for demand_type and nullable Float64 for forecast_units, forecast_p10 or forecast_p90. validate_b2b_rows returned normally in all four cases. The reductions skip missing comparisons, violating specs/005-b2b-known-demand/contracts/forecast-lib.md:38. The current builder supplies a literal type and NumPy float64 values, so this affects the public validator without a demonstrated bad notebook write. Reject missing values explicitly and test nullable dtypes alongside tests/test_b2b.py:496.
- category: drift
  severity: warn
  detail: T008/T030, odoo/seed_odoo_crm.py:12–20 describes field and view creation as part of normal seeding. The only call is inside the --fields-only branch at lines 136–137. T008 correctly leaves the default path unchanged until T030. Identify the required flag in the introductory description while G1 is pending so an operator running the default command knows the fields will be absent.

## Repair verification
- Round 1 findings are resolved. Undated wins are excluded at cutoff, missing CRM columns produce a tagged retail-only run, and both SQL headers describe deployment order. The report identifies possible G1 fallback rework. Notebook and SQL tests are in the repository. T045 and T057 are unchecked. Seed tests check complete tag commands and cover updating a stale view and retaining a current one.
- Round 2 findings are resolved for the current notebook path. Row construction and validation precede registration. Failure injection covers both forecast and backtest steps, and the harness evaluates the discount expression and checks NULL conversion and retail preservation. The tracking contract includes undated wins in after_cutoff. Actual Spark behavior still needs V-F2.
- The 464-line library diff against HEAD has 324 additions and seven deletions. The deletions belong to extracting the shared pipeline builder. The point defaults, features, quantile parameters and levels, coverage band, interval ordering, crossing count, coverage and warning behavior match the F4 contract. F5 begins below the existing accuracy helper. HEAD predates F4, so this is a contract and behavior check without an independent committed F4 snapshot.
- Offline pytest passed 149 tests across tests/test_forecast.py, tests/test_b2b.py, tests/test_notebook_b2b.py and tests/odoo/test_seed_b2b.py. Both verification records leave live results pending. No credential exposure or injection path was identified in the reviewed additions.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS

## Pending work
The current checklist and repaired report agree on 27 of 57 complete, with 30 open. The dispatch count of 29 predates reopening T045 and T057. No tick requires an outstanding live outcome. T003 allows proceeding on open defaults and T021/T022/T038 cover offline behavior only.

- T001 (G0) requires the operator's F3 commit or merge, baseline SHA, fixture hash and shared-file inventory. T006 requires the pre-F5 Databricks baseline before deployment.
- T009 (G1) requires the live Odoo 19 spike, repeat run and form inspection. Refusal requires a fallback decision and reassessment of the notebook projection. G2 still needs confirmation of additive demand, category rows, 28-day all-store pricing and ongoing contracts. Confirm D1's positive rounded units definition too.
- T024–T033 await US2 tests, seed values, extraction, CRM pipeline and integration checks under G0/G1. T023, T034, T039, T044 and T055 cover README changes and measured results.
- T047–T054 and T056 require operator verification of Odoo creation, edits, backfill and deletion, Databricks forecasts, tracking and baseline comparisons, dashboard and Genie results, and README discovery time.
- T045–T046 and T057 require final checks, scope and fixture comparison and final reporting. Reassess SC-007 since the report measures about 13.5 seconds for F5 against the roughly five-second guideline. Revisit the constitution check upon ratification.
