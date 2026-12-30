# Implementation report: F5 B2B contracts as known future demand

**Date**: 2026-12-28 | **Branch**: `nsandrin-clean` (no commit, push or branch change) | **Tasks**: [tasks.md](./tasks.md)

**Status: offline-verified, Databricks verification pending.** Odoo verification is pending too. G0 and G1 are not satisfied, so the CRM extractor, pipeline and seed-data tasks (US2) and the README tasks are not done. Their offline parts are listed under "Open tasks" with the gate that blocks each one.

Environment: isolated Python 3.11.18 at `../work/f3-dev/Scripts/python.exe` (ruff, sqlfluff, pytest, pytest-cov, duckdb). No package installed, no live service contacted, no credential used.

---

## Gates

| Gate | Status | Evidence |
|---|---|---|
| **G0** F3 committed or merged (T001) | **Not satisfied.** | `git log --oneline -1` = `00f619b F2: record official reviews, …` (F2 only). F3 is still uncommitted: `src/pipeline/crm_pipeline.sql` and `odoo/odoo_extract.py` are modified, and `tests/pipeline/`, `tests/odoo/test_reconcile.py` and `specs/003-detect-odoo-deletes/` are untracked. The coordinator's addendum says commits are forbidden in this run and F3 has open review blockers, so G0 does not hold. No F3 baseline commit SHA is recorded and no frozen-fixture hash is recorded as a G0 baseline. Per tasks-review warn 1, G0 should also cover the other F3 dirty files: `requirements-test.txt` (`duckdb`), `src/01_generate_data.py` (reconcile landing folders), `tests/odoo/conftest.py` (`FakeOdoo.seed_ids`) and any F3 part of `README.md`. `tests/test_generator.py` is dirty as well. T001 is not ticked. |
| **G1** V-O1 spike (T009) | **Pending operator.** Never run here, and no result is recorded. | `ensure_b2b_fields` and `--fields-only` exist and pass the offline tests (T007, T008). The exact operator steps are in [verification/odoo-run.md](./verification/odoo-run.md). |
| **G2** clarify defaults (T003) | Recorded as **open**. The specs record no clarify decision. | All four defaults are `open`: R1 additive known demand (not a model input), R9 category-level B2B rows (no product allocation), R3 28-day all-store realized net price, R2 contracts without an end date are ongoing. Implementation proceeds on the adopted defaults. If one is reversed, the rework scope in plan.md "Open confirmations" applies. |
| **G3** F4 ordering (T002) | **F4 landed offline** (uncommitted). | `specs/004-forecast-prediction-intervals/tasks.md` shows T001 and T003–T032 `[X]` (all offline tasks) and T033–T044 open (operator and Databricks). `src/forecast_lib.py` has `train_quantile_model`, `order_intervals`, `interval_coverage` and `coverage_warning`. `src/04_demand_forecast.py` writes `forecast_p10/p90` and the three versions plus `model_set_run_id`. `tests/conftest.py` has `point_model` and `quantile_models`. Dataset 5 and Genie carry the F4 band. The notebook tasks therefore target **F4 columns present**, and F5 edits come after F4's finished edits to the same files. F4 files were changed only where F5 requires it (`src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md`); `tests/conftest.py` and `tests/test_forecast.py` were not edited. |

## Baseline (T004, unchanged tree, before any F5 edit)

| Command | Result |
|---|---|
| `ruff check .` | All checks passed! |
| `sqlfluff lint src` | All Finished! (no findings) |
| `python -m pytest -q --durations=5 --cov` | **330 passed in 41.11 s** (wall 46.1 s); coverage 100.00% (gate 80%, scope `odoo/odoo_client.py`, `odoo/odoo_extract.py`) |

Five slowest tests at baseline: 7.77 s setup `test_generator.py::test_runs_are_byte_identical`; 1.45 s `test_crm_deletes.py::test_a1_audit_stability`; 1.24 s setup `test_generator.py::test_sales_rows_per_monthly_file`; 1.10 s `test_crm_deletes.py::test_f9_explicit_approval`; 0.87 s `test_generator.py::test_runs_are_byte_identical`.

