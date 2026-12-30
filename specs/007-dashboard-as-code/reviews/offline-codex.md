# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
On nsandrin-clean (00f619b plus working-tree changes), the 12 requested offline files accurately disclose the missing export and live evidence, but the repaired instructions break dataset 1 and misstate option B readiness, and two contract checks still accept forbidden content.

## Findings
- category: correctness
  severity: blocking
  detail: T019/T034, B2. operator/README.md:62,79 and contracts/operator-checklist.md:24 say to start every query at SELECT. On both baselines src/03_dashboard_queries.sql:10–25 starts dataset 1 with WITH bounds and defines periods before the main SELECT. Starting at any SELECT drops required SQL and fails preview or C-D3. Copy the entire statement from the first non-comment token through its terminator, excluding surrounding banners.
- category: correctness
  severity: blocking
  detail: T024/T034, option B. operator/README.md:59–60,111 and contracts/operator-checklist.md:49 expect zero rows for datasets 5 and 6. The placeholder at src/00_setup.sql:24–29 lacks demand_type, required by src/03_dashboard_queries.sql:102,113,139. Dataset 6 also references forecast_accuracy at line 132, first written by src/04_demand_forecast.py:254. Expect unresolved columns or tables at D7. Even with demand_type added, dataset 5 includes actual sales at lines 83–92. At D8 the notebook alternative in contracts/operator-checklist.md:50 also needs the F6 pipeline refresh to recompute stock cover.
- category: security
  severity: blocking
  detail: T010, C-B3. operator/test_dashboard_definition.py:455 discards everything after the first hash before scanning for literal ids. Appending a YAML comment containing a synthetic 16-hex warehouse id to the merged bundle returned no problems. The id would still enter Git, contrary to tasks.md:113. Scan the entire line, retaining line-only diagnostics, and test comments and quoted text.
- category: test-coverage
  severity: blocking
  detail: T008, C-D4. operator/test_dashboard_definition.py:69–73 allows only whitespace around dots. The offline probe SELECT * FROM other./* source */demo.sales returned no C-D4 problems. A matching SQL copy also passes C-D3, so a fixed three-part location can survive the edit loop. Treat block comments between identifier tokens as whitespace outside quoted text and add a regression case.
- category: drift
  severity: warn
  detail: T027/T037, option B. README.md:207–209 instructs developers to mirror a query change and run the focused tests before opening a PR. tests/pipeline/test_stock_cover_alert.py:156–160 pins the entire first ten datasets. Updating two fixture comments at G1 only fixes landing. Any subsequent real edit to those ten queries still fails CI. operator/README.md:63 addresses temporary U1 edits only. Resolve and document how reviewed changes keep the F6 fixture in sync before V6.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: FAIL

## Review history and checks
Both reviewers' round 1 and 2 cases were checked against the repair notes and current files. The earlier widget reference, byte layout, queryLines, quoted dash, identifier spacing, diagnostic redaction, case and hex, YAML nesting and post-insertion fixture cases are covered. The new probes above expose separate gaps. No real secret, hand-written definition, export or live/CI success was found. Synthetic fixtures are explicitly marked and temporary.

The staged paths, tool names, LF guidance, nine prerequisites, E4 preparation and drift demonstration, E5 dependency, E6 review, U1 syntax, U6 recovery, evidence rules and superseded notes address the earlier documentation findings. The option A six-test conflict and README transfer are documented. Option B identifies the changed constants, fixture, banner and setup split, with the B2 and D7 regressions above. T006/T011 remain justifiably open.

With ../work/f3-dev/Scripts/python.exe, 114 synthetic tests passed and all 13 staged tests failed as expected on the current tree (eleven names, no definition, no bundle entry). No workspace or CI checks ran.

## Pending work
- 20/42 ticked. Record G1 before B or E. A requires the coherent pre-F4–F6 tree including the two-task job and matching tests. B requires re-planning for eleven datasets, four pages, the three-task job, revised contracts, checks and approved F6 fixture changes. Recheck T006/T011 and the findings above.
- B1–B4 need a build workspace, sales and CRM inputs, pipeline, metric view and forecast, plus inventory and refreshed stock cover under B. E1–E3 require the genuine export, normalization and validation.
- Prepare L1–L4 including comments, README, bundle, tests and LF rule. Complete E4 positive, negative, drift and full-suite checks, E5 repeat export and E6 review before L5.
- D1–D8 require clean deployment, lookup and location proof, pipeline and forecast checks. Run U1–U6 update and remote recovery, V1–V3 rendering and data checks, V4–V5 trusted CI and negative validation with secrets, and V6 README walkthrough. Record outcomes and repeat landing checks before official review.
