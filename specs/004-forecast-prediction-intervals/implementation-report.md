# Implementation report: F4 forecast prediction intervals

Branch `nsandrin-clean`, no commits. Environment: isolated Python 3.11.18 at `../work/f3-dev` (scikit-learn 1.6.1, NumPy 2.0.2, pandas 2.3.3, SciPy 1.17.1, ruff and sqlfluff from the same env). No package was installed. No Databricks, MLflow or Odoo service was contacted.

## Baseline (T001, unchanged tree, 2026-12-28)

| Command | Result | Time |
|---|---|---|
| `python -m pytest -q --durations=5 --cov` | 306 passed, coverage 100.00% (gate 80%, scope `odoo/odoo_client.py`, `odoo/odoo_extract.py`) | 24.25 s (pytest), 28.7 s wall |
| `python -m pytest tests/test_forecast.py -q --durations=5` | 22 passed | 0.08 s |
| `ruff check .` | All checks passed | <1 s |
| `sqlfluff lint src` | All Finished, no findings | 3.2 s wall |

Five slowest tests (baseline):

```
4.42s setup    tests/test_generator.py::test_runs_are_byte_identical
0.89s call     tests/pipeline/test_crm_deletes.py::test_a1_audit_stability
0.66s call     tests/pipeline/test_crm_deletes.py::test_f9_explicit_approval
0.43s call     tests/pipeline/test_crm_deletes.py::test_f6_late_snapshot_file_out_of_order
0.39s call     tests/pipeline/test_crm_deletes.py::test_f10_approval_bypasses_earlier_hold
```

SHA-256 of files that F4 must not change (taken before any F4 edit; `requirements-test.txt` already carried an uncommitted F3 edit):

```
ae7c5185bf098a834e50119495b250e367b791dcdee5251214f02b6c5bed9dff  pyproject.toml
98a098173c3486962d93829e1fee3553c5a1519336f344f10a938fe07e64f725  requirements-test.txt
36bf8565ff5a694980cb7485d6567f85f1529e456724d7dc8e8b0adddc3adcc5  requirements-lint.txt
a8b05284bc854aaec6a730778ad5fb9a86aae77d290b5e6eeec28eb2300aca18  .github/workflows/ci.yml
356f6d8d58d3994c5ea2d71a771793da6a34937ce9299f0da30be8050fd505fd  databricks.yml
```

## F4 status (T032)

**offline-verified, Databricks verification pending.** Open: V1–V8 (T033–T041), T042 (only if V1 misses), T043 (README coverage fill-in), T044 (final status), and the operator baseline T002. Evidence template with exact operator steps: [verification/databricks-run.md](./verification/databricks-run.md).

## Tasks done

31 of 44 ticked in tasks.md: T001, T003–T032. Not ticked (operator): T002, T033–T044.

