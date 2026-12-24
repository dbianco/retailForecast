# Review — plan — 2026-12-23

verdict: PASS

## Summary
The plan and its Phase 1 artifacts cover every F2 scope item, acceptance criterion and security note, trace all of FR-001 to FR-023 to concrete design decisions, and settle the specify-review warnings; the remaining findings are small inconsistencies and follow-ups that do not block task generation.

## Findings
- category: coherence
  severity: warn
  detail: The spec's FR-014 and US3-1 list four upload results ("uploaded / skipped–no destination / not needed–no file / failed"). data-model.md §3 and contracts/log-events.md add a fifth, `not_attempted`, for a model whose extraction failed. plan.md "Follow-ups" acknowledges the extension. It is a reasonable addition, but the spec does not list it. Either accept it explicitly or add it to FR-014 so the tests and the spec use the same list of values.
- category: coherence
  severity: warn
  detail: quickstart.md scenario map, row "US2-1, SC-003: 503, 503, 200", expects "exit 0; exactly two `odoo_retry` lines" but places the test in "`test_odoo_client.py` / `two_503`". An exit status exists only at the extractor level (`odoo_extract.main`), and the F2 criterion says the two 503s "complete the run". The tasks should add an extractor-level test, in `test_odoo_extract.py`, that runs `main()` against 503, 503, 200 and checks the exit code and the two retry lines. A client-only test does not prove that the run completes.
- category: coherence
  severity: warn
  detail: contracts/odoo-client.md declares `call(model, method, *, retry: bool | None = None, ...)` and documents only `retry=None` (read methods only) and `retry=False` (never). research.md R3 says "there is no opt-in for writes in this feature", and data-model.md §5 says "Write methods are never retried (FR-012)". The meaning of `retry=True` is not defined, for example on `create`. The tasks should either narrow the parameter so `True` is not accepted, or state that `True` on a write method is ignored or rejected, and test that case.
- category: coherence
  severity: warn
  detail: The specify-review branch warning is still open. plan.md "Decisions on open points" keeps the work on `nsandrin-clean` ("The difference from docs/plan.md's 'one branch per feature' is left for the coordinator"). docs/plan.md step 4 requires `feature/F<n>-<short-name>`. This does not block, but the coordinator should record the decision.
- category: gaps
  severity: warn
  detail: plan.md "Follow-ups" and research.md R15 say Python 3.11 compatibility of the new test pins (`requests==2.34.2`, `responses==0.26.3`, `pytest-cov==7.1.0`, `coverage==7.18.0`) "has not been checked" and leave it to the CI run at implement time. The tasks should include an early step that installs `requirements-test.txt` on 3.11, so a bad pin is found before the tests are written. The CI `test` step keeps `timeout-minutes: 1` (.github/workflows/ci.yml line 67). Adding `--cov` should fit within it, but the first CI run should confirm this.
- category: gaps
  severity: warn
  detail: plan.md "Follow-ups" says `specs/001-ci-pipeline/contracts/ci-checks.md` will still document `python -m pytest -q --durations=5` after F2 changes the command to `... --cov`. The plan leaves this to the coordinator. If nobody decides, F1's contract will no longer match ci.yml.

## Checklist
- Coverage of F2 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
