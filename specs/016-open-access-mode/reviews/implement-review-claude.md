# Implement review — claude — 2026-12-23

verdict: PASS

## Summary
Reviewed the uncommitted working tree of `feature/F7b-open-access-mode` (HEAD equals `origin/dbianco` at 1b90a1e; 11 modified files plus the new notebooks, tests and specs), and it matches the tasks and contracts, with only warnings; ruff and sqlfluff pass and pytest gives 1089 passed, 61 skipped, 93.34% coverage.

## Findings
- category: drift
  severity: warn
  detail: The branch has no commits against its base, so `git diff origin/dbianco...HEAD` is empty and this review covers `git diff HEAD` plus the untracked files (consistent with "Do not commit unless the owner asks" in tasks.md). The untracked set also holds `uv.lock` (3 lines, no packages, `requires-python = ">=3.11"`), which no task or plan.md names; check it before committing.
- category: drift
  severity: warn
  detail: `CLAUDE.md:36` (T021) says "`tests/test_enforced_unchanged.py`, `tests/test_open_access_sql.py` and `tests/test_open_access_bundle.py` pins the two enforced notebooks and two pipeline `.sql` files by hash". Only `tests/test_enforced_unchanged.py` pins hashes. The same bullet says an open deploy needs `dashboard_readers` but never names the target `-t open`, the only way to set that complex variable (FR-016); the Bundle line (`CLAUDE.md:24`) does not give it either.
- category: drift
  severity: warn
  detail: `README.md:470` (step 11 of the manual path, which steps 3 and 10 now extend to open mode) still says to deploy the dashboard with plain `databricks bundle deploy`. The default `dashboard_readers` names the seven groups, so on a workspace without them this deploy fails; it needs `-t open` (FR-016, US1).
- category: correctness
  severity: warn
  detail: `odoo/odoo_writeback.py:112` and `src/approval_sync_lib.py:48` trust the caller's `open` value without checking the deployment. With `--access-mode open` against an `enforced` workspace, a region-group identity reads a filtered, non-empty `gold_customer_health` and the write-back removes health tags from the companies it cannot see; the sync widget likewise lets rows hidden by the filter be inserted again. This follows research D5b/D5c and the default is safe, but the `--access-mode` help text, `README.md` and the widget do not warn about this misuse.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
