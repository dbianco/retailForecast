# Implement review (offline, preliminary, round 2) — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
This round-2 review covers the uncommitted F6 working-tree changes on `nsandrin-clean` after implement repair round 1. The files are `src/01_generate_data.py` (F6 parts), `src/pipeline/retail_pipeline.sql`, `src/00_setup.sql`, `src/03_dashboard_queries.sql` (dataset 11), `src/05_stock_cover_alert.sql`, `databricks.yml`, the F6 parts of `README.md` and `genie/genie_space_setup.md`, the 23 files in `data/inventory/`, the five F6 test files, the dashboard fixture, tasks.md and implementation-report.md. I also checked the two contracts that the repair amended.

Every round-1 finding is either fixed or left open honestly. T021 is unticked and recorded as an open maintainer decision, which leaves 42/53 tasks ticked (I counted 42 `[x]` and 11 `[ ]`). The T030 stale-window sums are fixed test-first. Repeated latest-date loads are deduplicated and tested. The T043 and T050 deviations are written into the task text. The gzip level is recorded in the contract. T011 now separates a data change from a compressor change.

The repair caused no regression that I could find. The F1 byte-identity tests, the F4 p90 path (pre-F4 and F4 shapes) and the F5 B2B case all pass. No ticked task depends on a workspace result, and no live figure is invented.

There are no blocking findings and six warn findings. Two need a maintainer or coordinator decision before an official review: the CI pytest step time, and gzip byte identity on CI.

## Findings
- category: drift
  severity: warn
  detail: T021 (tasks.md:171) is unticked and recorded as an open maintainer decision (tasks.md:547-551, implementation-report.md:101 and :132). That is the honest outcome, and the round-1 blocking finding on the tick is resolved. The underlying risk is still there. The CI step `python -m pytest -q --durations=5 --cov` has `timeout-minutes: 1` (`.github/workflows/ci.yml:66-67`). I re-ran that exact command here and got `510 passed in 67.74s (0:01:07)`. The report gives 63.24 s and 65.43 s, so local run-to-run variance is about ±3 s, and the suite is above 60 s on this machine either way. Its F6 share is about +4.9 s for Phase A and 2.75 s for Phase B (tasks.md:550). The rest is pre-existing: 13 s of headroom before F6, plus F5's notebook-harness setups at 4.34 s and 3.61 s. The `ubuntu-latest` figure is still unmeasured. Until it is measured, or planning changes the step or the budget, the required `test` check may time out on the first push. Per tasks.md:564 this also keeps the downstream ticks provisional.
- category: test-coverage
  severity: warn
  detail: The repair amended contracts/inventory-files.md:9 to say "The decompressed CSV text is the reproducibility contract; the gzip bytes are reproducible with the same Python/zlib build". `test_runs_are_byte_identical_to_committed_data` (tests/test_inventory.py:305-320) still fails when the compressed bytes differ from the committed `data/inventory/*.csv.gz`, even if the decompressed CSV is identical (lines 317-320). So the test is stricter than the amended contract. If CI's Linux zlib writes different level-1 deflate output than this machine's (`compresslevel: 1`, src/01_generate_data.py:414), the required `test` check fails with no data change. The new failure message names the cause correctly, so this is a diagnosability improvement, not a fix. The risk is disclosed (implementation-report.md:91). Before merge, either confirm byte identity on the first CI run, or have planning choose between keeping the strict check and comparing decompressed content against the committed files. FR-007 only requires byte identity across runs, which F1's two-run check and the generator already give.
- category: drift
  severity: warn
  detail: Implement repair round 1 changed two approved contracts without a plan-review pass. (1) contracts/pipeline-tables.md:65 adds a new rule for repeated input keys, implemented at src/pipeline/retail_pipeline.sql:216-234. The most recent load wins (`ingested_at DESC, source_file DESC`), and on a full tie the row with the lower `closing_stock` wins (line 231). The tie rule is a behavioural choice that can raise an alert: the lower stock means lower cover. Neither data-model.md (§2 V1, §6) nor spec.md mentions it. (2) contracts/inventory-files.md:8-9 makes the compressed bytes platform-dependent (see the previous finding). Both changes are reasonable, tested (`test_latest_stock_row_loaded_twice_gives_one_row_per_pair` and `test_repeated_latest_stock_load_keeps_the_most_recent_load` at tests/pipeline/test_stock_cover.py:249-286) and recorded in tasks.md:559-560. They should still be acknowledged by the plan reviewers or the coordinator, and data-model §6 should gain the deduplication sentence, before the official review treats them as contract.
