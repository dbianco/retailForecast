# Implement review — claude — 2026-12-23

verdict: PASS

## Summary
Branch feature/F15-vector-search-ask-catalog (uncommitted work against HEAD; the origin/dbianco and main diffs are unusable as a base, so I reviewed `git diff HEAD` plus the untracked F15 files, 7 modified and about 25 new files): all 28 tasks match their ticks, the contracts are honoured, no secret reaches code or logs, and `pytest tests/catalog_search tests/test_access_control_sql.py` (237 passed) and `ruff check` on the F15 files pass. Only warnings remain, all about workspace behaviour that was never run.

## Findings
- category: correctness
  severity: warn
  detail: src/07_catalog_vector_index.py:117 (T015) calls `wait_for_index(index.describe, SYNC_TIMEOUT)` right after `sync_when_idle(...)` (line 111) or `create_delta_sync_index` (line 114). `wait_for_index` returns as soon as `describe()` reports `ready`. If the status has not yet left ready after `sync()`, the notebook prints a final state before the sync has run. gates.md U12 and the README record this as unobserved. Nothing in the code or tests can settle it.
- category: correctness
  severity: warn
  detail: src/05c_apply_access.sql (the two F15 `assert_true` checks, T019) makes the `apply_access` task of `retail_daily` fail whenever `dim_product_catalog` is non-empty and does not cover `dim_product` exactly. That is a coupling between the daily job and the by-hand notebook, which D2 tried to avoid. gates.md U10 and the README accept it, and `tests/test_access_control_sql.py` covers the partial, swapped and duplicate cases in DuckDB. It stays a warning until it has run in a workspace.
- category: drift
  severity: warn
  detail: apps/catalog_search/settings.py:56-58 requires `DATABRICKS_PROFILE` in `index` and `fallback` modes. `apps/catalog_search/app.py:44-46` (`user_token`) uses a forwarded `X-Forwarded-Access-Token` first, so a profile is only needed for local runs. The contract (contracts/search-api.md "Settings") lists the profile as rejected when `DEFAULT` or empty, so the code follows it. Only a Databricks-App deployment would be blocked, and F15 does not deploy the app.
- category: test-coverage
  severity: warn
  detail: T016 and T021 (the notebook run twice in each mode, no duplicates, the SQL file read from the working directory at src/07_catalog_vector_index.py:92, and the non-admin run) have no test, and no test could cover them without a workspace. They are ticked `NOT RUN` and point at gates.md U5, U6 and U4, as T022 and T028 require. Not a defect, listed for the record.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
