# Implement review — claude — 2026-12-21

verdict: PASS

## Summary
Reviewed branch feature/F5-b2b-known-demand (17 tracked files modified plus 5 new test files, all still uncommitted, so the diff was read with `git diff HEAD`): the implementation matches tasks.md and the forecast-table contract, with 263 tests passing and 95% coverage on `odoo/`, and only warn-level findings.

## Findings
- category: drift
  severity: warn
  detail: T010 and T031 say the SQL tests go in `tests/sql/`, but that directory does not exist. The tests are in `tests/test_b2b_contracts_sql.py` (they cover every `unusable_reason`, the close-date fallback, and the category-from-tag rule). Behaviour is covered; only the path in tasks.md is stale.
- category: test-coverage
  severity: warn
  detail: The notebook wiring for T023, T024, T025 and T035 has no test: the `gold_b2b_known_units` and `gold_b2b_quality` writes (src/04_demand_forecast.py:263-282), the `mergeSchema` append to the history table (:287) and the backtest guard assert (:144). The library functions behind them are well tested, and T041 says plainly that the notebook has not run in a workspace. The first real check is quickstart step 3.
- category: correctness
  severity: warn
  detail: src/04_demand_forecast.py:263 concatenates the backtest-cutoff slice and the live slice into one `gold_b2b_known_units` table with no column that tells them apart. Anyone summing the table per store and category gets both slices, while contracts/forecast-table.md describes the table as the forecast-day figure that product rows must add up to. The two slices cover disjoint days, so nothing is double counted today. Consider a `slice` or `is_backtest` column, or a README note.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
