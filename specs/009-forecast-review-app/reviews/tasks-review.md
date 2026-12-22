# Review — tasks — 2026-12-21

verdict: PASS

## Summary
The tasks cover the F9 entry, the spec and the design artifacts and carry all six plan-review findings, with three non-blocking gaps in test wiring, gate failure handling and parallel marking.

## Findings
- category: gaps
  severity: warn
  detail: T025 tests `apps/forecast_review/change_store.py` against a real Postgres in CI, but T020 describes only a Lakebase pool with tokens from `generate_database_credential`, and T012 adds only `psycopg[binary,pool]` to `requirements-test.txt`, not `databricks-sdk`. T019 says to import the Databricks packages inside the connect function "so tests need neither"; T020 does not say this, nor how a test supplies `REVIEW_TEST_DSN` instead of a token connection. Without both, the test fails at import or has nothing to connect through.
- category: gaps
  severity: warn
  detail: The Phase 1 checkpoint requires "G1–G5 recorded as passed", but T009 gives a path only for a failed G1, G2 or G3. A failed G4 (group membership under user authorization, which FR-002 depends on, or a deferred F7 gate from T005) or G5 (`INSERT ... WHERE NOT EXISTS` into the filtered table, which T037 depends on) has no instruction. research.md also names only G1–G3 for the fallback, so T009 should at least say to stop and report to the coordinator on a G4 or G5 failure.
- category: coherence
  severity: warn
  detail: T012 is marked [P] and listed under "Foundational: T010, T011, T012, T013 together", but it adds "the `psycopg[binary,pool]` pin of T011", so it depends on T011. This contradicts the file's own definition of [P] ("no dependency on an unfinished task").

## Checklist
- Coverage of F9 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
