# Implement review (offline, preliminary) — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
This review covers the uncommitted F6 working-tree changes on `nsandrin-clean`. The files are `src/01_generate_data.py` (F6 parts), `src/pipeline/retail_pipeline.sql`, `src/00_setup.sql`, `src/03_dashboard_queries.sql` (dataset 11), the new `src/05_stock_cover_alert.sql`, `databricks.yml`, the F6 parts of `README.md` and `genie/genie_space_setup.md`, the 23 new files in `data/inventory/`, `tests/test_inventory.py`, `tests/pipeline/retail_harness.py`, `tests/pipeline/test_retail_harness_smoke.py`, `tests/pipeline/test_stock_cover.py`, `tests/pipeline/test_stock_cover_alert.py`, `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql`, tasks.md and implementation-report.md.

The code matches the contracts. `gold_stock_cover` follows the full column order, the six reasons in first-match order and guarantees 1–6. `retail_forecast_input` is the only reader of `gold_demand_forecast`. The generator keeps every pre-F6 output byte-identical. I found no regression to the F1–F5 contracts and no secret. No ticked task records a workspace result, and no live figure is invented.

There is one blocking finding: T021's CI-time stop rule fired, but the task was ticked and work went on. The full suite now takes longer than the 1-minute CI pytest step on this machine. There are also four warn findings.

## Findings
- category: drift
  severity: blocking
  detail: T021 (tasks.md:171) says: "If headroom under the 1-minute pytest step is less than about 15 s, record an open item and stop". The stop rule (tasks.md:555) adds: "Any stop rule (T002, T021, …) halts the dependent tasks … The fix returns to planning". The rule fired (tasks.md:540, implementation-report.md:54-62). Even so, T021 is ticked `[x]`, and Phase B, US4, US5 and Polish (T026–T053) went ahead. The CI step is `python -m pytest -q --durations=5 --cov` with `timeout-minutes: 1` (`.github/workflows/ci.yml:66-67`). I re-ran the suite here without `--cov` and got `508 passed in 61.18s (0:01:01)`. The report gives `69.04s` with `--cov`, which is the flag CI uses. F6 adds about 14.7 s: the inventory build and gzip write add about 1.6 s to each run of F1's `runs` fixture, and `tests/test_inventory.py` has its own generator run with a 5.73 s setup. The CI figure on `ubuntu-latest` has not been measured. Until it is measured below 60 s, or planning changes the budget or the step, the required `test` check may time out on the first push. This open item needs a planning or coordinator decision before an official review.
- category: drift
  severity: warn
  detail: `src/01_generate_data.py:411` writes `compression={"method": "gzip", "mtime": 0, "compresslevel": 1}`. contracts/inventory-files.md:8 fixes `compression={"method": "gzip", "mtime": 0}` (level 9 by default). The deviation is disclosed (implementation-report.md:82) and keeps the output deterministic. But `tests/test_inventory.py:303-309` (T011) compares the *compressed* bytes with the committed `data/inventory/*.csv.gz`. Those files were produced with this machine's zlib, which `zlib.ZLIB_RUNTIME_VERSION` reports as `1.4`. CI's `actions/setup-python` 3.11 on Ubuntu links the system zlib, and nobody has checked that its level-1 deflate output is the same. If it differs, the test fails in CI even though the decompressed CSV is identical. The contract should record the level. Before merge, either confirm byte identity on CI, or have planning decide to compare decompressed content against the committed files and keep a two-run comparison for the gzip bytes.
- category: drift
  severity: warn
  detail: Several tasks are ticked although their gates are open. US2/US3 tasks T026–T036 are ticked, but tasks.md:193 says "No US2–US5 task starts before T024 and T025 are recorded", and both are open. T039 and T041–T045 are ticked, but tasks.md:289 says "T038 must be recorded as passed before T039–T049". The report says the coordinator requested this (implementation-report.md:24), and none of these ticks claims a workspace result. All of them, though, build on the R16 construct `to_json(struct(f.*))` with `get_json_object` (`src/pipeline/retail_pipeline.sql:179-198`), which has not been checked on Free Edition. If T038 fails, T029, T030 and T035 and their consumers (alert, dataset 11, Genie, README) go back to planning. Until T024, T025 and T038 pass, read these ticks as "offline-verified, provisional".
- category: test-coverage
  severity: warn
  detail: The harness rewrites the two Spark-specific constructs before running anything. `tests/pipeline/retail_harness.py:57-61` turns `struct(<alias>.*)` into `<alias>` and `get_json_object(` into `json_extract_string(`. So no offline test runs the R16 read as Spark would. Spark's date and decimal semantics are not run either: `l.stock_date + s.cover_horizon_days` and `r.forecast_start_date != l.stock_date + 1` at `src/pipeline/retail_pipeline.sql:236-245,260`, and the decimal division at `:278`. The report itself notes that DuckDB divides decimals as DOUBLE (implementation-report.md:86). Only T038 and T047/T048 cover these in a workspace. The fixtures avoid x.xx5 boundaries, so the tests do not show any defect. The gap is known and gated, and is recorded here so it is not read as covered.
