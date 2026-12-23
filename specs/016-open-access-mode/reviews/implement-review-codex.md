# Implement review — codex — 2026-12-23

verdict: PASS

## Summary
Reviewed the uncommitted working tree for `feature/F7b-open-access-mode` (11 modified tracked files and the requested untracked feature files); the implementation matches the tasks and contracts, with two documentation warnings.

## Findings
- category: drift
  severity: warn
  detail: `CLAUDE.md:36` (T021) says `tests/test_enforced_unchanged.py`, `tests/test_open_access_sql.py` and `tests/test_open_access_bundle.py` pin the enforced notebooks and pipeline files by hash, but only `tests/test_enforced_unchanged.py` does so. The same bullet says an open deploy needs `dashboard_readers` without naming `-t open`, the target that supplies that complex variable.
- category: drift
  severity: warn
  detail: `README.md:470` (manual dashboard deployment, adjacent to T022's open-mode documentation) still instructs `databricks bundle deploy` without `-t open`. The default `dashboard_readers` lists the seven groups, so that command does not use the open target's `users` reader on a workspace without those groups.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
