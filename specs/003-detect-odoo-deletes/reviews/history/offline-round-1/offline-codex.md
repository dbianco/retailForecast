# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
The offline review of 12 changed runtime, documentation and test files on nsandrin-clean found three blockers affecting snapshot integrity and audit dates, plus two warnings.

## Findings
- category: correctness
  severity: blocking
  detail: T019–T021. odoo/odoo_extract.py:416 sends snapshots through the uploader at odoo/odoo_extract.py:161 with overwrite=True. Two runs with different output directories and the same second-resolution stamp can replace the same volume object, changing the contents and upload time used by T030. Locally, concurrent writers share a truncating temporary file at odoo/odoo_extract.py:375 and the existence check at lines 381–383 is separate from os.replace. Enforce exclusive publication at both destinations and test collisions without changing F2 uploads.
- category: correctness
  severity: blocking
  detail: T016/T030. src/pipeline/crm_pipeline.sql:184 checks only for the presence of an end row and line 215 accepts any castable timestamp. Data-model §4.1 requires exactly one distinct end row and a YYYY-MM-DD HH:MM:SS start. In separate DuckDB runs with 100 old leads and 99 listed, adding a second end row with id 123 alongside the null-id end row or supplying a date-only start each produced applied and one deletion. Reject both inputs per file and across files while preserving identical duplicates.
- category: correctness
  severity: blocking
  detail: T032/T035, FR-020. src/pipeline/crm_pipeline.sql:346–350 discards approval order and lines 379–384 recompute earlier holds from all approvals. Lines 723–724 and 759 then backdate detections. In DuckDB, S1 listed 100 leads and S2 and S3 listed the same 80. Approving S3 dated 20 removals to December 3. Adding approval for already bypassed S2 changed it to superseded and moved all 20 dates to December 2. Preserve the bypass decision when processing subsequent approvals, as required by plan I3, and extend tests/pipeline/test_crm_deletes.py:549 through that second approval.
- category: drift
  severity: warn
  detail: T039. odoo/odoo_extract.py:469 constructs the client before emitting run_start. Missing credentials or invalid retry configuration skip the once-per-run event required by contracts/log-events.md. tests/odoo/test_reconcile.py:357 explicitly expects only run_summary. Align the failure event sequence and test with the contract or document a configuration-error exception.
- category: test-coverage
  severity: warn
  detail: T024–T025/T034. tests/pipeline/test_crm_deletes.py:137–150 compares complete outputs only against a rerun and checks expected statuses using the id-to-status map. Intermediate check_state calls disable reruns. For example, lines 549–558 do not check the complete expected status rows at each step. Include expected predecessor, threshold, approval and hold fields for intermediate states so stable but incorrect values fail.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: FAIL

## Pending work
- Resolve the findings above and rerun the offline checks. This review used targeted synthetic DuckDB reproductions and the implementation report for full-suite results.
- T042 remains open for timing. The report records 17.32–17.37 s against a target under 10 s. Other offline checks passed per the report.
- T044 remains with the operator. Record Databricks V1–V8 including the concurrent-upload refresh in V6 and resolve any failures.
- T045 final sign-off awaits T044. Keep the report marked offline-verified, Databricks verification pending until all live checks pass.