- category: drift
  severity: warn
  detail: Two ticked tasks are not met to the letter. T050 (tasks.md:377) requires `git diff --stat tests/test_generator.py` to be empty, and it is not. I checked that the diff is only F3's pre-existing `test_reconcile_folders_created` hunk (+10 lines), so F6 did not change the file, but the checkbox criterion as written is not met. T043 (tasks.md:342) says to take the fixture from `git show HEAD:`. It was taken from the pre-F6 working tree instead, because HEAD predates the F4/F5 edits to datasets 5–6 (implementation-report.md:83). I checked that the fixture, with CRLF normalized, is an exact prefix of the current `src/03_dashboard_queries.sql`. Both deviations are justified, but the next tasks.md edit should record them so the ticks match their text.

## Checklist
- Tasks completed match tasks.md ticks: FAIL (T021 ticked although its stop rule fired; Phase B and US4/US5 ticks ahead of their gates)
- Contracts honoured (CLI, events, data): PASS (one disclosed deviation, gzip level 1, listed above as warn)
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS

## Checks run (offline, ../work/f3-dev/Scripts/python.exe, repository root)
- `python -m ruff check .`: `All checks passed!`
- `python -m sqlfluff lint src`: `All Finished!` (no violations)
- `python -m pytest -q --durations=5 -p no:cacheprovider`: `508 passed in 61.18s (0:01:01)`. Slowest: `11.06s setup tests/test_generator.py::test_runs_are_byte_identical` and `5.73s setup tests/test_inventory.py::test_inventory_files_and_columns`.
- The dashboard fixture, CRLF-normalized, is a byte prefix of `src/03_dashboard_queries.sql` (`cmp` OK).
- `file data/inventory/inventory_2025_01.csv.gz`: `gzip compressed data, was "inventory_2025_01.csv", max speed`. The header holds only the basename, mtime 0, so it does not depend on the output folder.
- `zlib.ZLIB_RUNTIME_VERSION` = `1.4` locally (Python 3.11.18 MSC build).

## Other observations (no finding)
- **F4 contract (p90 columns).** It is not changed. The pipeline names only `sale_date, store_id, product_id, forecast_units, model_version` directly (`src/pipeline/retail_pipeline.sql:179-198`). `test_forecast_is_read_only_through_retail_forecast_input` enforces that rule, and the pre-F4 fixture shows `no_p90_forecast` with cover kept. The `00_setup.sql` placeholder uses F4's column order, is created with `IF NOT EXISTS`, and writes no rows. `src/04_demand_forecast.py:340-341` still overwrites the table with `overwriteSchema`.
- **F5 contract (`demand_type` rows).** It is not changed. `retail_forecast_input` keeps the `product_id IS NOT NULL` rows. `test_b2b_rows_do_not_change_the_output` uses the F5 shape with 28 days of B2B rows per store. Before the first forecast run, datasets 5 and 6 fail on the placeholder, which has no `demand_type` column. Before F6 the table did not exist at all, and the headers of those datasets already say to paste them only after the forecast has run, so this is not a regression.
- **F1.** Every pre-F6 output stays byte-identical (`test_runs_are_byte_identical_to_committed_data`). F1 still sees 26 `*.csv` files (inventory ends in `.csv.gz`). The single `rng.random` mask draw is unchanged, and the cycles use their own `default_rng([SEED, 6])` stream (`src/01_generate_data.py:250-255`). `main()` sits behind `if __name__ == "__main__":`.
- **`gold_stock_cover` logic.** The reason order matches data-model §6. `no_p90_forecast` is the only reason with cover defined. `below_threshold` is never NULL (`COALESCE(..., FALSE)`). The windows are anchored on the latest stock date, the lead window and the 7-day window are both checked for completeness, and the `NULLIF` guard is unreachable (`zero_forecast` comes first), but harmless.
- **Security.** The alert header and the README say that no destination, address or secret goes in the repository. No credentials, URLs or subprocess arguments were added. The test subprocess runs only the generator into a temp folder.
- **Live results.** None are invented. The README "Stock-out alert" Free Edition paragraph and `src/05_stock_cover_alert.sql:21-23` say "pending". tasks.md marks T023–T025, T037/T038 and T047–T049 as pending, and leaves T040 and T046 unticked until the T025 outcome is known.

## Pending work
- T023 (quickstart §6.7): existing-workspace upgrade. `bronze_sales` must keep its row count, or record that §6.7 did not apply.
- T024: confirm that F4 is merged into the branch base and that T023 is recorded.
- T025 (§6.1): check whether a Databricks SQL alert can be created and evaluated on Free Edition. Then replace the "pending verification" text in README "Stock-out alert" and in `src/05_stock_cover_alert.sql:21-23`, and tick T040 and T046.
- T037: `databricks bundle deploy`. The grep half is done.
- T038 (§6.3): R16 gate on a pre-F4 forecast table. On an unresolved-column error, stop and report. Never switch to direct column references.
- T047 (§6.2 fresh schema, 480 `forecast_missing` rows), T048 (§6.4 full job: `480, 1, true`, no `forecast_stale`, plus `databricks bundle validate`), T049 (§6.5/§6.6: create the alert, add dataset 11 to the dashboard, write the outcomes into the README).
- Open item (blocking above): measure the pytest step time on the first CI run, with `--cov`, against the 1-minute step timeout. If it exceeds or nearly reaches the timeout, a planning decision is needed (`ci.yml` and F1's tests are outside F6's scope).
- Open item (warn above): confirm on CI that `test_runs_are_byte_identical_to_committed_data` passes for the inventory `.csv.gz` bytes, and record `compresslevel: 1` in contracts/inventory-files.md.
- After the gates pass, the official implement reviews (`implement-review-*.md`) are still to be written.
