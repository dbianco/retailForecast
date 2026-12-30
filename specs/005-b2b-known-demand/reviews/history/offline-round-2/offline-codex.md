# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
On `nsandrin-clean`, the 18 F5 working-tree files reviewed preserve F4 behavior, but an injected B2B row-building failure exposed a mismatch between the published alias guarantee and the notebook.

## Findings
- category: correctness
  severity: blocking
  detail: T021/T022. At src/04_demand_forecast.py:298 all three champion aliases move before b2b_forecast_rows runs at line 326. Calling run_notebook(crm_table(OPPORTUNITIES), failing={"b2b_forecast_rows"}) recorded the accuracy overwrite, three registrations and three alias changes before raising, with no forecast overwrite. The forecast table stays intact as FR-016 requires, but the aliases now point to a different run, contrary to specs/005-b2b-known-demand/contracts/gold-demand-forecast.md:31,55. Build and validate the B2B rows before registration, then attach the actual run metadata. Extend tests/test_notebook_b2b.py:116 to inject this failure too.
- category: test-coverage
  severity: warn
  detail: T022. tests/notebook_harness.py:146,199-201 discards the Spark expression and records only the column name. tests/test_notebook_b2b.py:79,84 accepts the original pandas NaN and would pass with an identity assignment leaving Spark NaN in place. Check the expression including its NULL branch and preservation of retail discounts, or limit the offline evidence claim to the column call and leave SQL NULL verification to V-F2.
- category: drift
  severity: warn
  detail: T018/T038. specs/005-b2b-known-demand/contracts/mlflow-tracking.md:26 still defines after_cutoff as won after the cutoff. src/forecast_lib.py:321 and contracts/forecast-lib.md:24 also include undated wins. Update the metric description so operators can interpret the count.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: FAIL

## Round-one verification
The targeted offline pytest run passed all 128 tests across test_forecast, test_b2b, test_seed_b2b and test_notebook_b2b. The full rebuilt library and HEAD diff retain the original features, parameters, panel, split and scoring helpers. The seven deleted lines belong to the shared pipeline refactor. F4 quantile levels, loss, coverage target, clipping, crossing count, rounding, index, coverage and warning behavior match the contracts. F4 is uncommitted, so HEAD alone cannot establish byte identity.

Both prior blockers were addressed. Undated wins are excluded at cutoff. Missing CRM schema now triggers a tagged retail-only run, and datasets 5 and 6 document deployment order. The G1 fallback risk is recorded, the notebook and DuckDB tests are in-tree, T045/T057 are open, the first 20 complete tag commands are checked and a stale view arch is updated on rerun. The new findings qualify the notebook coverage and contract claims above.

## Pending work
- The repaired graph has 27 of 57 tasks checked. Both verification templates remain pending. I found no invented live result or checked task requiring a successful external gate. T021/T038 cover offline behavior only.
- G0/T001 requires the operator's F3 commit and baseline hashes. G1/T009 requires the Odoo 19 spike. T024–T033 cover remaining US2 tests, seed, extractor, pipeline and checks under those gates. T046 needs the G0 baseline.
- G2 remains open for all four adopted defaults. D1 still needs operator confirmation. Revisit the notebook schema if G1 forces a fallback.
- T006 requires a pre-F5 Databricks baseline. T047–T054 and T056 cover live Odoo, Databricks, consumer and documentation checks. README tasks T023, T034, T039, T044 and T055 await G0 and, for measured values, T050.
- T045 and T057 remain open for final checks and reporting. The reported 8.29 s F5 run exceeds the approximate 5 s target. Recheck the incremental cost after US2.