| Task | Done | Evidence |
|---|---|---|
| T001 | Baseline above | commands run on the unchanged tree |
| T003 | `backtest_split`, `point_model` session fixtures in `tests/conftest.py`; existing fixtures untouched | suite passes |
| T004 | `test_point_model_unchanged` with literals from the unchanged library (sum 2932.9870478711055, min 0.01655502390454787, max 88.98936147219251, first 5 values) and the `DEFAULT_PARAMS` literal | 23 passed on the unchanged `src/forecast_lib.py` before T005 |
| T005 | `_build_pipeline(params)` shared by `train_model` | T004 still passes after the refactor |
| T006 | `QUANTILE_LOW`, `QUANTILE_HIGH`, `COVERAGE_TARGET`, `QUANTILE_PARAMS`; `DEFAULT_PARAMS` not edited | `test_quantile_constants` |
| T007–T012 | `quantile_models` fixture and US1 tests | failed with `AttributeError` before T013–T014 (7 failed, 5 errors), pass after |
| T013–T014 | `train_quantile_model`, `order_intervals` (NumPy `np.round`, floor, crossed count before rounding, clip) | 36 passed |
| T015 | `tests/test_forecast.py` 0.71 s on an idle machine (baseline 0.08 s): +0.6 s, under the 10 s budget, so no `max_iter` override was added | see Timings |
| T016–T018 | notebook sections 3, 4 and the intro | ruff clean; scratch smoke run below |
| T019 | `ruff check .`: All checks passed; no new per-file ignore (`pyproject.toml` hash unchanged) | |
| T020–T021 | `interval_coverage` and `coverage_warning` tests | 10 failed before T022–T023 |
| T022–T023 | `interval_coverage`, `coverage_warning` | 46 passed, T004 included |
| T024 | notebook section 2 | scratch smoke run below |
| T025 | ruff clean; forecast tests 46 passed | see Timings |
| T026–T027 | dataset 5 header, `Note:` and `units_p10`/`units_p90`; dataset 6 untouched | `sqlfluff lint src`: All Finished; DuckDB check below |
| T028 | Genie table row, forecast instruction block (keeps the `forecast_accuracy` sentence), tenth sample question | 10 sample questions counted |
| T029 | README: dashboard row, Genie paragraph (ten sample questions, low and high estimates), **Prediction intervals** with "Latest demo coverage: pending Databricks verification", **Registration choice** with the recovery note, MLflow paragraph; the existing uncommitted F2/F3 README edits are kept | `git diff README.md` |
| T030 | full offline checks | below |
| T031 | scenario → test map | below |
| T032 | status above | |

## Final offline checks (T030, 2026-12-28)

| Command | Result |
|---|---|
| `ruff check .` (also `--no-cache`) | All checks passed |
| `sqlfluff lint src` | All Finished, no findings |
| `python -m pytest -q --durations=5 --cov` | 330 passed (baseline 306; +24 test items from F4); coverage 100.00% on the unchanged gate scope (`odoo/odoo_client.py`, `odoo/odoo_extract.py`), gate 80% |
| `python -m pytest tests/test_forecast.py -q --durations=5` | 46 passed |

Unchanged by F4 (SHA-256 compared with the baseline list: all OK): `pyproject.toml`, `requirements-test.txt`, `requirements-lint.txt`, `.github/workflows/ci.yml`, `databricks.yml`.

### Timings

| Run | Baseline | After F4 |
|---|---|---|
| Whole suite (pytest time) | 24.25 s | 38.66 s and 38.82 s (two runs) |
| Whole suite without `tests/test_forecast.py` | about 24.2 s | 33.40 s |
| `tests/test_forecast.py` | 0.08 s | 0.68–0.71 s on an idle machine, 1.79–1.99 s during the final runs |

The machine was slower during the final runs than at baseline: the tests F4 does not touch went from about 24.2 s to 33.4 s (for example `test_runs_are_byte_identical` setup 4.42 s → 7.69 s). The F4 forecast tests add 0.6–1.9 s, within the 10 s budget (R8, SC-006), and the whole suite stays under the CI test step's 1-minute timeout.

Five slowest (final run):

```
7.69s setup    tests/test_generator.py::test_runs_are_byte_identical
1.48s call     tests/pipeline/test_crm_deletes.py::test_a1_audit_stability
1.10s call     tests/pipeline/test_crm_deletes.py::test_f9_explicit_approval
0.79s setup    tests/test_forecast.py::test_quantile_model_predicts_every_row[p10-0.1]
0.71s call     tests/pipeline/test_crm_deletes.py::test_f6_late_snapshot_file_out_of_order
```

## Scenario → test map (T031, quickstart §2)

