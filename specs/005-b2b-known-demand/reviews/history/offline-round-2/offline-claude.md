# Implement review (offline, preliminary, round 2) — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
This round-2 review covers the uncommitted F5 working-tree changes on `nsandrin-clean` after repair round 1. The files are `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md`, `odoo/seed_odoo_crm.py`, `tests/test_b2b.py`, `tests/odoo/test_seed_b2b.py`, the new `tests/notebook_harness.py` and `tests/test_notebook_b2b.py`, tasks.md, implementation-report.md, verification/* and the repair-round contract notes. All seven round-1 findings (two blocking, five warn, from claude and codex) are fixed and covered by tests. The rebuilt `src/forecast_lib.py` keeps every F4 constant, signature and rule from specs/004 contracts/forecast-lib.md. No ticked task depends on a G0, G1 or G2 outcome, and no live result is invented. One warn finding remains and there are no blocking findings. Offline checks pass: ruff clean, sqlfluff clean, and 412 tests passed with 100% coverage on the gate scope.

## Findings
- category: test-coverage
  severity: warn
  detail: FR-016 says the run must stop before overwriting the forecast table if B2B computation fails. `tests/test_notebook_b2b.py` (`test_b2b_failure_stops_before_any_run_registration_or_write`) covers this only for the forecast-window step (`src/04_demand_forecast.py:134-140`), by making `prepare_contracts`, `b2b_known_units` or `category_prices` raise on their first call. The second B2B step inside the `backtest` run (`src/04_demand_forecast.py:214-222`: `category_prices`, `prepare_contracts` with a cutoff, `b2b_known_units`, `b2b_backtest_comparison`) is never made to fail. No test checks that a failure there stops the run before the `forecast_accuracy` write (`:245-247`), the registration (`:263-299`) and the `gold_demand_forecast` write (`:330-334`). The code order is correct by inspection, so FR-016 holds. But a later edit that moved the comparison after the `forecast_accuracy` write, or wrapped it in a try/except, would not be caught. One more parametrized case would close the gap: fail `b2b_backtest_comparison`, then assert that no `model` or `table` event happened and that the `backtest` run was opened. Tasks: T038 and T021.

## Round-1 findings: verification
| Round-1 finding | Status in round 2 | Evidence |
|---|---|---|
| codex blocking: a missing `closed_date` bypasses the backtest cutoff (T018/T038) | Fixed | `src/forecast_lib.py:319-322`: with a cutoff, `closed_date.isna() \| closed_date > cutoff` counts as `after_cutoff`. With no cutoff the production rule is unchanged (`pd.Series(False)`). Tests in `tests/test_b2b.py` cover None, NaN and NaT and a mix with dated contracts. `tests/test_notebook_b2b.py::test_full_run_backtest_metrics_params_and_tag` asserts backtest `after_cutoff == 2`, with contract 3 undated. contracts/forecast-lib.md:24 has the note. |
| claude blocking: the notebook reads CRM columns that do not exist before T032; datasets 5/6 need `demand_type` | Fixed | `src/04_demand_forecast.py:78-90` checks `spark.catalog.tableExists` and `b2b_missing_columns(...)` before the `select`. When anything is missing, the run prints and warns the reason and uses `no_opportunities()`. `:223-224` and `:285-286` tag both runs with `b2b_skipped_reason`. Retail rows still carry `demand_type` (`:318`), so datasets 5 and 6 run on every post-F5 table. `tests/test_notebook_b2b.py` runs the real notebook source with a pre-T032 table, a missing table and a single missing column. Skipped-run retail values, `forecast_accuracy` and every non-`b2b_` metric equal the full run's. The deploy order is stated in `src/03_dashboard_queries.sql` (dataset 5/6 headers) and contracts/consumers.md:22. This also unblocks the F4 operator checks and the F5 T006 baseline from the shared tree. |
| claude warn: T021/T038 vs the G1 fallback | Fixed | The implementation-report.md "G1-dependent design" paragraph now says that the notebook read and `B2B_OPPORTUNITY_COLUMNS` may need rework under the R4 fallback. The round-1 self-contradiction ("library and notebook need no change in either case") is gone. |
| claude warn: notebook behaviour tested only in an out-of-repo harness | Fixed | `tests/notebook_harness.py` executes `src/04_demand_forecast.py` verbatim. It drops only `# MAGIC` lines and adapts the 1,000-row signature sample to the fixture size, with an assert that the sample text is unchanged. `tests/test_notebook_b2b.py` (14 tests) covers column order, the single write after the aliases, NaN `discount_pct` → NULL (`withColumn`), the `b2b_*` params, metrics and tag, and datasets 5/6 on DuckDB. |
| codex warn: T045/T057 ticked before their dependencies | Fixed | Both are `[ ]` in tasks.md. 27 tasks are ticked now. The task brief's "29/57" is the round-1 count. |
| codex warn: the T005 fingerprint checks only the first tag id | Fixed | `tests/odoo/test_seed_b2b.py::test_seed_sequence_unchanged` compares the full `tag_ids` command list of the first 20 leads and checks that every lead has one `[6, 0, [tag]]` command. |
| codex warn: a corrected xpath is not applied on a re-run | Fixed | `odoo/seed_odoo_crm.py:109-113` reads the installed view's `arch` and writes `B2B_VIEW_ARCH` when it differs (ignoring whitespace). Two new tests cover the update case and the no-op case. contracts/odoo.md and verification/odoo-run.md describe it. Live behaviour on Odoo 19 is still part of V-O1 (operator). |

## Rebuilt `src/forecast_lib.py` vs F4 (truncation incident)
- I compared `git diff HEAD -- src/forecast_lib.py` (292 insertions, 7 deletions) with specs/004 contracts/forecast-lib.md. The constants `QUANTILE_LOW = 0.1`, `QUANTILE_HIGH = 0.9`, `COVERAGE_TARGET = (0.75, 0.85)` and `QUANTILE_PARAMS = {**DEFAULT_PARAMS, "loss": "quantile"}` (no `quantile` key) are present. `DEFAULT_PARAMS` is identical to `HEAD`. `train_model` keeps its signature and calls the shared `_build_pipeline({**DEFAULT_PARAMS, **params})`. `train_quantile_model` rejects anything outside 0 < q < 1 and uses `{**QUANTILE_PARAMS, **params, "quantile": quantile}`. `order_intervals` floors at 0, clips, then applies `np.round`, counts crossed rows before rounding, raises on unequal lengths and keeps the Series index. `interval_coverage` uses inclusive bounds, raises on empty or unequal input and returns three shares. `coverage_warning` returns `None` inside the inclusive band and otherwise "Interval coverage x.x% is outside the 75–85% target" (en dash, as noted in the F4 offline review).
- The F1 part (lines 1–87 and 176–216: `HORIZON`, `LAGS`, `HOLIDAYS`, `FEATURES`, `build_panel`, `add_features`, `model_input`, `seasonal_naive`, `wape`, `bias`, `split_backtest`, `accuracy_table`) has no diff against `HEAD`.
- The F5 tail differs from the rebuild capture `../work/f5-recovered-forecast_lib.py` only by the three repair-round additions (`B2B_OPPORTUNITY_COLUMNS`, `b2b_missing_columns` with `no_opportunities`, and the missing-close-date rule).
- The F4 characterisation test (`test_point_model_unchanged`, which pins the point-model literals), the F4 constant asserts (`tests/test_forecast.py:171-174`) and every F4 interval test pass unchanged. `tests/test_forecast.py` and `tests/conftest.py` are not modified by F5.
- Observation, not a finding: the working copies of `src/forecast_lib.py` and `src/04_demand_forecast.py` now use LF line endings. F4's implementation-report says CRLF was kept for these files. `core.autocrlf=true` normalizes on commit, and `git diff HEAD --ignore-cr-at-eol --stat` gives the same stat, so the committed content is unaffected.

## Checklist
- Tasks completed match tasks.md ticks: PASS (27 ticked: T002–T005, T007, T008, T010–T022, T035–T038, T040–T043; none depends on a G0/G1/G2 outcome; T021/T038's live read depends on T032 and is guarded)
- Contracts honoured (CLI, events, data): PASS (F5 forecast-lib, gold-demand-forecast, mlflow-tracking, consumers and the seed part of odoo.md, including the repair-round notes; F4 forecast-lib unchanged)
- No secret leakage in code or logs: PASS (`--fields-only` prints field and view ids, `odoo.url` and `odoo.db` only; the skip reason names table and columns only; no opportunity id or customer field reaches a table, param or tag; the harness uses `offline@example.invalid`; verification templates keep credentials in the shell)
- Blocking tasks have corresponding tests: PASS (library, seed and notebook tasks are covered in-repo; one FR-016 coverage gap is listed as a warn)

## Checks run (offline, ../work/f3-dev/Scripts/python.exe; output kept in ../work/f5-review-r2-checks.txt)
- `ruff check .`: All checks passed!
- `sqlfluff lint src`: All Finished! (no findings)
- `pytest -q --cov --durations=5`: 412 passed in 50.08 s; coverage 100.00% (577 statements, gate scope `odoo/odoo_client.py`, `odoo/odoo_extract.py`). Slowest: the 7.32 s setup of `test_runs_are_byte_identical`, then the 4.53 s and 3.76 s setups of the two notebook-run fixtures.

## Other observations (no finding)
- FR-016 order: the forecast-window B2B step (`src/04_demand_forecast.py:134-140`) runs before any MLflow run. The backtest B2B step runs before the `forecast_accuracy` write, the registration and the forecast write. The forecast table is written once, after the aliases (`:330`).
- SC-007: the F5 tests take about 8 s, over the ~5 s guideline in the plan, because the two notebook fixtures each train six models. The spec's SC-007 criterion (within F1's 5-minute CI budget) holds at 50 s for the full suite. The report records this.
- The table comment (`:336-344`) describes B2B rows even when the step was skipped. This is accurate as a schema description and harmless.
- No live result is invented. Every result row in verification/odoo-run.md and verification/databricks-run.md reads "pending operator". The smoke and harness numbers in the report are labelled as fixture numbers.

## Pending work
- G0 (T001): F3 is not committed or merged (commits are reserved for the operator). No F3 baseline SHA or frozen-fixture hash is recorded. This blocks T026–T029, T031–T034 and T046, and the README tasks T023, T034, T039, T044 and T055.
- G1 (T009, operator): the V-O1 spike on a local Odoo 19 has not run. The view xpath `//sheet/group[1]` `before` and the arch-update path are unverified live. This blocks T024, T025, T030–T033 and the deployed US2 columns that the notebook's live B2B read needs. Under the R4 fallback, T021/T038's read and `B2B_OPPORTUNITY_COLUMNS` need rework (coordinator decision).
- G2 (T003): all four clarify defaults (R1, R9, R3, R2) are recorded as `open`. A reversal applies the rework scope in plan.md.
- Deviation D1 (the `with_contracts` group definition) is open for operator confirmation.
- US2 offline tasks not written: T024, T025, T026–T028, T029, T030, T031, T032 and T033.
- README: T023, T034, T039, T044 and T055 (T055 also needs T050).
- Scope check: T046. Final re-runs: T045 (offline checks after all stories) and T057 (final status).
- Operator Databricks: T006 (baseline; the guard now makes a pre-T032 run possible), T050 (V-F1/V-F2), T051 (V-F3), T052 (V-F4), T054 (V-C1; save the dataset 6 rows at T006), T056 (V-D1).
- Operator Odoo: T047 (V-O1 final and V-O2), T048 (V-O3), T049 (V-O4), T053 (V-O5).
- Optional: add the backtest-step FR-016 test case from the warn finding.
- `.specify/memory/constitution.md` is still an unapproved template. The plan's Constitution Check must be re-run once a constitution is ratified.
