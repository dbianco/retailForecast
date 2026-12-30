# Review — tasks — 2026-12-24

verdict: PASS

## Summary
tasks.md covers every F3 scope item and acceptance criterion. It follows the plan's decisions (I1–I6, frozen verdict, sticky hold, out-of-order exclusion, versioned settings, required manual Databricks verification) and maps all four plan-review warnings to concrete tasks. The only findings are minor warnings about test coverage of two CLI contract rows, the order of one test relative to the contract fix it relies on, and story test selection.

## Findings
- category: coverage
  severity: warn
  detail: contracts/cli.md "Exit status" says "Missing or invalid Odoo configuration in reconcile mode also exits 1" and, for code 130, "The summary line is written, then `KeyboardInterrupt` is re-raised, as in F2". No test task covers either for reconcile mode. T039 only says "Keep F2's summary-on-interrupt behaviour", and T021/T037 test Odoo errors, upload errors and log events, but not a missing `ODOO_*` setting or an interrupt during `--reconcile`. Add both cases to T021 or T037, for example `test_reconcile_missing_config_exit_1` and `test_reconcile_interrupt_writes_summary`.
- category: coherence
  severity: warn
  detail: T027 (`test_f8b_backdated_settings_row_documented`, Phase 4) asserts "the behaviour the contract documents after T040": a backdated settings row releases S2. T040, which adds that qualification to contracts/pipeline-tables.md, is in Phase 7. Until T040 runs, the contract (pipeline-tables.md line 44) still says without qualification that "settings changes never release it". So for all of Phases 4–6 a passing test contradicts the written contract. Make the pipeline-tables.md part of T040 a prerequisite of T027, or move it into US2, so the test and the contract change together, as T027's own docstring asks.
- category: coherence
  severity: warn
  detail: T014's safety tests sit in Phase 3 (US1) but are named `test_us2_2_…`, `test_us2_3_…`, `test_us2_4_…`, `test_superseded_older_snapshot`, `test_fr014_later_snapshot_protects` and `test_edge_duplicate_upload_identical`. The US1 "Independent Test" runs `tests/pipeline -k us1`, which selects none of them. Yet the US1 checkpoint says "incomplete snapshots, archived records and recently written records remove nothing". Add these names (or `us2_2 or us2_3 or us2_4 or superseded or fr014 or duplicate_upload`) to the US1 selection so that checkpoint is actually checked.
- category: coverage
  severity: warn
  detail: The F3 acceptance criterion "takes under 30 seconds" is guarded offline only by the request-budget test with a simulated clock (T037). The real timing is check V3 inside T044, and T044 can be done only by an operator against live systems. This matches plan step 7 and research R13, and T045/"Status reporting" correctly report the feature as "offline-verified, Databricks verification pending" until then. Noted so the coordinator does not read the offline T042 pass as meeting SC-003 and SC-001 end to end.

## Checklist
- Coverage of F3 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
