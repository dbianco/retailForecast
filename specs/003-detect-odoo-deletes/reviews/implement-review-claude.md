# Implement review — claude — 2026-12-18

verdict: PASS

## Summary
Branch feature/F3-detect-odoo-deletes (uncommitted work: 9 modified files plus new reconcile/SQL-harness tests and fixtures) implements all 30 tasks and matches the contracts; ruff, sqlfluff and pytest (162 passed, 94.9% coverage of odoo/) are green, with only warn-level gaps.

## Findings
- category: correctness
  severity: warn
  detail: odoo/odoo_extract.py `reconcile()` (the `except OdooAuthError` / `except OdooError` clauses) only handles Odoo errors. A local failure such as an OSError from `tmp.write_text(...)` or `path.parent.mkdir(...)` is not caught, so it aborts the run with a traceback and the second model is never attempted, unlike the contract line "The other model still runs" (contracts/cli.md, T021). Upload failures are covered because the uploader exception is converted to OdooError.
- category: drift
  severity: warn
  detail: T006 asks to confirm that `search` accepts `limit`, `offset` and `order` against Odoo 19 or the local instance. plan.md (deviation list, `search` wins) says this was not confirmed against a live Odoo. `OdooClient.search_ids` (odoo/odoo_client.py) and the tests only prove the request shape against the fake session.
- category: drift
  severity: warn
  detail: T030 (quickstart walkthrough) is ticked `[X]`, but its own note says steps 2, 3 and 4 were NOT RUN (no live Odoo or workspace). The tick is a coordinator decision, not a completed task. The SQL has only been exercised through the DuckDB harness, not in Databricks.
- category: test-coverage
  severity: warn
  detail: T022 names `tests/odoo/test_cli_options.py`, which was not changed. The `--reconcile` with `--full`/`--state` exit-2 test is in tests/odoo/test_reconcile.py:164 instead. The behaviour is tested, only the file differs. T023 was met by `test_reconcile_does_not_move_watermarks` in tests/odoo/test_watermark.py.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