- category: drift
  severity: warn
  detail: Several ticks are ahead of their gates, as in round 1. tasks.md:193 says "No US2–US5 task starts before T024 and T025 are recorded", and tasks.md:291 says "T038 must be recorded as passed before T039–T049". T026–T036, T039 and T041–T045 are ticked. The repair labels these ticks "offline-verified and provisional" (tasks.md:195, :293, :564; implementation-report.md:24 and :103). I checked each ticked task's completion criterion again. All of them are offline actions with recorded output, and none needs a T024, T025 or T038 result. T040 and T046 do need one, and both remain unticked. This is handled correctly. It is listed so that nobody reads these ticks as gate-passed.
- category: drift
  severity: warn
  detail: T017 (tasks.md:159) is ticked, but its text still requires `compression={"method": "gzip", "mtime": 0}`, while the code writes `"compresslevel": 1` (src/01_generate_data.py:414). The amendment is recorded only in the execution notes (tasks.md:560: "T017's text predates the amendment"). It is not written into the task text the way T043 (tasks.md:347) and T050 (tasks.md:384) now are. The contract and the code agree, so this is a bookkeeping gap only: the tick does not match its own wording.
- category: test-coverage
  severity: warn
  detail: As in round 1, the harness rewrites `struct(<alias>.*)` → `<alias>` and `get_json_object(` → `json_extract_string(` before running anything (tests/pipeline/retail_harness.py:49-59). So no offline test runs the R16 read at src/pipeline/retail_pipeline.sql:179-198 as Spark would. Spark's `DATE + INT` arithmetic (:250-260, :277) and its exact decimal division (:292) are not run either. The gap is now recorded as "Offline-untested" (tasks.md:563), and T038 and T047/T048 cover it in a workspace. No defect is shown. It stays listed so that the harness results are not read as Spark coverage.

## Checklist
- Tasks completed match tasks.md ticks: PASS (42/53; T021 unticked honestly; T040 and T046 implemented but unticked pending T025; ticks ahead of the T024/T025/T038 gates are labelled provisional; T017 wording lag noted as a warn)
- Contracts honoured (CLI, events, data): PASS (the code matches the amended contracts; two contract amendments made during repair need plan-level acknowledgement, warn)
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS

## Round-1 findings: status
| Round-1 finding | Status in round 2 |
|---|---|
| T021 ticked although its stop rule fired; no separate Phase A figure (claude and codex, blocking) | Resolved as drift: T021 is unticked (tasks.md:171). The Phase A figure is recorded (tasks.md:547-551). The CI-time risk stays open (warn above). |
| T030 hides the 7-day sum and average on a stale run that covers the window (codex, blocking) | Fixed. `show_window` is now completeness only (retail_pipeline.sql:295, :308-309). The offset-0 case asserts `70.0` and `10.0000`, and the offset-2 case asserts NULL (test_stock_cover.py:161-179). Reason, NULL cover and order, and `below_threshold = FALSE` are unchanged. This matches data-model §6 line 131. |
| Ticks ahead of the gates (claude and codex, warn) | Labelled provisional. Still true until the gates pass (warn above). |
| T050 and T043 checkbox wording (claude, warn) | Fixed: the deviations are written into each task's text (tasks.md:347, :384). |
| Duplicate input keys (codex, warn) | Fixed and tested. The contract amendment needs acknowledgement (warn above). |
| README.md:48 tail days and :96 "false" wording (codex, warn) | Fixed. README.md:48 describes the 17 zero-stock tail days. README.md:96 limits the guarantee ("For every reason except `no_p90_forecast` …"). |
| Gzip `compresslevel: 1` vs contract (claude, warn) | Contract aligned (inventory-files.md:8). The CI byte-identity risk remains (warn above). T017's text is not updated (warn above). |
| T011 should compare decompressed payloads (codex, warn) | Fixed: decompressed text is compared first, and the failure message names the cause (test_inventory.py:313-320). |
| Test-first exception T007–T012 (codex, warn) | Recorded (tasks.md:562, implementation-report.md:87). |
| Harness translation limits (claude, warn) | Recorded as offline-untested (tasks.md:563). Still listed (warn above). |

