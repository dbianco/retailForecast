# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
Across 11 F5 working-tree files on nsandrin-clean, all 58 focused offline tests passed, but a missing close date bypasses the backtest cutoff.

## Findings
- category: correctness
  severity: blocking
  detail: T018/T038, src/forecast_lib.py:292–298 and 306–307. A supplied start survives a missing closed_date and NaT > cutoff is false. I reproduced used=1 with tests/test_b2b.py's won fixture, closed_date=None, start_date=2026-12-01 and cutoff=2026-11-30. The CRM projection permits NULL (src/pipeline/crm_pipeline.sql:645,715). FR-018 requires evidence of a win by cutoff. Exclude undated wins from backtests under an agreed counted reason and add a T036 regression asserting zero units.
- category: drift
  severity: warn
  detail: T045 and T057 are checked at specs/005-b2b-known-demand/tasks.md:177,189 despite the sequencing at line 212 requiring all stories before T045 and T057 last. The recorded checks and status cover the current subset only. Repeat both after their dependencies finish.
- category: test-coverage
  severity: warn
  detail: T005, tests/odoo/test_seed_b2b.py:144. The fingerprint checks only the first ID of the first tag command. Extra tags or altered commands can pass despite the requirement to preserve tag_ids. Compare the complete command list for each of the first 20 leads.
- category: correctness
  severity: warn
  detail: T009, specs/005-b2b-known-demand/verification/odoo-run.md:14. If the view renders in the wrong place, changing the xpath and rerunning on that database leaves the installed arch unchanged because odoo/seed_odoo_crm.py:106–108 reuses an existing view by name. Repeat the corrected spike on a fresh database or explicitly update the installed view before checking placement.

## Pending work
- 29 of 57 tasks checked. G0 and G1 remain unsatisfied. T003 allows open G2 defaults. G3 targets the offline F4 columns. T021/T038 are fixture-only until T032–T033 deploy. Both verification templates mark results pending and the report distinguishes smoke results from live evidence.
- T001 requires the operator's F3 commit or merge, baseline SHA and frozen fixture hash. T006 requires pre-F5 Databricks metrics and dataset baselines including all 20 watchlist rows. T009 requires the live Odoo 19 spike.
- T024–T033 cover seed dates, extractor, pipeline and regression tests after the applicable gates. T023, T034, T039, T044 and T055 cover README changes and measured results. T046 checks scope against G0.
- T047–T054 and T056 require operator verification of Odoo, backfill, delete propagation, Databricks, MLflow, consumers and README discoverability. Confirm D1 and the four G2 assumptions, address findings and refresh T045/T057.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: FAIL

