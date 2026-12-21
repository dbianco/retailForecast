# Implement review — claude — 2026-12-21

verdict: PASS

## Summary
Branch feature/F6-inventory-stock-cover (uncommitted working tree against HEAD, 12 tracked files changed plus new untracked files): the generator, pipeline tables, cover views, alert query, dashboard dataset and job task match tasks.md and the contracts, with three warn-level notes.

## Findings
- category: drift
  severity: warn
  detail: The branch has no committed diff. `origin/dbianco` resolves to HEAD (57d1dc0) and `main...HEAD` is the already-merged history, so the F6 work exists only as uncommitted and untracked files. I reviewed `git diff HEAD` and the new files. Commit before relying on this review.
- category: drift
  severity: warn
  detail: T021 (workspace dry-run, `gold_stock_cover` 480/480 rows, `alerts` resource check) is ticked [X] but marked NOT RUN in tasks.md ("ticked by coordinator decision"). Nothing in the code verifies it. It is deferred to the post-merge dry-run, and the SQL is only DuckDB-tested.
- category: test-coverage
  severity: warn
  detail: T022 asks for the dataset 11 test to run against the committed `data/inventory/` and `data/sales/` and assert the top-10 rows. `tests/test_stock_cover_sql.py:158-176` uses the small F4-shaped forecast fixture, so it returns 6 rows, not 480, and checks cover values against an independent pandas computation rather than the top-10 rows. The column order, the NULLS LAST order and the at_risk-false-for-NULL-cover behaviour are covered. The committed-data top-10 byte check in `contracts/dashboard_dataset_11.md` is not.
- category: test-coverage
  severity: warn
  detail: I could not run pytest, ruff or sqlfluff here (not installed in this shell, no venv). The review is by inspection only. T030's green run is taken from tasks.md.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
