# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
I reviewed 12 changed or new files outside specs in the nsandrin-clean working tree and reproduced two ways that approval ordering can still backdate deletions.

## Findings
- category: correctness
  severity: blocking
  detail: T029/T032/T035, FR-020. odoo/odoo_extract.py:445–462 rewrites the same approval filename with a fresh timestamp and uses the overwrite default at line 152. The repair at src/pipeline/crm_pipeline.sql:356–387 now depends on retaining the earliest approval. In the DuckDB F-10 fixture, approving S3 on Dec 24 then S2 on Dec 26 preserved S2 as bypassed. Simulating a rebuild from the files left after repeating S3 on Dec 27 made S2 superseded and moved lead 1's detection from Dec 24 to Dec 17. Preserve the first approval at publication or retain every approval in immutable files. Test replay from the surviving files, including a duplicate approval.
- category: correctness
  severity: blocking
  detail: T032/T035, FR-020. odoo/odoo_extract.py:455 records approval times to the second. src/pipeline/crm_pipeline.sql:385–387 treats equal timestamps as both approved. In DuckDB I added S3 then S2 with the same approved_at of 2026-12-26 10:00:00, refreshing after each. S2 changed from bypassed to superseded and lead 1's detection moved from Dec 24 to Dec 17. The comparison implements the revised formula but ties defeat plan I3. Define a deterministic tie rule that preserves bypass, document it and test equal timestamps in both arrival orders.
- category: test-coverage
  severity: warn
  detail: T024–T025/T034. tests/pipeline/test_crm_deletes.py:137–150 still compares expected statuses by name alone. The new decisions assertions cover F-10 and US2-6, but F-2 at lines 446–456 and F-9 at lines 559–568 still omit expected intermediate approval, predecessor and hold fields. Apply the same decision checks across the remaining sequences so a stable wrong decision cannot pass.

## Round-one verification
Exclusive snapshot publication, distinct end-row counting and strict start timestamps address the original collision and completeness cases. The original F-10 sequence with distinct approval times passes in DuckDB. The two additional sequences above expose limits of that repair. Intermediate decision coverage improved only in selected scenarios.

Both logging issues are fixed. Configuration failures emit run_start with null retry, and approval errors retain a single prefix. T004 documents the harness location, T038 preserves the F2 mode field and T042 records the revised timing. No new secret exposure or injection site was apparent in the offline changes.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: FAIL

## Pending work
- Resolve approval replay and timestamp ties and extend intermediate decision assertions.
- T042 remains open. The reported 103 extractor and pipeline tests took 20.17–20.63 s against the under-10-second target. The additional generator test is outside that timing. This review used targeted in-memory DuckDB reproductions.
- T044 requires operator verification of Databricks V1–V8, including concurrent upload evidence for V6.
- T045 sign-off awaits the operator results and resolution of the outstanding items.