## Offline checks after the first implementation pass (interim; T045 is open again, see repair round 1)

| Command | Result |
|---|---|
| `ruff check .` | All checks passed! |
| `sqlfluff lint src` | All Finished! (no findings) |
| `python -m pytest -q --durations=5 --cov` | **388 passed in 40.98 s** (wall 45.8 s); coverage **100.00%**, same gate scope (577 statements, 0 missed) |
| `python -m pytest tests/test_b2b.py tests/odoo/test_seed_b2b.py -q --durations=3` | 58 passed in 1.86 s (slowest 0.45 s setup of the fixture point model) |

Five slowest tests after F5: 7.66 s setup `test_runs_are_byte_identical`; 1.48 s `test_a1_audit_stability`; 1.10 s `test_f9_explicit_approval`; 0.83 s setup `test_quantile_model_predicts_every_row[p10-0.1]`; 0.73 s `test_f6_late_snapshot_file_out_of_order`.

SC-007: the 58 new tests take about 1.9 s, which is within the ~5 s budget, and total suite time is unchanged (40.98 s against 41.11 s). There is no new per-file lint ignore and no new dependency. `pyproject.toml`, `requirements-test.txt`, `.github/workflows/ci.yml` and `databricks.yml` were not edited by F5. No existing test or assertion was changed, skipped or removed. All F1–F4 tests pass.

## Tasks done (27 of 57 ticked)

T002, T003, T004, T005, T007, T008, T010–T022, T035–T038, T040–T043. T045 and T057 were unticked in repair round 1: tasks.md sequences them after all story phases and last, and US2 and the operator checks are not done, so their results here are interim.

