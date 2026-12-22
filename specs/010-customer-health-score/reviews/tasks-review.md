# Review — tasks — 2026-12-21

verdict: PASS

## Summary
The tasks cover the F10 scope and acceptance criteria, follow the spec, plan, research, data model and contract (including the five plan-review warnings), and have no blocking problem.

## Findings
- category: gaps
  severity: warn
  detail: T002 asks for "store tags for S04, S01, both, and none" but its overlay folders (`crm_lead/`, `res_partner/`, `res_partner_category/`, `ids_crm_lead/`, `ids_res_partner/`) omit `crm_tag/`. The shared `tests/fixtures/sql/odoo/crm_tag/` has S04 and S05 only; `S01 Palermo` (id 6) exists only in the `access/` overlay. Add `crm_tag/` with an S01 tag to the T002 overlay.
- category: coherence
  severity: warn
  detail: T013 says to make the `OdooAuthError` message "valid for any API key variable" and keep "the extract's behaviour and tests" unchanged, but `tests/odoo/test_client_retry.py::test_auth_errors_fail_at_once` matches `credentials.*ODOO_API_KEY`. The new message must still name `ODOO_API_KEY` after "credentials" (for example by naming both variables).
- category: coherence
  severity: warn
  detail: T025 is marked `[P]`, defined as having "no dependency on an unfinished task", but it links "the duplication commands of T023" and the Parallel section says "T025 after T023". Drop the `[P]`.
- category: coverage
  severity: warn
  detail: spec.md SC-006 ("A run over the demo's 150 companies finishes in under 2 minutes") is not checked by any task; T027 runs gates G1–G6, none of which covers run time. The `duration_s` field of `run_finished` could be checked against it in T027.

## Checklist
- Coverage of F10 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
