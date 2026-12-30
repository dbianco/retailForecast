# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
On `nsandrin-clean` at `00f619b` plus local edits, I reviewed 12 F8 files and confirmed the export and live results remain pending, but the staged checks miss contract violations and the landing instructions have conflicting prerequisites.

## Findings
- category: correctness
  severity: blocking
  detail: T009, C-D6. operator/test_dashboard_definition.py:129–138,205–208 counts any page datasetName and accepts an unresolved reference equal to a displayName. Replacing syn01 with kpis_last_30_days in the synthetic widget passed every C-D check. Duplicate internal names also overwrite entries. Require unique internal names and count only resolved widget query references. operator/selftest/test_validators_on_synthetic_fixtures.py:199 tests unknown_id instead of the display name its test promises.
- category: test-coverage
  severity: blocking
  detail: T009, C-D8. operator/test_dashboard_definition.py:83 translates line endings before comparison. operator/selftest/test_validators_on_synthetic_fixtures.py:247–251 explicitly accepts CRLF. This also accepts a CRLF export outside Git and proves nothing about committed bytes. Compare raw UTF-8 bytes, establish LF checkout behavior for the file and align contracts/operator-checklist.md:25 with the Windows normaliser.
- category: correctness
  severity: blocking
  detail: T008, C-D4. operator/test_dashboard_definition.py:64,183–187 requires adjacent dots and simple identifiers. The check returned no problems for SELECT * FROM other . demo . sales. Matching SQL and JSON edits can therefore bypass the location guard. Cover spaces around dots and quoted identifiers containing punctuation.
- category: security
  severity: blocking
  detail: T009/T010, C-D7/C-B3. operator/test_dashboard_definition.py:159,327–328 includes every unexpected display name and the entire offending YAML line in diagnostics. operator/dashboard_tool.py:178 prints them, exposing rejected e-mails, tokens or warehouse IDs in logs. Report positions and rule names without raw values. The lowercase-only pattern at line 67 also accepted a synthetic uppercase 16-hex literal in the bundle.
- category: drift
  severity: blocking
  detail: T019–T022. operator/README.md:20,41 permits proceeding through E despite the decision gate before B2. Lines 58–68 require L2 output for E4 and E4 before L2. contracts/operator-checklist.md:27–29 requires a test still awaiting L3 and a committed file before the first commit. Gate B2 on the decision, prepare the local landing files before E4, compare E5 against the first normalised export, then review E6 including new file contents before committing.
- category: correctness
  severity: blocking
  detail: T011/T014–T018, C-B5. operator/README.md:38–40 understates option A. HEAD datasets 5/6 also break tests/test_notebook_b2b.py:247–272, which requires the B2B series, interval columns and header dependencies. tests/pipeline/test_stock_cover_alert.py:156–164 explicitly requires dataset 11 even after a fixture update. Isolate A on the pre-F4–F6 baseline including tests and the two-task job. operator/readme-landing-edits.md:35–38,46 assumes the F6 refresh and alert. For B, revise validators, widget bindings, prerequisites, checklist and jobs baseline alongside the contracts before building. implementation-report.md:95,104 still prescribes ten datasets after either decision.
- category: correctness
  severity: warn
  detail: T008, C-D3. operator/test_dashboard_definition.py:118–122,167–173 accepts null queryLines when a fallback query matches SQL. Validate an array of strings and compare its joined text exclusively.
- category: drift
  severity: warn
  detail: T026. operator/README.md:68 labels L5 as covering the drift demonstration, but reverting each negative edit omits the required positive step. Change dataset 10 in JSON, observe failure, mirror it in SQL, observe success, revert both and record the result.
- category: drift
  severity: warn
  detail: T034. contracts/operator-checklist.md:15 expects ten source objects. Part A and operator/verify_prerequisites.sql:7–17 list nine distinct objects supporting ten datasets. Run the forecast counts only after D8 on the clean workspace.
- category: correctness
  severity: warn
  detail: T029. operator/README.md:84 says to append LIMIT 3. src/03_dashboard_queries.sql:200 ends in a semicolon, so literal appending creates a separate invalid statement. Insert the clause before the terminator in both copies.
- category: test-coverage
  severity: warn
  detail: T010. operator/selftest/test_validators_on_synthetic_fixtures.py:81,316–322 assumes the repository bundle has no dashboard and reapplies the snippet. After L2 the advertised anytime self-test fails. Use an isolated pre-insertion fixture for absence and insertion cases.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: FAIL
- Blocking tasks have corresponding tests: FAIL

## Pending work
- 20 of 42 tasks are ticked. The specified Python environment reproduced 47 passing synthetic tests and 13 expected staged failures with no skips. No repository definition, invented export, actual credentials or fabricated live/CI evidence was found. The security finding concerns diagnostic behavior. All 30 checklist results remain pending.
- Resolve A or B before B2, including F5 tests, F6 fixture, job baseline and README. Correct the findings and rerun T006/T011 and the scope and security checks.
- B1–B4 and E1–E6 require the build workspace, data, CRM, metric view, forecast, editor build, genuine export, sanitisation, repeat export, local landing preparation, E4 and deliberate breaks. Complete T012–T018 and T026, review the full change and land the definition, tests and bundle together.
- D1–D8 require clean-workspace CLI validation, warehouse lookup, initial deploy, schema probe, pipeline, metric view and before/after forecast evidence. U1–U6 require the update, rollback and remote-edit recovery.
- V1–V6 require per-page rendering, B2B rows, location evidence, trusted positive and throwaway negative CI checks with configured secrets, and a new developer's README walk-through. Record results and update the README only as evidence arrives.
