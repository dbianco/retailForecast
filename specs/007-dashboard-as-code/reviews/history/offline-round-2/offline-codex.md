# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
On nsandrin-clean at 00f619b I reviewed 13 F8 files including the repaired C-D contract and found five blocking issues and three warnings in the offline preparation.

## Findings
- category: test-coverage
  severity: blocking
  detail: T009, C-D6. operator/test_dashboard_definition.py:174–184,280–284 still counts any datasetName under pages. Removing the first synthetic layout item and setting pages[0].datasetName to syn01 passed all C-D checks with no widget using that dataset. Count only references in widget queries and add this negative test. Internal name resolution itself is fixed.
- category: correctness
  severity: blocking
  detail: T008, C-D3/C-D4. operator/test_dashboard_definition.py:67,130–139,245 treats '--' inside a SQL string as a comment. The probe SELECT '--' FROM other.demo.sales yielded no C-D4 problem and normalises identically to SELECT '--' FROM local_sales. Preserve quoted literals and identifiers when stripping comments and test both guards with this case.
- category: security
  severity: blocking
  detail: T009/T010, E2. operator/dashboard_tool.py:56,167–168 prints unvalidated displayName when stripping location keys before C-D7 runs. operator/test_dashboard_definition.py:425 interpolates raw defaults and parameter values into C-B4 errors. A synthetic email as schema default appeared twice. Line 181 also copies arbitrary JSON keys into error paths. Use positions and known field names only and exercise normalise and check output plus pytest diagnostics with synthetic sensitive values.
- category: correctness
  severity: blocking
  detail: T023/T034, G1 option B. operator/README.md:58,103–105 and contracts/operator-checklist.md:44–46 run setup before claiming a deploy with no tables. src/00_setup.sql:21–29 already creates gold_demand_forecast. Split setup so the placeholder runs after D4/D5 and before D6, or explicitly re-plan FR-010. Include inventory input at D2 and expect dataset 11 to show forecast_missing before the forecast with inventory present (src/pipeline/retail_pipeline.sql:274). Align operator/readme-landing-edits.md:34 and the report with the selected baseline.
- category: drift
  severity: blocking
  detail: T029, C-B7. contracts/operator-checklist.md:61 directs operators to commit the U6 scratch title or force deploy over remote edits. operator/README.md:118 also allows keeping the scratch change and omits E3. T029 forbids committing these edits. Pull, normalise, check and inspect the title-only diff, then restore the original title in the isolated workspace and reconcile the local copy without forcing deployment. Stop on unrelated remote changes.
- category: test-coverage
  severity: warn
  detail: T010. operator/test_dashboard_definition.py:325–358,395 accepts nested descendants as direct YAML properties. Moving dataset_schema beneath an unrelated child of the dashboard left check_cb2 green. Require immediate children at each path level and add a misplaced-key case. The actual snippet has the right indentation.
- category: drift
  severity: warn
  detail: T030. tasks.md:340 still makes E5 depend on T023, which needs the landing change that follows E5 in operator/README.md:96–105. Update the dependency and T030's committed-file comparison to the saved E2 baseline. Keep the first scratch copy separate when repeating E2.
- category: drift
  severity: warn
  detail: T032/T034. contracts/operator-checklist.md:44 asks to record a workspace warehouse name despite operator/README.md:103 limiting evidence to yes/no. operator/README.md:125 and contracts/operator-checklist.md:70 also omit T032's explicit evidence of lookup resolution in the trusted CI log. Record only the match and resolution outcomes.

## Pending work
- G1 remains pending. A correctly isolates the pre-F4–F6 SQL, tests, fixture, README and two-task job and accounts for six conflicting tests. B needs reviewed contract, constant, widget, setup and prerequisite changes, the three-task baseline and approval for both F6 fixture comments. The F6 prefix check also covers dataset 10 (tests/pipeline/test_stock_cover_alert.py:156–161). For B distinguish the focused E4/U1 scratch checks from full-suite acceptance after reverting, and account for the fixture in future permanent README edits.
- Resolve findings, rerun checks and revisit T006/T011 after G1. The staged paths are disclosed correctly. I reproduced 92 synthetic passes and 13 expected staged failures with the specified interpreter. No definition file, invented export, live evidence or CI success was found. All 30 checklist outcomes remain pending.
- Complete B1–B4 with source data, CRM, pipeline, metric view and forecast. Obtain a genuine E1 export, normalise and check it, prepare L1–L4, run E4 including deliberate breaks, drift and full suite, compare E5 and review E6 including C-B5 before L5 and the PR.
- Complete D1–D8 including CLI support, warehouse lookup, schema probe and forecast checks, U1–U6 including the remote guard, V1–V3 per-page and location evidence, trusted and negative CI checks V4–V5 with secrets, and V6 README walk-through. Update results and README only with observed evidence.

## Round-one verification
Both archived reviews were checked. C-D8 byte handling, LF landing rule, queryLines type, spaced and quoted names, case and hex checks, unique internal names, original C-D7/C-B3 redaction examples, tool names and E2 command are repaired. The remaining usage, SQL and disclosure cases are above. G1 and L1–L4 now precede their consumers, E6 covers untracked contents, T026 includes both directions, B1 counts nine objects, U1 places LIMIT before the terminator and insertion tests use an isolated bundle. Option B now names the constants. Deferring the splitter and landing copy is justified.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: FAIL
- Blocking tasks have corresponding tests: FAIL