| Spec item | Test in `tests/test_forecast.py` |
|---|---|
| FR-002, SC-003 | `test_point_model_unchanged` |
| FR-001, FR-003 | `test_quantile_model_predicts_every_row[p10-0.1]`, `[p90-0.9]`, `test_quantile_model_is_reproducible`, `test_quantile_model_rejects_invalid_level[0, 1, -0.1, 1.5]`, `test_quantile_constants` |
| US1-1, US1-2, FR-004, edges "crossing", "negative" | `test_order_intervals_fixes_crossings_and_negatives`, `test_order_intervals_rejects_unequal_lengths` |
| US1-4, FR-005, edge "rounding collapses" | `test_order_intervals_rounding_edges` |
| US1-5 | `test_order_intervals_keeps_point_forecast` (fixture predictions, exact equality with `np.round(point, 1)` and pandas `.round(1)`) |
| US2-3, FR-009, edge "zero-sales" | `test_interval_coverage_known_inputs`, `test_interval_coverage_zero_sales_and_shares`, `test_interval_coverage_rejects_bad_input` |
| US2-4, FR-012 | `test_coverage_warning_outside_band[0.74, 0.86, 0.714]`, `test_coverage_warning_inside_band[0.75, 0.8, 0.85]`, `test_coverage_warning_custom_target` |
| FR-013, FR-023 | all of the above run under plain pytest with no workspace, tracking server or registry |
| US1 independent test | `test_fixture_end_to_end_intervals` |

## Additional offline checks (scratch, outside the repository)

These used scripts under `../work/f4-smoke` and `../work/f4-gen`. Nothing in them is part of the repository or CI, and none of them replaces V1–V8.

1. **Notebook smoke run on the test fixtures.** `src/04_demand_forecast.py` was executed with stubbed `spark`, `dbutils` and `mlflow` that record every call (MAGIC lines dropped; on the fixtures only, `known.sample(1000)` was capped at the number of known rows). Result: runs `backtest` → `final` → reopen of the `final` run; three models logged as `model`, `model_p10`, `model_p90` and registered under the three names; version tags `model_set_run_id` and `model_role` set before the three alias moves; table columns in the contract order; 168 rows, 0 order violations, 0 NULLs, one run id, one version per column; every metric and param of contracts/mlflow-tracking.md logged; `coverage_in_target` tag set; table comment names the three columns, the warning about sums, the three versions and the run id.
2. **Point outputs unchanged (offline analogue of V4).** The same harness ran the HEAD version of the notebook (`git show HEAD:src/04_demand_forecast.py`, read only) and the F4 version. On the fixtures and on the generator output: `forecast_units` 0 differences (168 and 13,440 rows joined), `forecast_accuracy` identical, and `wape`, `bias`, `naive_wape`, `naive_bias`, `weekly_wape`, `promo_days_wape` and `promo_days_naive_wape` equal.
3. **Failure path (offline analogue of V8).** With the p90 registration made to raise, the run stopped with no version tags, no alias moves and no `gold_demand_forecast` write or comment (only `forecast_accuracy`, written by the backtest as before).
4. **Dataset 5 on DuckDB.** The dataset 5 query, with the table prefix and `INTERVAL 12 WEEKS` adapted for DuckDB, against the fixture sales and the smoke-run forecast: forecast rows satisfy `units_p10 <= units <= units_p90` with no NULL, actual rows have NULL bands and are equal to the same query without the band columns.
5. **Local dry run on generated data (indicative only, not V1).** `src/01_generate_data.py ./raw` (default seed) produced 335,520 rows. The three `silver_sales` expectations dropped 335, and the notebook ran in the harness in 64 s. The point metrics were close to the README backtest table: wape 0.339 (README 0.339), naive_wape 0.389 (0.389), promo_days_wape 0.340 (0.345), weekly_wape 0.146 (0.144) and bias −1.5% (−2.1%). So the local data is close to, but not the same as, the workspace data. Interval results on this local data: `interval_coverage` 0.792, share below 0.097, share above 0.111, promo-day coverage 0.799, 0 crossed rows, Spearman width vs WAPE 0.439, top/bottom decile width ratio 1.24, 13,440 forecast rows with 0 order violations. These numbers come from a local run, not from Databricks, so they are **not** used for SC-001, V1, V3 or the README. They only suggest that the R12 tuning path is unlikely to be needed.
6. **R12 trial code.** The inner-split trial in verification/databricks-run.md was run on the fixtures to check that it executes (12 settings, table printed). The fixture values mean nothing statistically.

