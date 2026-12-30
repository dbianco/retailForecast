# Review — tasks — 2026-12-28

verdict: PASS

## Summary
tasks.md covers every F5 scope item and acceptance criterion and every FR/SC, follows the plan, research R1–R16 and the contracts, and turns all four plan-review warnings into explicit gates (G0–G3) or Deviation D1; only minor warn-level points about gate scope and baselines remain.

## Findings
- category: coherence
  severity: warn
  detail: GATE G0 (T001, and the W1 row of the warnings table) lists F3's working-tree changes as `src/pipeline/crm_pipeline.sql`, `odoo/odoo_extract.py`, `tests/pipeline/`, `tests/odoo/test_reconcile.py` and `specs/003-detect-odoo-deletes/`. It files `requirements-test.txt`, `src/01_generate_data.py`, `tests/odoo/conftest.py` and `tests/test_generator.py` under "other dirty files". The local diffs show these four are also F3 work. `requirements-test.txt` adds `duckdb==2.0.1`, which the DuckDB harness behind T026–T029, T032, T033 and T045 needs. `tests/odoo/conftest.py` adds F3's `FakeOdoo.seed_ids` and domain-aware `search`, which `test_reconcile.py` needs and which T025's extractor tests run alongside. `src/01_generate_data.py` creates the `odoo_reconcile/snapshots|approvals` landing folders ("F3, research R14") that the pipeline needs for T047 and T053. So G0 could be recorded PASS while F3's own test and runtime dependencies are still uncommitted, and T046's `git status --short` / `git diff --stat` scope check would then show these files as dirty. Suggest that G0 require all F3-related dirty files to be committed together: the four above, plus `README.md` if its pending diff is F3 documentation.
- category: coherence
  severity: warn
  detail: T054 (V-C1) expects "dataset 6 returns 20 rows identical to the T006 baseline". T006 records only "the dataset 6 row count", not the rows. The one full baseline, `gold_demand_forecast_f5_baseline`, is dropped at the end of T051, and the Phase 7 order (T050 → T051 → T052 → T053 → T054) runs that before T054. As written, the identity check has no baseline to compare against. Either have T006 also save the dataset 6 result rows, or move the "drop the baseline table" step from T051 to after T054.
- category: coherence
  severity: warn
  detail: T009 (G1) blocks T030–T033, including the offline extractor and pipeline work (T031 to T033). This matches plan outline step 0 ("stop before steps 2–7"). However, T009's own text and "If G1 fails" also say that US2 waits on a coordinator decision. On a refusal, the R4 tag fallback would change T024/T028/T030–T032 (category from a tag, not `x_b2b_category`). tasks.md does not say whether T024–T029, which are not G1-gated, should be held or discarded in that case. This is acceptable because escalation is required, but a one-line note would avoid writing US2 tests that a fallback decision makes obsolete.
- category: gaps
  severity: warn
  detail: These operator gates remain open, as plan-review allowed: G0 (F3 uncommitted), G1 (V-O1 spike, T009), G2 (four clarify defaults, T003) and Deviation D1 (FR-018 `with_contracts` interpretation, T040/T057). Each one is tracked by a named task, says what it blocks, and leaves at least the library work (T010–T020, T035–T037) unblocked. None of them blocks task generation or the start of implementation. They need operator action before the gated tasks run.

## Checklist
- Coverage of F5 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
