# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
On nsandrin-clean I reviewed 12 implementation and test files against HEAD, including five untracked files, and reproduced two approval sequences that move recorded detection dates despite all 113 focused offline tests passing.

## Findings
- category: correctness
  severity: blocking
  detail: T029/T032/T035, FR-020. odoo/odoo_extract.py:512–517 retries a failed approval upload with the original local timestamp. src/pipeline/crm_pipeline.sql:391–405 ranks it ahead of approvals already applied in the volume. In DuckDB F-10, S2 was signed Dec 23 but not uploaded, S3 was approved and uploaded Dec 26, and a refresh showed S2 bypassed and lead 1 detected Dec 24. Adding the retried S2 file with its Dec 23 signature and Dec 27 upload changed S2 to superseded and moved detection to Dec 17. This follows the revised retry contract but violates plan I3. Preserve effective publication order across retries and test a refresh between the successful approval and the retry.
- category: correctness
  severity: blocking
  detail: T032/T035, FR-020. src/pipeline/crm_pipeline.sql:399–405 gives S3 priority on a full timestamp tie. tests/pipeline/test_crm_deletes.py:741–750 assumes both files first appear together. With the same timestamps and a DuckDB refresh after S2 alone, lead 1 was detected Dec 17. Adding S3 then changed S2 from superseded to bypassed and moved detection to Dec 24. Equal file modification times do not establish simultaneous ingestion. Preserve prior decisions across separate refreshes or enforce a unique publication order and test both arrival orders with intermediate refreshes.
- category: correctness
  severity: blocking
  detail: T029, FR-016. odoo/odoo_extract.py:512–517 parses only the first line of an existing local approval, reads only approved_at and uploads the whole file under the requested name. A file named for S2 containing an S3 approval or an additional S3 line authorizes S3 because src/pipeline/crm_pipeline.sql:359–368 trusts the row identity. Validate exactly one row matching the requested snapshot and model and a valid timestamp before retrying, and reject mismatches without uploading.
- category: drift
  severity: warn
  detail: T042. specs/003-detect-odoo-deletes/tasks.md:189 still labels round 1 as the latest run (296 total and 103 focused tests). The round 2 implementation report records 306 total and 113 focused tests. Update the note with the timing decision.

## Pending work
- T042 remains open for the under-10-second target. The report measured 21.23–22.31 s and my focused run passed 113 tests in 23.20 s, excluding the separate generator test.
- T044 requires operator execution of Databricks V1–V8, including the V6 listing-order check. No live checks were performed.
- T045 sign-off awaits operator evidence, the timing decision and resolution of the findings above.

## Earlier findings
Round 1 snapshot collisions, end-row and timestamp checks, normal later approvals, missing-config run_start, approval error formatting, T004 and T038 wording are fixed. The T042 note went stale again. Round 2 adds the exclusive-create fallback, preserves first approval files on duplicate publication and resolves equal signing times with distinct upload times. The expanded intermediate decision assertions address both rounds' coverage findings. The retry and split-refresh cases above limit the approval fixes.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: FAIL
