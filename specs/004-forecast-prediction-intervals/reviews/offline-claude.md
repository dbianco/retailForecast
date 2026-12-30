# Offline review (preliminary) — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
Reviewed the uncommitted F4 changes on branch `nsandrin-clean` (`git diff HEAD`) in 7 files: `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md`, `README.md` (F4 parts), `tests/conftest.py` and `tests/test_forecast.py`, plus the F4 `tasks.md`, `implementation-report.md` and `verification/databricks-run.md`. The offline work matches the 31 ticked tasks and the four contracts. I found no blocking issues and 3 warnings. The Databricks checks are still open.

Offline checks I re-ran with `../work/f3-dev/Scripts/python.exe`:
- `-m pytest -q`: 330 passed (36.2 s)
- `-m pytest tests/test_forecast.py -q`: 46 passed
- `-m ruff check --no-cache src tests`: all checks passed
- `-m sqlfluff lint src/03_dashboard_queries.sql`: no findings
- `git diff HEAD` shows no change to `pyproject.toml`, `.github/`, `databricks.yml` or `requirements-lint.txt`

## Findings
- category: correctness
  severity: warn
  detail: `src/04_demand_forecast.py:201` moves the three `champion` aliases. Then `src/04_demand_forecast.py:215` reopens the `final` MLflow run to log the crossed-row metrics, and only after that does `src/04_demand_forecast.py:230` write the table. This puts a new MLflow call, which can fail, between the alias moves and the table write. If it fails, all three aliases point to the new set while `gold_demand_forecast` still holds the old `model_set_run_id`. The three tags are equal to each other, so the consumer check (all three tags equal, `src/04_demand_forecast.py:164`) does not catch this. The recovery note at `src/04_demand_forecast.py:164` only covers a stop between two alias moves. The contract order (aliases, then table) is followed (gold-demand-forecast.md Guarantees; T016, T017). Possible fixes: log the scoring counts before the aliases move (scoring needs only the in-memory models), or extend the recovery note to say "compare the tags with the table's `model_set_run_id`, not only with each other". V8 (T040) does not exercise this path.
- category: test-coverage
  severity: warn
  detail: The `test_point_model_unchanged` literals (`tests/test_forecast.py:134`) were captured on Windows (`../work/f3-dev`) and are compared with `rel=1e-9`. CI runs on Linux (`.github/workflows/ci.yml`, Python 3.11). The library versions are pinned (`requirements-test.txt`: scikit-learn 1.6.1, NumPy 2.0.2, pandas 2.3.3), so the risk is low. But HistGradientBoosting with Poisson loss calls platform libm `exp` and uses OpenMP reductions, and the literals have not been confirmed on a CI run. If CI fails on the first push, check for a platform difference before assuming the point model regressed (T004, R8).
- category: test-coverage
  severity: warn
  detail: T021 asks for warning text "containing … the 75–85% band". `tests/test_forecast.py:296` only checks `"75" in text and "85%" in text`. That also passes for text that misstates the band, for example "75.0% … 85%". The implementation at `src/forecast_lib.py` (`coverage_warning`) produces "75–85% target", which is correct. Asserting `"75\u201385%" in text` would pin the contract wording (contracts/forecast-lib.md `coverage_warning`).

## Notes (checked, no finding)
- `order_intervals` follows R2 and R3: floor at 0, crossed count on the floored values before the clip, clip, then `np.round`. With a Series `point`, the returned index is the point index. Unequal lengths raise `ValueError`. In the notebook, `bands` is aligned to `test.index` and `future.index` because a Series is passed as `point`.
- In the backtest, `test["forecast"]` stays raw. The existing metrics and `accuracy_table` are unchanged (SC-003). The interval metrics use the ordered, rounded values (tasks-review 1).
- `promo_days_interval_coverage` falls back to NaN when there are no promotion rows. `interval_width_ratio_top_vs_bottom_decile` falls back to NaN when the bottom width is 0. The Spearman/decile code drops inf/NaN ratios. Both metrics are informational only.
- Dataset 5: the actual branch gets `CAST(NULL AS DOUBLE)` columns and keeps its filter and `ORDER BY`. Dataset 6 is untouched. The header matches contracts/consumers.md word for word.
- Genie: the table row, the instruction block (which keeps the `forecast_accuracy` sentence) and the tenth sample question match the contract (10 sample questions counted).
- README: dashboard row, "ten sample questions", the **Prediction intervals** paragraph with the T043 placeholder `Latest demo coverage: pending Databricks verification.` (README.md:199), **Registration choice**, and the MLflow paragraph. The F2/F3 edits already in the file are kept.
- MLflow: the param keys in `INTERVAL_PARAMS` are prefixed, so they do not clash with the `DEFAULT_PARAMS` keys in either run. The three models use one sample and their own signatures, with `cloudpickle` as before. Version tags are set before the aliases move.
- Security: no secrets, tokens or credentials appear in the new code, logs or table comment. The table comment contains model names, versions and the run id, which are not sensitive and contain no `'` that would break the SQL literal.

## Checklist
- Tasks completed match tasks.md ticks: PASS (T001, T003–T032 are ticked and present in code or report; T002, T033–T044 are unticked and are operator or live-dependent)
- Contracts honoured (CLI, events, data): PASS (offline; the table, registry and Genie behaviour are confirmed only by V2, V6 and V7)
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS (the scenario → test map in implementation-report.md matches `tests/test_forecast.py`)

## Pending work
- T002 [Operator]: Databricks baseline run on the unchanged notebook: metrics, data fingerprint, dataset 5/6 output and `gold_demand_forecast_f4_baseline`. This must be done before any F4 code is deployed, and the uncommitted F3 files must not be deployed in between.
- T033 V1: backtest `interval_coverage` in 0.75–0.85 (SC-001), shares, promo coverage, crossed rows, params and the `coverage_in_target` tag.
- T034 V2: table invariants (13,440 rows, 0 order violations, 0 NULLs, one run id and one version per model).
- T035 V4: point metrics and `forecast_units` equal to the baseline, then drop the baseline table.
- T036 V3: Spearman of width vs WAPE > 0 and top/bottom decile ratio > 1 (proxy).
- T037 V5: dataset 5 band (shaded band or two lines), widget note, dataset 6 still returns 20 rows.
- T038 V6: three registered models with `@champion`, equal `model_set_run_id` tags, `model_role` tags, and the point model loads.
- T039 V7: the Genie space is updated; the new question uses p10/p90 and the "about 8 in 10" wording, and the nine existing questions still work.
- T040 V8 (optional): failure path and alias recovery in a scratch schema. Consider also covering the failure point after the alias moves (warning 1).
- T041: V1–V8 PASS/FAIL summary in `verification/databricks-run.md`.
- T042: only if V1 misses the band: the R12 inner-split tuning of `QUANTILE_PARAMS`.
- T043: replace the README placeholder (README.md:199) with the measured V1 values and add the Databricks run to "Tested so far" (README.md:256).
- T044: set the final F4 status in `implementation-report.md`.
- Not yet observed: a CI run on Linux for the characterisation literals (warning 2). After that, the official `implement-review-*.md` reviews.