## Regression check of the repair
- The month-key change in the generator (`to_numpy().astype("U7")`, src/01_generate_data.py:391-397 and :408) selects the same rows as the old `str.startswith`/`.str[:7]` filters. `test_runs_are_byte_identical_to_committed_data` (stores, products, promotions, 23 sales files, 23 inventory files, empty `odoo_reconcile/` folders) and F1's `test_runs_are_byte_identical` both pass.
- The harness column-type cache (retail_harness.py:183-184, :262-276) is keyed by (forecast shape, table) and limited to fixed fixture schemas. Each test still gets its own attached in-memory database. No isolation change is visible.
- F4 contract (p90 columns): unchanged. Only `retail_forecast_input` reads `gold_demand_forecast` (grep: `forecast_p90` and `model_set_run_id` appear only as JSON keys or as columns of the view alias, src/pipeline/retail_pipeline.sql:186-187, :243, :253-255, :318). `test_forecast_is_read_only_through_retail_forecast_input` enforces this. The `00_setup.sql` placeholder uses F4's column order with `IF NOT EXISTS`.
- F5 contract (`demand_type` rows): unchanged. The `product_id IS NOT NULL` filter is unchanged, and `test_b2b_rows_do_not_change_the_output` passes on the F5 shape. Dashboard datasets 1–10: the pre-F6 fixture is still an exact prefix of `src/03_dashboard_queries.sql` (`test_datasets_1_to_10_are_unchanged`; `read_text` normalizes CRLF).
- No name collides between the temporary views in `retail_pipeline.sql` and `crm_pipeline.sql`, which share the pipeline. `databricks.yml` adds only `refresh_stock_cover` and the description.
- `tests/test_generator.py`: the diff is only F3's pre-existing +10-line hunk. `tests/pipeline/pipeline_harness.py` and `tests/pipeline/conftest.py` are not changed by F6.

## Checks run (offline, ../work/f3-dev/Scripts/python.exe, repository root)
- `python -m ruff check .`: `All checks passed!`
- `python -m sqlfluff lint src`: `All Finished!` (no violations)
- `python -m pytest -q --durations=5 --cov -p no:cacheprovider`: `510 passed in 67.74s (0:01:07)`. Coverage is 100.00% (577/577: `odoo/odoo_client.py` and `odoo/odoo_extract.py`). Slowest: `6.65s setup tests/test_generator.py::test_runs_are_byte_identical`, `4.34s` and `3.61s` F5 notebook-harness setups, and `3.66s setup tests/test_inventory.py::test_inventory_files_and_columns`.
- The F6 test files only (`tests/test_inventory.py`, `tests/pipeline/test_retail_harness_smoke.py`, `tests/pipeline/test_stock_cover.py`, `tests/pipeline/test_stock_cover_alert.py`): `77 passed in 8.23s`, matching the report's 77.
- `grep -c` on tasks.md: 42 ticked, 11 open.
- No Databricks, MLflow or Odoo service, real data or credential was used. No file other than this review was written. The pytest log went to `../work/f6-review-r2-claude.log`, outside the repository.

## Pending work
- T021: measure the `--cov` pytest step on the first `ubuntu-latest` CI run against the 1-minute step timeout. Then planning or the maintainer decides: accept it, change the step timeout, or split the suite. `ci.yml` and F1's tests are outside F6's scope.
- T023 (quickstart §6.7): existing-workspace upgrade check. `bronze_sales` must keep its row count (stop and report if it grows). Alternatively, record that §6.7 did not apply.
- T024: confirm that F4 is merged into the branch base and that T023 is recorded.
- T025 (§6.1): check whether a Databricks SQL alert can be created and evaluated on Free Edition. Then replace the "pending verification" text in README.md:102 and src/05_stock_cover_alert.sql:21-23, and tick T040 and T046.
- T037: `databricks bundle deploy`. The grep half is done.
- T038 (§6.3): R16 gate on a pre-F4 forecast table. On an unresolved-column error, stop and report. Never switch to direct column references. Until it passes, the ticks on T026–T036, T039 and T041–T045 stay provisional.
- T047 (§6.2: fresh schema, 480 `forecast_missing` rows), T048 (§6.4: `databricks bundle validate`, the full job, `480, 1, true` and no `forecast_stale`), and T049 (§6.5/§6.6: create the alert, add dataset 11 to the dashboard, write the outcomes into the README).
- The first CI run must also show whether `test_runs_are_byte_identical_to_committed_data` passes on the gzip bytes. If it fails with "compressed bytes differ but the decompressed CSV is identical", the decision goes to planning. Do not replace `data/inventory/` before reading that message.
- Acknowledgement by planning or the coordinator is still needed for the two contract amendments from repair round 1 (deduplication of repeated loads, gzip reproducibility), and data-model §6 should gain the deduplication rule. T017's text should also record the `compresslevel: 1` deviation.
- After the gates pass, the official implement reviews (`implement-review-*.md`) are still to be written.