| Task | What was done | Evidence |
|---|---|---|
| T005 | `test_seed_sequence_unchanged` in the new `tests/odoo/test_seed_b2b.py`. It uses a fake in-memory Odoo client and writes the 12 demo stores to a temporary CSV. Literals were recorded from the **unchanged** seed: the first 20 leads and 329 won / 330 lost / 41 open. | It passed on the unchanged script before T008. Its first lead equals the tracked real extract `data/odoo/crm_lead/crm_lead_20261211T174401Z.jsonl` (id 1, "Austral Parrilla Cordoba: Dairy monthly supply"), so the fake reproduces the real seed. |
| T007, T008 | Tests `test_ensure_b2b_fields_idempotent`, `test_ensure_b2b_fields_creates_only_missing`, `test_fields_only_flag` and `test_fields_only_reports_ids`. Then `ensure_b2b_fields(odoo)` and `--fields-only` in `odoo/seed_odoo_crm.py`: three manual fields (`selection_ids` with sequence 1–5 in the contract order, help text on `x_contract_end`) and the inherited view `crm.lead.form.b2b.contract` (parent `crm.crm_lead_view_form` resolved through `ir.model.data`). The default run is not changed (that is T030). | The 4 tests failed before the code and pass after. T005 still passes. |
| T010, T011 | Constants `B2B_PRICE_WINDOW_DAYS`, `DEMAND_RETAIL`, `DEMAND_B2B` and `B2B_EXCLUSION_REASONS`. Literal asserts on `FEATURES`, `NUMERIC`, `CATEGORICAL` and `DEFAULT_PARAMS`. | `tests/test_b2b.py` failed at collection before the code. |
| T012–T016 | Library tests: `category_prices` (window, ignores rows after `price_end`, list fallback, fall-through to `missing`); `prepare_contracts` (one parametrized test per reason, first failing reason, counts sum, default and clamp, window edges, FR-014, empty input); `b2b_known_units` (V/P/days_in_month, mid-month start, Nov→Dec, Feb 2027 and 2028, the full-month sum for all 12 months, summing before rounding, zero rows dropped, sorting, empty-frame dtypes); `b2b_forecast_rows` (F4 and point-only column sets, a missing column raises); forecast level on the fixture `point_model` (retail predictions and `features` unchanged; total − retail = B2B units ≤ 0.1; every other key identical). | All failed before T017–T020 and pass after. |
| T017–T020, T037 | `category_prices`, `prepare_contracts`, `b2b_known_units`, `b2b_forecast_rows` and `b2b_backtest_comparison` in `src/forecast_lib.py`, per contracts/forecast-lib.md. These are pure pandas and NumPy. `FEATURES`, the params and every `train_*` function are untouched. | 53 then 58 tests pass. T010 still passes. |
| T035, T036 | Backtest comparison tests (group keys, `with_contracts` = stores with a B2B row, exact `==` on `without_contracts`, reference values, D1 cases, an empty group's metrics omitted, custom `pred_col`) and a no-leakage test (prices ignore sales after the cutoff; `after_cutoff`). | Pass. |
| T021, T022, T038 | `src/04_demand_forecast.py` changes. It reads `net_revenue` and `gold_crm_opportunities` (renamed to data-model §2). A B2B step runs right after loading, before the backtest and before any registration (FR-016), and prints the non-zero exclusion reasons. In the `backtest` run it logs `b2b_*` params and metrics, the `b2b_actuals_note` tag, the comparison table, the D1 group-definition line and the FR-019 note. In the `final` run it logs the price params and B2B count metrics. The retail frame gains `demand_type` after `region`, and B2B rows come from `b2b_forecast_rows` with the same run values. **One** overwrite writes both row types, with NaN `discount_pct` turned to NULL. The table comment covers both row types, the NULLs, totals and the W3 caveat. The markdown intro is updated. | In-repo since repair round 1: `tests/test_notebook_b2b.py` runs the notebook offline (`tests/notebook_harness.py`) and checks the column order, the single write after the aliases, NULL `discount_pct`, the `b2b_*` params, metrics and tag, and that a B2B failure stops before any run, registration or write. The scratch smoke run below is kept as history. The live run is pending operator; until the T032 columns exist the notebook skips B2B (repair round 1). |
| T040 | Deviation D1 is recorded below. | This report. |
| T041, T042 | Dataset 5: the forecast branch is filtered to `demand_type = 'retail'`, there is a new `'b2b_contracts'` branch (with `units_p10` and `units_p90`), and header comment lines are added. Dataset 6: `WHERE demand_type = 'retail'` and its header comment. CRLF line endings are kept. | `sqlfluff lint src` is clean. DuckDB run (below): three series; B2B and retail totals match the table; dataset 6 is identical to a retail-only table. |
| T043 | Genie: the data-table row, the B2B instruction bullet with the W3 caveat (F4 columns present), and the new sample question. The file now has **11** sample questions. CRLF is kept. | File diff. |
| T002, T003, T004 | Gates and baseline. | This report. |

### Offline notebook smoke run (first pass, scratch harness; superseded by `tests/test_notebook_b2b.py`; not a Databricks result)

The run uses a scratch harness outside the repository (`../work/f5/run_notebook.py`, adapted from F4's `../work/f4-smoke`). It executes `src/04_demand_forecast.py` with stubbed `spark`, `dbutils`, `mlflow` and `pyspark.sql.functions`, all in memory. The data is the test fixture sales with `net_revenue = 2.5 × units`, products with list prices, and six hand-made opportunities. Results:

- 168 retail rows (the same as F4) and 82 B2B rows, with columns in the contract order. 0 product and discount marker violations, 0 order violations, 0 NULL forecast values, one distinct value per version, run-id and `created_at` column. Both grains are unique.
- Values match hand computation: S1 Food 3000 / 2.5 / 31 = 38.7 per day. The S2 Food contract closed after the last sales day, with no start, is `used` from its close date (FR-014): 900 / 2.5 / 31 = 11.6 over 26 days.
- Retail `forecast_units`, `forecast_p10`, `forecast_p90` and `discount_pct` show **0 differences** against F4's smoke output `../work/f4-smoke/new.pkl`. `forecast_accuracy` is identical, and every F4 metric is present with an identical value (SC-003 offline).
- On `without_contracts`, `b2b_wape_*_with == *_without` and `b2b_bias_*_with == *_without` exactly (SC-002 offline). Exclusion counts are logged per reason (backtest: `after_cutoff = 2`).
- With no usable contract, the run writes retail rows only (168 retail, 0 B2B) and does not fail.
- DuckDB run of datasets 5 and 6 (`../work/f5/ds56.py`): series `actual`/`b2b_contracts`/`forecast`; B2B total 1928.4 equals the table's B2B total; forecast + b2b_contracts = the table total; dataset 6 is identical to its result on a retail-only table.

These are fixture numbers that show the code path works. They are not metrics of the demo data.

## Deviations

### D1: backtest group `with_contracts` (T040)

- **Spec wording** (FR-018, US3-2, SC-002): "stores with at least one contract active in the test window" and "stores without".
- **Design definition** (research R11, contracts/forecast-lib.md `b2b_backtest_comparison`), as implemented: `with_contracts` = stores with at least one row in the `b2b_known_units` output for the test window (rounded B2B units > 0 on at least one day); `without_contracts` = every other store.
- **Cases that differ**: (a) a contract active in the window but excluded by `prepare_contracts` (for example `no_price`, `unknown_category`, `end_before_start`); (b) a contract whose daily units round to 0.0 on every test day. Under the design, both put their store in `without_contracts`. Both cases are covered by `test_backtest_comparison_group_is_defined_by_b2b_rows`.
- **Where it is visible**: the notebook prints the group definition next to the comparison table. The README text is blocked by G0 (T039).
- **Status**: an interpretation of FR-018, **open for operator confirmation**. spec.md is not edited.

## Plan-review and tasks-review warnings

| Warning | Handling |
|---|---|
| plan W1: F3 uncommitted | Handled as G0, which is **not satisfied**. Every G0-gated task is left open and unticked: T026–T034, T046 and the README tasks T023, T034, T039, T044 and T055. `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, `tests/pipeline/*` and `README.md` were not edited. |
| plan W2: `with_contracts` wording | Recorded as D1 (above) and printed by the notebook (T038). The README part is blocked by G0. |
| plan W3: summed p10/p90 is not a percentile of the total | The caveat is in the table comment (T022) and in the Genie bullet (T043). The README part (T023) is blocked by G0. |
| plan W4a: clarify defaults | G2 is recorded as `open` (T003). |
| plan W4b: V-O1 unconfirmed | G1 is pending operator. Exact steps are in verification/odoo-run.md. T024, T030 and the live checks are not started. |
| tasks-review warn 1: G0 should cover all F3 dirty files | Listed in the G0 row above. |
| tasks-review warn 2: T054 needs dataset 6 rows | verification/databricks-run.md tells the operator to save the 20 dataset 6 rows at T006 and to drop the baselines only after T054. tasks.md is not edited. |
| tasks-review warn 3: US2 tests under an R4 fallback | T024–T029 were **not** written. T024 and T025 would fail until the G1/G0-gated T030 and T031 exist, and T026–T029 are G0-gated. So no US2 test could be made obsolete by a fallback decision. |
| tasks-review warn 4: gates open | G0, G1, G2 and D1 are all listed as open in this report. |

## Open tasks and their blocking gate (30)

| Task(s) | Blocked by | Note |
|---|---|---|
| T001 | G0 | F3 must be committed or merged by the operator, then the baseline SHA and frozen-fixture hash recorded. |
| T006 | Operator | Databricks baseline. Template in verification/databricks-run.md. |
| T009 | Operator (G1) | V-O1 spike on a local Odoo 19. Template in verification/odoo-run.md. |
| T023, T034, T039, T044, T055 | G0 (README has pending F3/F4 changes) | T055 also needs T050 (operator). The text to write is fixed by contracts/consumers.md README and research R4/R7. |
| T024 | G1 (tests fail until T030) | Seed contract-date tests. Their shape depends on G1: the R4 fallback would use a tag. |
| T025 | G0 and G1 (tests fail until T031) | Extractor preflight and null tests. |
| T026, T027, T028, T029 | G0 | Harness columns, the `outputs()` projection, the column-guard tests, and recording the pipeline test run. |
| T030 | G1 | Seed contract dates, the S07 carve-out and guarantee asserts. |
| T031, T032, T033 | G0 and G1 | Extractor fields and `MissingOdooFields`, CRM pipeline columns, and the US2 test run. |
| T046 | G0 | Scope check against the T001 baseline. |
| T045, T057 | All story phases (US2 needs G0 and G1) and the operator checks | Re-run the offline checks and write the final status after their dependencies finish. Interim results are in this report. |
| T047–T054, T056 | Operator (and G0 + G1 for the deployed US2 columns) | V-O1 final through V-O5, V-F1 through V-F4, V-C1, V-D1. |

**G1-dependent design (prepared, not run)**: if V-O1 is PASS, T024 and T030–T033 follow tasks.md as written, on top of the existing `ensure_b2b_fields`. If V-O1 is refused, the R4 fallback (a "Category: <name>" CRM tag) covers only the category and needs a coordinator decision, and the contract dates have no fallback. Only the library (done) stays valid; US2 and the notebook's live read wait for that decision. T021 and T038 stay ticked because their offline scope is done and tested, but they assume the planned gold columns `b2b_category`, `active`, `contract_start_date` and `contract_end_date` (`B2B_OPPORTUNITY_COLUMNS`). Under the R4 fallback the category would come from a tag and there would be no contract dates, so the notebook's read and that column list may need rework, depending on the coordinator's decision. Until then the notebook guard skips B2B whenever any of those columns is missing (repair round 1).

## Files changed by F5

| File | Change |
|---|---|
| `src/forecast_lib.py` (F4-dirty) | Appended F5 constants and five functions, plus (repair round 1) `B2B_OPPORTUNITY_COLUMNS`, `b2b_missing_columns`, `no_opportunities` and the missing-close-date rule in `prepare_contracts`. Existing F1–F4 code is not edited. |
| `src/04_demand_forecast.py` (F4-dirty) | B2B step, backtest comparison, final-run logging, `demand_type`, B2B rows, a single write, the comment and the intro; (repair round 1) the CRM column guard and `b2b_skipped_reason` tag. |
| `src/03_dashboard_queries.sql` (F4-dirty) | Datasets 5 and 6 (filters, third series, header comments; repair round 1: deploy-order comment). |
| `genie/genie_space_setup.md` (F4-dirty) | Table row, instruction bullet, sample question. |
| `odoo/seed_odoo_crm.py` | `ensure_b2b_fields`, `--fields-only`, docstring; (repair round 1) an installed view with another arch is updated. The default run is unchanged. |
| `tests/test_b2b.py` (new) | 75 tests (53 + 8 in repair round 1 + 14 `validate_b2b_rows` tests in repair round 2). |
| `tests/odoo/test_seed_b2b.py` (new) | 7 tests (5 + 2 in repair round 1; the T005 fingerprint now also compares the full `tag_ids` command list). |
| `tests/notebook_harness.py`, `tests/test_notebook_b2b.py` (new, repair round 1) | Offline notebook runner and 21 tests (14 + 7 in repair round 2; the harness evaluates the `withColumn` expression and supports failing the n-th call). |
| `specs/005-b2b-known-demand/tasks.md` | Checkboxes only (T045 and T057 unticked in repair round 1). |
| `specs/005-b2b-known-demand/contracts/forecast-lib.md`, `gold-demand-forecast.md`, `mlflow-tracking.md`, `odoo.md`, `consumers.md`, `verification/odoo-run.md` (repair round 1) | Additive notes for the behaviour changed in repair round 1. |
| `specs/005-b2b-known-demand/implementation-report.md`, `verification/odoo-run.md`, `verification/databricks-run.md` (new) | This report, plus operator templates marked "pending operator". |

The following were not touched: every "must not change" file in tasks.md, `odoo/odoo_extract.py`, `src/pipeline/*`, `tests/pipeline/*`, `tests/conftest.py`, `tests/test_forecast.py`, `tests/odoo/conftest.py`, `README.md`, spec.md, plan.md, the other design docs, every review file and specs 002–004, 006 and 007.

## Current status (interim; T057 is open)

- **F5: offline-verified, Databricks verification pending** (Odoo verification also pending). The V-checks not yet PASS are V-O1, V-O2, V-O3, V-O4, V-O5, V-F1, V-F2, V-F3, V-F4, V-C1 and V-D1: all of them, since none has been run.
- Gates: G0 not satisfied; G1 pending operator; G2 recorded `open` (all four defaults); G3 = F4 landed offline (uncommitted), notebook targets F4 columns.
- Deviation D1: open for operator confirmation.
- `.specify/memory/constitution.md` is still an unapproved template. The plan's Constitution Check must be re-run once a constitution is ratified.

## Repair round 1 (2026-12-28)

Findings from the archived preliminary reviews `reviews/history/offline-round-1/offline-codex.md` and `offline-claude.md`. Each fix had a failing test first. The archived reviews were not edited.

| Finding | Status | Fix and evidence |
|---|---|---|
| codex blocking: a missing close date bypasses the backtest cutoff | **Fixed** | `prepare_contracts` with a cutoff counts a contract with no `closed_date` as `after_cutoff`: there is no evidence of a win on or before the cutoff (FR-018). `NaT > cutoff` was False before. The reason list, the metric names and the production rule (no cutoff) are unchanged. Tests: `test_prepare_contracts_missing_close_date_is_not_known_at_a_cutoff` (None, NaN and NaT; zero units), `..._mixed_with_dated_contracts_at_a_cutoff` (both failed before the fix), and `..._without_cutoff_is_unchanged`. The notebook test also asserts backtest `after_cutoff = 2` with an undated contract. contracts/forecast-lib.md has a note. |
| claude blocking: the notebook reads CRM columns that do not exist before T032, and datasets 5/6 ordering | **Fixed** | The notebook checks `gold_crm_opportunities` columns (`b2b_missing_columns`) before reading. If any B2B column or the table is missing, it prints and warns `B2B known demand skipped: ...`, tags `backtest` and `final` with `b2b_skipped_reason`, logs zero B2B counts and writes retail rows only, still with `demand_type = 'retail'`. Tests in `tests/test_notebook_b2b.py` run the real notebook source offline. With a pre-T032 table the run completes. Retail values, `forecast_accuracy` and every F4 metric equal the run with contracts. Both runs register three models and move three aliases. Before the guard these tests failed with `KeyError: ['b2b_category', 'active', 'contract_start_date', 'contract_end_date'] not in index`. Datasets 5 and 6 run on DuckDB against both tables. Their SQL headers, and contracts/consumers.md, state the deploy order: paste them only after the job has run once with the F5 notebook. A B2B error once the columns exist still stops the run before any registration (FR-016, tested for `prepare_contracts`, `b2b_known_units` and `category_prices`). |
| claude warn: T021/T038 vs the G1 fallback | **Fixed (report)** | The G1 paragraph under "Open tasks" now says that T021/T038 may need rework under the R4 fallback. They stay ticked because their offline scope is done and now tested in the repo. No gated task was ticked. |
| claude warn: notebook behaviour only in an out-of-repo harness | **Fixed** | `tests/notebook_harness.py` and `tests/test_notebook_b2b.py` (14 tests, about 7 s) cover the T021/T022/T038 notebook checks and datasets 5/6. |
| codex warn: T045/T057 ticked before their dependencies | **Fixed** | Both unticked in tasks.md. The results in this report are interim. |
| codex warn: T005 fingerprint checks only the first tag id | **Fixed** | `test_seed_sequence_unchanged` also compares the full `tag_ids` command list of the first 20 leads with `[[6, 0, [tag]]]`, and checks that every lead has one such command. The literals were checked against the pre-F5 `HEAD` seed run on the same fake client (scratch script outside the repo). |
| codex warn: a corrected xpath is not applied on a re-run (view reused by name) | **Fixed** | `ensure_b2b_fields` reads the installed view's `arch` and writes `B2B_VIEW_ARCH` when it differs (ignoring whitespace). Tests: `test_ensure_b2b_fields_updates_an_installed_view_with_another_arch` failed before the fix; `..._leaves_a_current_view_alone` passes. contracts/odoo.md and verification/odoo-run.md describe it. Live behaviour on Odoo 19 is still part of V-O1 (operator). |

Checks after repair round 1 (`../work/f3-dev/Scripts/python.exe`, offline):

| Command | Result |
|---|---|
| `ruff check .` | All checks passed! |
| `sqlfluff lint src` | All Finished! (no findings) |
| `python -m pytest -q --durations=5 --cov` | **412 passed in 46.57 s** (wall 50 s); coverage **100.00%**, same gate scope (577 statements, 0 missed) |
| `python -m pytest tests/test_b2b.py tests/odoo/test_seed_b2b.py tests/test_notebook_b2b.py -q` | 82 passed in 8.29 s |

Five slowest: 7.28 s setup `test_runs_are_byte_identical`; 3.59 s setup `test_skipped_run_completes_with_retail_rows_only`; 3.52 s setup `test_full_run_writes_retail_and_b2b_rows_in_one_write`; 1.41 s `test_a1_audit_stability`; 1.08 s `test_f9_explicit_approval`.

SC-007: the F5 tests now take about 8 s. That is over the ~5 s guideline, because the two notebook runs each train six fixture models (about 3.5 s each). The full suite takes 46.6 s, well within F1's 5-minute CI budget. No test or assertion was weakened, skipped or removed. No new dependency (`duckdb` is already in `requirements-test.txt`) and no lint ignore. `odoo/odoo_extract.py`, `src/pipeline/*`, `tests/pipeline/*`, `tests/conftest.py`, `tests/test_forecast.py` and `README.md` were not touched. No G1/G2 result is recorded and no gated or operator task is ticked.

Incident during the repair: a faulty scripted write truncated `src/forecast_lib.py`. It was rebuilt from two verbatim captures: lines 1–199 from a full read taken after the F4 edits and before F5 (F5 only appended below line 216), and lines 200–408 from a read taken in this round before any edit. The 17 overlapping lines (200–216) matched exactly. The rebuilt file's diff against `HEAD` had the same size as before the incident (268 insertions, 7 deletions), and the F1–F5 tests pass on it. The repair edits were then reapplied.

## Repair round 2 (2026-12-28, final)

Findings from the archived preliminary reviews `reviews/history/offline-round-2/offline-codex.md` (1 blocking, 2 warn) and `offline-claude.md` (0 blocking, 1 warn). The archived reviews were not edited or moved, and no review file was written. Every file was edited with the editor tool (no scripted writes).

| Finding | Status | Fix and evidence |
|---|---|---|
| codex blocking: a B2B row-building failure after the aliases move leaves the aliases on a new run while the table keeps the old one | **Fixed** | The notebook now builds the B2B table rows (`b2b_forecast_rows` with the data columns `FORECAST_DATA_COLUMNS`, no run values) and checks them with the new `validate_b2b_rows` in the pre-registration B2B step (section 1), right after `b2b_known_units` and before any MLflow run. After the three aliases move, section 4 only adds the run values (model versions, `model_set_run_id`, `created_at`) to the retail and B2B frames and writes them in one overwrite. Failing test first: `test_b2b_failure_stops_before_any_run_registration_or_write` gained `b2b_forecast_rows` and `validate_b2b_rows`. Before the fix the `b2b_forecast_rows` case recorded the backtest run, the `forecast_accuracy` write, three registrations, six version tags and three alias moves (15 events) before raising; the `validate_b2b_rows` case failed because the function did not exist. Both now record no event and no table. Library tests: `test_validate_b2b_rows_accepts_b2b_forecast_rows_output`, `..._column_mismatch_raises` and `..._rejects_each_broken_rule` (12 rules). contracts/forecast-lib.md, gold-demand-forecast.md (guarantee 3) and mlflow-tracking.md state the order. A failure of the Spark write itself after the aliases is the F4 case, still covered by the notebook's recovery note. |
| codex warn: the harness discards the `discount_pct` expression, so an identity expression would pass | **Fixed** | `tests/notebook_harness.py` now evaluates the notebook's `withColumn` expression on the frame with Spark value semantics (`col`, `lit`, `isnan`, `when(...).otherwise(...)`; SQL NULL = `None`, NaN stays NaN) and writes the result. New test `test_discount_pct_nan_becomes_null_and_retail_discounts_are_kept`: B2B values become `None` (not NaN), every retail value stays a float equal to its pre-write value, and the written column is the expression's output. A mutant run (scratch script `../work/f5-r2/mutant.py`, outside the repo, on a copy of the notebook with `F.col("discount_pct")` as the expression) fails this test. Limit: the fixture has no promotions, so retail discounts are all 0.0; Spark's own NULL handling is still checked live in V-F2. |
| codex warn: the `after_cutoff` metric description says only "won after the cutoff" | **Fixed** | contracts/mlflow-tracking.md now reads "won after the cutoff, or with no close date, so not known as won at the cutoff" and notes the metric is always 0 in the `final` run (no cutoff). research.md (design history) is left as written. |
| claude warn: FR-016 not tested for the backtest-run B2B step | **Fixed** | New `test_backtest_b2b_failure_stops_before_accuracy_registration_or_forecast_write`, parametrized over `b2b_backtest_comparison` and the second calls of `category_prices`, `prepare_contracts` and `b2b_known_units` (the harness now accepts `name#n` to fail the n-th call). Each records only the `backtest` run: no `forecast_accuracy` write, registration, version tag, alias or forecast write. The code order already held, so these pass without a code change; they guard against a later reordering. |

Checks after repair round 2 (`../work/f3-dev/Scripts/python.exe`, offline):

| Command | Result |
|---|---|
| `ruff check .` | All checks passed! |
| `sqlfluff lint src` | All Finished! (no findings) |
| `python -m pytest -q --durations=5 --cov` | **433 passed in 53.84 s**; coverage **100.00%**, same gate scope (577 statements, 0 missed) |
| `python -m pytest tests/test_b2b.py tests/odoo/test_seed_b2b.py tests/test_notebook_b2b.py -q` | 103 passed in 13.54 s (75 + 7 + 21) |

Five slowest: 7.24 s setup `test_runs_are_byte_identical`; 3.60 s setup `test_full_run_writes_retail_and_b2b_rows_in_one_write`; 3.55 s setup `test_skipped_run_completes_with_retail_rows_only`; 1.58 s and 1.50 s for two backtest-failure cases (each trains the three backtest models before failing).

`src/forecast_lib.py` integrity: the file is complete (464 lines). Its diff against `HEAD` is 324 insertions and the same 7 deletions as before; the only change this round is the appended `validate_b2b_rows` (32 lines). F1–F4 code is not edited, and every F1–F4 test, including the F4 characterisation and constant tests, passes unchanged. SC-007: the F5 tests now take about 13.5 s (the four new backtest-failure cases train models before failing); the full suite stays well within F1's 5-minute CI budget. No test or assertion was weakened, skipped or removed; existing tests were only extended (two parametrize values). No new dependency or lint ignore. `odoo/odoo_extract.py`, `src/pipeline/*`, `tests/pipeline/*`, `tests/conftest.py`, `tests/test_forecast.py` and `README.md` were not touched. No G1/G2 result is recorded and no gated or operator task is ticked; the task count stays 27 of 57.

Files changed in repair round 2: `src/04_demand_forecast.py`, `src/forecast_lib.py`, `tests/notebook_harness.py`, `tests/test_notebook_b2b.py`, `tests/test_b2b.py`, `specs/005-b2b-known-demand/contracts/forecast-lib.md`, `contracts/gold-demand-forecast.md`, `contracts/mlflow-tracking.md` and this report.
