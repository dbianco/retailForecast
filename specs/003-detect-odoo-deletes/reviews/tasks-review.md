# Review — tasks — 2026-12-18

verdict: PASS

## Summary
The 30 tasks cover every point of the F3 entry (reconcile mode, snapshot table, silver/dim filter, audit table, archived safety, 30 s target, README) and follow the plan, with only warn-level ordering and consistency issues.

## Findings
- category: coherence
  severity: warn
  detail: T006 allows a fallback to `search_read(fields=["id"])` if `search` rejects `limit`/`offset`/`order`, but T024 asserts "no `search_read` or `fields_get` call is made" and plan Design Decision 2 says "No `search_read`". If the fallback is taken, T024 and T007 ("no record payload requested") contradict the implementation. Word T024 so it allows the fallback, or note that plan.md Decision 2 is amended when T006 resolves.
- category: gaps
  severity: warn
  detail: T001 sits in Phase 1 but asks to record "which of `search` or the `search_read(fields=["id"])` fallback wins (decision in T006)". T006 is in Phase 2, so T001 cannot be finished before it. Move that sub-item to T006, or split T001.
- category: gaps
  severity: warn
  detail: T001 is a human approval gate (R5, detection date = snapshot capture time) and it blocks T019. Until it is approved, `spec.md` Assumptions still say "the date of the pipeline refresh that first sees the record missing", which contradicts plan.md, research R5 and T017/T019. The task list handles this, but the coordinator should get the approval before the implement stage reaches T019. Everything else can proceed.
- category: coverage
  severity: warn
  detail: contracts/snapshot-files.md and research R3 require the empty-result marker row (`id` null). T010 (the implementation) does not mention it. Only T021 tests it and T025 ("fixes the tests reveal") would add it. State the marker row in T010 so the first implementation is complete.
- category: coverage
  severity: warn
  detail: T012 casts `snapshot_at` (ISO string with `+00:00`) to TIMESTAMP and T013 compares it with Odoo `create_date` (naive UTC string, per R6). No task or fixture checks timezone handling, and DuckDB and Databricks treat offset strings and session time zones differently. Add a fixture or assertion for the comparison in T009/T016, or state the cast to use in T012/T013.
- category: coverage
  severity: warn
  detail: T024 proves SC-003 only against a fake session, so it measures local code time, not Odoo latency. The F3 criterion (700 opportunities and 150 companies under 30 s) is then only confirmed against a live Odoo in the manual quickstart (T030 skips steps 3 and 4). Mention that in the test or in the notes so the pass is not over-read.

## Checklist
- Coverage of F3 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
