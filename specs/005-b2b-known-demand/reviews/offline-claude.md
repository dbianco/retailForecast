# Implement review (offline, preliminary, round 3) — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
This round-3 review covers the uncommitted F5 working-tree changes on `nsandrin-clean` after repair round 2 (the final round). The files are `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md`, `odoo/seed_odoo_crm.py`, `tests/test_b2b.py`, `tests/odoo/test_seed_b2b.py`, `tests/notebook_harness.py`, `tests/test_notebook_b2b.py`, tasks.md, implementation-report.md, verification/* and the contract notes. All four round-2 findings (codex: 1 blocking, 2 warn; claude: 1 warn) are fixed and covered by tests, and I found no regression from the repair. `src/forecast_lib.py` still holds every F4 constant, signature and rule from specs/004 contracts/forecast-lib.md. The only change since round 2 is the appended `validate_b2b_rows`. No ticked task depends on a G0, G1 or G2 outcome, and no live result is invented. There are no blocking and no warn findings. Offline checks pass: ruff clean, sqlfluff clean, and 433 tests passed with 100% coverage on the gate scope.

## Findings
None. (The Findings section is kept so that the zero count is explicit. Observations are listed further down.)

## Round-2 findings: verification
| Round-2 finding | Status in round 3 | Evidence |
|---|---|---|
| codex blocking: a `b2b_forecast_rows` failure after the aliases move leaves the new aliases with the old table (T021/T022) | Fixed | `src/04_demand_forecast.py:147-148` builds the B2B rows with `FORECAST_DATA_COLUMNS` and no run values, then calls `validate_b2b_rows`. Both run in section 1, before the `backtest` run starts at `:158`. After the aliases move (`:304-306`), section 4 only adds `run_values` to `retail` and `b2b_rows` (`:325-333`), concatenates them and writes once (`:334-341`). `tests/test_notebook_b2b.py:131-139` parametrizes `b2b_forecast_rows` and `validate_b2b_rows` and asserts `rec.events == []` and `rec.tables == {}`. `b2b_forecast_rows` is now called only once in the notebook, so the first-call failure targets the right site. contracts/gold-demand-forecast.md guarantee 3 and contracts/mlflow-tracking.md:38 state the new order. |
| codex warn: the harness discards the `discount_pct` expression (T022) | Fixed | `tests/notebook_harness.py:130-173` evaluates `col`, `lit`, `isnan` and `when(...).otherwise(...)` on the frame: NULL is `None` and NaN stays NaN. `withColumn` (`:233-238`) writes the evaluated result and records the before and after values. `tests/test_notebook_b2b.py:116-128` asserts that B2B values become `None`, that retail values stay equal non-NaN floats, and that the written column is the expression output. An identity expression would leave NaN, and `all(v is None ...)` would fail. The stated limit (the fixture has only 0.0 retail discounts, and Spark/Arrow NULL handling is checked live in V-F2) is accurate. |
| codex warn: the `after_cutoff` metric description (T018/T038) | Fixed | contracts/mlflow-tracking.md:26 now says "won after the cutoff, or with no close date". This matches `src/forecast_lib.py` `prepare_contracts` (`closed_date.isna() \| closed_date > cutoff` only when a cutoff is passed). |
| claude warn: FR-016 not tested for the backtest-run B2B step (T021/T038) | Fixed | `tests/test_notebook_b2b.py:142-152` fails `b2b_backtest_comparison` and the second calls of `category_prices`, `prepare_contracts` and `b2b_known_units` (harness `name#n`, `tests/notebook_harness.py:184-193`). Each test asserts that the events are only `[("run", "backtest")]` and that no table was written. That excludes `forecast_accuracy`, registration, version tags, aliases and `gold_demand_forecast`. The call counting is correct: the forecast-window step makes the first call of each function (`src/04_demand_forecast.py:139-141`) and the backtest step makes the second (`:222-224`). |

All round-1 findings stay fixed. The checks are the undated-contract cutoff rule, the CRM column guard with `b2b_skipped_reason`, the deploy-order headers on datasets 5/6, the open T045/T057, the full `tag_ids` fingerprint, the view-arch update and the in-repo notebook harness. The round-1 and round-2 tests for each of them still pass.

## `src/forecast_lib.py` integrity (truncation incident and round-2 append)
- `git diff HEAD --numstat -- src/forecast_lib.py` gives 324 insertions and 7 deletions. The file has 464 lines. Round 2 recorded 292/7 before the append, and `validate_b2b_rows` accounts for the +32. The 7 deleted lines are the old `train_model` body, which moved into the shared `_build_pipeline`.
- I checked the F4 rules against specs/004 contracts/forecast-lib.md:
  - Constants: `QUANTILE_LOW = 0.1`, `QUANTILE_HIGH = 0.9`, `COVERAGE_TARGET = (0.75, 0.85)`, and `QUANTILE_PARAMS = {**DEFAULT_PARAMS, "loss": "quantile"}` with no `quantile` key. `DEFAULT_PARAMS` matches `HEAD`.
  - `train_model` keeps its signature and uses `_build_pipeline({**DEFAULT_PARAMS, **params})`.
  - `train_quantile_model` rejects any quantile outside the open interval (0, 1) and merges `quantile` last.
  - `order_intervals`: floor at 0, count crossed rows before clipping, clip, then `np.round`. It raises on unequal lengths and keeps the point Series index.
  - `interval_coverage`: inclusive bounds; raises on empty or unequal input; returns three shares.
  - `coverage_warning`: returns `None` inside the inclusive band, otherwise the sentence with an en dash.
- The F1 code (`HORIZON` … `accuracy_table`) has no diff hunk against `HEAD`. F5 code is appended only after `accuracy_table`. `FEATURES`, `NUMERIC`, `CATEGORICAL` and the `train_*` functions are untouched, and `tests/test_b2b.py:85-86` pins them.
- `validate_b2b_rows` matches contracts/forecast-lib.md §`validate_b2b_rows`. It checks the column list and order, `demand_type`, NULL `product_id`/`discount_pct`, non-null keys and region, finite units > 0, p10 = p90 = units when those columns are present, and the (sale_date, store_id, category) grain. An empty frame is accepted. Since p10 = p90 = units > 0, F4 guarantee 1 (0 ≤ p10 ≤ units ≤ p90, no NULL) holds for every B2B row.
- `tests/test_forecast.py` and `tests/conftest.py` are F4-only changes; F5 did not edit them (their timestamps predate the F5 edits). The F4 constant asserts (`tests/test_forecast.py:171-174`), the point-model characterisation test and every interval test pass unchanged.

## Checklist
- Tasks completed match tasks.md ticks: PASS. 27 tasks are ticked: T002–T005, T007, T008, T010–T022, T035–T038 and T040–T043. The brief's "29/57" is the pre-repair-round-1 count: T045 and T057 were unticked in round 1. None of the ticked tasks depends on a G0, G1 or G2 outcome. The live read in T021/T038 depends on T032 and is guarded.
- Contracts honoured (CLI, events, data): PASS. Covers F5 forecast-lib (including `validate_b2b_rows`), gold-demand-forecast (column order with `demand_type` after `region`, the single write, guarantees 1–9 offline), mlflow-tracking, consumers and the seed part of odoo.md. The F4 contracts are unchanged.
- No secret leakage in code or logs: PASS. `--fields-only` prints only field and view ids, `odoo.url` and `odoo.db`. The skip reason names only the table and columns. No opportunity id or customer field reaches a table, param or tag (`b2b_forecast_rows` selects only sale_date, store_id, category and units). The harness user is `offline@example.invalid`, and the verification templates keep credentials in the shell.
- Blocking tasks have corresponding tests: PASS. The library, seed and notebook tasks (T005, T007, T008, T010–T022, T035–T038, T041–T043) are covered in the repo. Both FR-016 steps are now covered.

## Checks run (offline, ../work/f3-dev/Scripts/python.exe; output in ../work/f5-review-r3-checks.txt)
- `ruff check .`: All checks passed!
- `sqlfluff lint src`: All Finished! (no findings)
- `pytest -q --cov --durations=5`: 433 passed in 62.87 s, coverage 100.00% (577 statements; gate scope `odoo/odoo_client.py`, `odoo/odoo_extract.py`). The slowest are the 8.22 s setup of `test_runs_are_byte_identical`, then the 4.37 s and 3.72 s setups of the two notebook-run fixtures. The count matches the report's 433.

## Other observations (no finding)
- After the aliases move, the B2B-specific work is limited to scalar column assignment and `pd.concat`. An empty `b2b_rows` writes `retail` alone (`src/04_demand_forecast.py:334`). Only a failure of the Spark write itself remains, and that is the documented F4 recovery-note case.
- The harness emulates Spark's `isnan`/`when` on pandas. In real Spark with Arrow, a pandas NaN may already arrive as NULL; either way the written value is NULL. V-F2 is the live check, as the report says.
- SC-007: the F5 tests now take about 13.5 s, against a guideline of about 5 s in the plan. The cause is the notebook fixtures and the backtest-failure cases, which train models. The spec's criterion is F1's 5-minute CI budget, and the full suite meets it at about 63 s. The report records this.
- Line endings: the working copies of `src/forecast_lib.py`, `src/04_demand_forecast.py` and `odoo/seed_odoo_crm.py` are LF. With `core.autocrlf=true`, git normalizes them on commit, so committed content is unaffected (the same observation as round 2).
- No live result is invented. Every result row in verification/odoo-run.md and verification/databricks-run.md reads "pending operator", including the G1 result. The smoke and harness numbers in the report are labelled as fixture numbers.

## Pending work
- G0 (T001): F3 is not committed or merged; commits are reserved for the operator. No F3 baseline SHA or frozen-fixture hash is recorded. G0 blocks T026–T029, T031–T034 and T046, and the README tasks T023, T034, T039, T044 and T055. Per tasks-review warn 1, G0 should also cover the other F3 dirty files.
- G1 (T009, operator): the V-O1 spike on a local Odoo 19 has not run. The view xpath `//sheet/group[1]` `before` and the arch-update path are not verified live. G1 blocks T024, T025 and T030–T033, and the deployed US2 columns that the notebook's live B2B read needs. Under the R4 fallback, the read in T021/T038 and `B2B_OPPORTUNITY_COLUMNS` need rework; that is a coordinator decision.
- G2 (T003): all four clarify defaults (R1, R9, R3, R2) are recorded as `open`. If one is reversed, the rework scope in plan.md applies.
- Deviation D1 (how the `with_contracts` group is defined) is open for operator confirmation.
- US2 tasks not written: T024, T025, T026, T027, T028, T029, T030, T031, T032 and T033.
- README: T023, T034, T039, T044 and T055 (T055 also needs T050).
- Scope check T046 (needs the G0 baseline). Final steps: T045 (offline checks after all stories) and T057 (final status).
- Operator Databricks: T006 (the baseline; the guard allows a pre-T032 run, and the 20 dataset 6 rows should be saved then), T050 (V-F1/V-F2), T051 (V-F3), T052 (V-F4), T054 (V-C1) and T056 (V-D1).
- Operator Odoo: T047 (V-O1 final and V-O2), T048 (V-O3), T049 (V-O4) and T053 (V-O5).
- `.specify/memory/constitution.md` is still an unapproved template. The plan's Constitution Check must be re-run once a constitution is ratified.
