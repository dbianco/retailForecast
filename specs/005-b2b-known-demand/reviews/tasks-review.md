# Review — tasks — 2026-12-21

verdict: PASS

## Summary
tasks.md covers every F5 scope item and acceptance criterion and follows the plan, research and data-model decisions, with only warn-level inconsistencies (test paths, known-units table scope, SQL-versus-notebook ownership of two quality reasons).

## Findings
- category: coverage
  severity: warn
  detail: docs/plan.md F5 scope says "New feature `b2b_known_units` per store, category and day in `forecast_lib.py`" and "Backtest comparing the forecast with and without the B2B feature". Tasks T013/T023/T035 implement an additive data product (`b2b_daily_units`, `gold_b2b_known_units`) and not a model feature. This is a deliberate, documented decision (plan Design Decision 3, research R3), so it is not a contradiction. The PR description should state the deviation from the F5 wording; T018 and T036 cover it only in the README.

- category: coherence
  severity: warn
  detail: T010 and T031 put SQL harness tests in `tests/sql/`, which does not exist. The repo keeps SQL tests flat (`tests/test_deletes_sql.py`, `tests/test_sql_harness.py`, helper `tests/sql_harness.py`). plan.md "Project Structure" also lists `tests/sql/`. Either create the directory deliberately (and check that pytest discovery and `--cov` config still pick it up) or use `tests/test_b2b_contracts_sql.py`.

- category: coherence
  severity: warn
  detail: T035 "extend `gold_b2b_known_units` to the 28 backtest days" follows plan Design Decision 9. But data-model.md says the table's "production slice covers only days with units > 0 inside the 28-day forecast window", and contracts/forecast-table.md guarantees that per-product `b2b_units` sum to `gold_b2b_known_units.b2b_units`. Backtest-cutoff rows in the same table would mix two slices (different `closed_date` filters). Decide in T023/T035 whether backtest rows go in a separate table or carry a slice marker. Also, data-model.md lists no `run_id` column on `gold_b2b_known_units`, while the contract and T023 do. Treat the contract as authoritative.

- category: coherence
  severity: warn
  detail: T031 tests, in the SQL harness, that a contract without a category "shows under `no_category`" and one without a start date "is counted under `start_date_fallback`". Per data-model.md and research R8, `gold_b2b_quality` and `start_date_fallback` are written by the notebook (T017/T024), not by the view. The harness can verify only the view's `unusable_reason` and `start_date_source = 'close_date'`. Split the assertion: view-level in SQL, count-level in the pytest for the T017 helper.

- category: gaps
  severity: warn
  detail: T004 requires a contract whose start date falls "inside the 28-day forecast window", and quickstart step 3 depends on it, but nothing states which dates apply. The sample sales data ends on a fixed date, so the window is fixed. Add the window dates, or derive them from the data's last day, to T004/T011 so the checks are reproducible and T028's fixture can mirror them.

- category: gaps
  severity: warn
  detail: T012, T014 and T016 are marked [P] but write to the same file, `tests/test_b2b_units.py`, and T019/T021/T028 do too, which contradicts the "[P] = different files" definition in the Format section. The Parallel examples already say "write them together". Drop [P] on them, or split the files.

- category: gaps
  severity: warn
  detail: T041 runs quickstart steps 1, 2 and 4 "locally where possible". Step 2 reads `gold_b2b_contracts` and `gold_b2b_known_units`, and step 4 reads the MLflow run `backtest`; both need the pipeline and notebook, which have not run in a workspace (CLAUDE.md). Say which of those steps can be run against DuckDB or a pandas fixture, so the task is not vacuous.

## Checklist
- Coverage of F5 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
