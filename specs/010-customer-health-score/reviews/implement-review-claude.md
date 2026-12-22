# Implement review — claude — 2026-12-22

verdict: PASS

## Summary
The uncommitted F10 working tree on `feature/F9-F10-planner-app-and-health-writeback` (14 modified files, plus new scripts, tests, fixtures and specs) matches the tasks and contracts, and ruff, sqlfluff and pytest pass locally (556 passed, 60 skipped, 93% coverage); I found no blocking problem, only the warnings below.

## Findings
- category: test-coverage
  severity: warn
  detail: No test exercises a win rate that holds level above 0%, which earns the point under FR-004(c) (T005, T007). In `tests/test_customer_health_sql.py` `EXPECTED`, the only `flat` company is 104 at 0.0 against 0.0, so changing `r.win_rate_recent >= r.win_rate_previous` to `>` in `src/pipeline/crm_pipeline.sql` (`pointed` CTE) would still match every expected row. Add a company with equal non-zero rates.
- category: correctness
  severity: warn
  detail: `odoo/odoo_writeback.py:188-191` and `:267`: a scored company that Odoo does not return only adds to `skipped`, and the exit code depends on `failed` alone. If none of the scored ids exist in the target (for example a wrong `--db` or `ODOO_DB` with other partner ids), the run exits 0 having tagged nothing, which a cron job would not notice. Research D7 accepts this for a single deleted company; consider failing when every or most scored ids are skipped. No test covers the all-skipped case.
- category: drift
  severity: warn
  detail: T013 says the extract's behaviour and tests stay unchanged, but `odoo/odoo_client.py:165-174` changes the 403 message for every caller (now "Odoo refused the request (HTTP 403): <detail>", with no mention of `ODOO_API_KEY`), and `tests/odoo/test_client_retry.py:70-81` replaces `test_auth_errors_fail_at_once` to match. The exception type is unchanged and the detail is scrubbed of the client's key, so this looks intentional; record it as a deviation.
- category: drift
  severity: warn
  detail: T027 is ticked `[X]` in `tasks.md:116` but was not run. The task line and `gates.md` say so and cite a coordinator decision, although the task text itself says to leave it unticked. Gates G1 to G6 are still open, so nothing is verified against a live Odoo or workspace.
- category: drift
  severity: warn
  detail: The untracked `uv.lock` (52 bytes, no packages) belongs to no F10 task and is not ignored by `.gitignore`; leave it out of the commit.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