## Review warnings: how each was handled

| Warning | Handling |
|---|---|
| plan-review 1 (characterisation test before the change, no commit) | T004 written and passing on the unchanged library first; no commit |
| plan-review 2 (NumPy rounding) | `order_intervals` uses `np.round` on float arrays; `test_order_intervals_keeps_point_forecast` compares exactly against `np.round(point, 1)` and pandas `.round(1)` on fixture predictions; scratch run 2 shows 0 differences on 13,440 rows |
| plan-review 3 (R11 is width vs error) | notebook comment and print label "relative width vs backtest error (WAPE) … a proxy for error, not demand variability"; README wording; V3 template wording |
| plan-review 4 (interrupted alias moves) | markdown recovery note in notebook section 3; README Registration choice; V8 template includes the recovery check |
| plan-review 5 (SC-001 only on Databricks) | status kept "offline-verified, Databricks verification pending"; V1–V8, T042, T043 left to the operator with a template |
| tasks-review 1 (metrics on ordered and rounded values) | the backtest computes coverage, shares, promo coverage, crossed rows, the warning input and the R11 width from the `order_intervals` output only; `test["forecast"]` stays raw for the existing metrics |
| tasks-review 2 (section order note) | notebook sections were edited in one pass; the sections are independent cells and file order is kept; tasks.md was not reworded (not an implementation change) |
| tasks-review 3 (data fingerprint for V4) | the verification template records a fingerprint at T002 and requires the same fingerprint before the post-change run, and warns against deploying the uncommitted F3 changes or re-running the generator or pipeline in between |
| tasks-review 4 (where the R12 trial runs) | exact trial code is in the verification template (scratch cell after section 1), checked to run on the fixtures |
| tasks-review 5 (crossed-row metrics after the run closes) | the `final` run is reopened by id (`mlflow.start_run(run_id=run_id)`) in section 4; section boundaries unchanged |
| specify-review 2 (widget description has no file) | dataset 5 header carries the `Note:` to paste; the widget itself is a manual V5 step |
| specify-review 3 (US1-3 not a unit test) | logged as informational metrics, checked by hand in V3 |

## Files changed by F4

- `src/forecast_lib.py`: builder, constants, `train_quantile_model`, `order_intervals`, `interval_coverage`, `coverage_warning`
- `src/04_demand_forecast.py`: intro, imports, backtest intervals, three-model final run and registry, scoring and table
- `src/03_dashboard_queries.sql`: dataset 5 only
- `genie/genie_space_setup.md`
- `README.md`: additions only, existing uncommitted edits kept
- `tests/conftest.py`, `tests/test_forecast.py`: additions only
- `specs/004-forecast-prediction-intervals/tasks.md`: checkboxes only
- `specs/004-forecast-prediction-intervals/implementation-report.md`, `verification/databricks-run.md`: new

No F1, F2 or F3 file, review file, prior spec, shared setting or CI file was edited. Line endings of each edited file were kept (CRLF for `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql` and `genie/genie_space_setup.md`; LF for the others).

## Pending operator steps

1. T002: baseline run, metrics, fingerprint and `gold_demand_forecast_f4_baseline` (template section "Baseline").
2. Deploy the F4 files; re-check the fingerprint; run `src/04_demand_forecast.py`.
3. T033–T041: V1–V8 per the template; T042 only if V1 is outside 0.75–0.85.
4. T043: replace "Latest demo coverage: pending Databricks verification" in README with the measured V1 values and add the Databricks run to "Tested so far".
5. T044: set the F4 status here to "done" only when V1–V7 are PASS and T043 is done.
