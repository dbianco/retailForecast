# Quickstart: validating F6 (inventory, stock cover and stock-out alerts)

This guide lists the checks that prove the feature works. It does not contain implementation code. Exact columns and rules are in [data-model.md](./data-model.md) and [contracts/](./contracts/).

## 0. Prerequisites

- Python 3.11 with `pip install -r requirements-test.txt -r requirements-lint.txt` (no new dependency).
- Build order (research R11):
  - §1 and §2 (Phase A) need only F1.
  - §3 to §5 (Phase B) need F4 merged, so F4's notebook writes `forecast_p90` and `model_set_run_id`. The pipeline must still work on a forecast table without them (research R16), which §3 and §6.3 test.
  - F5 is optional.
- Never generate into the repository's `data/` folder for tests. The tests use temp folders, and F1's `test_data_dir_untouched` checks this.

## 1. Offline checks (CI)

```
python -m pytest -q --durations=5 --cov
ruff check .
sqlfluff lint src
```

Expected:
- Everything passes, and F1's existing generator tests are unchanged and green, including "26 `*.csv` files" and the 335 bad rows.
- Coverage scope is unchanged.
- The new tests add ≤ ~25 s (research R15, against F1's measured baseline of 4.12 s and 7.39 s for the two pre-F6 generator runs: `tests/test_inventory.py` runs the generator once itself, and F1's two runs now also write inventory), so the pytest step stays under its 1-minute timeout and the CI job under 5 minutes (SC-007). The measured figure is recorded; less than about 15 s of headroom is reported as an open item.

## 2. Generator and inventory (US1; FR-001 to FR-007)

New tests in `tests/test_inventory.py`:

**Default seed.** `tests/test_inventory.py` runs the generator itself, once, into its own temp folder (module fixture). It does not use F1's `runs` fixture, which stays in `tests/test_generator.py` (research R15).

| Check | Expected |
|---|---|
| Inventory files | 23 files `inventory/inventory_YYYY_MM.csv.gz`, 335,520 rows, one per store, product and day |
| Flagged days | 3,342 (0.996%, within 0.8–1.2%); each has closing 0, sold 0, received 0 |
| Balance | 0 negative values; balance holds on 100% of rows; `opening_stock` of day t = closing of day t−1 |
| Unflagged zero-stock days | 0 outside a pre-stock-out tail; 3,323 tail days in total (3,306 sell-out days + 17 zero-sales tail days) |
| Receipts after the sell-out day | 0 on tail days after the sell-out day and in all-tail stretches |
| Recovery | 0 missing recovery deliveries after a run (stretches that are all tail excepted) |
| Delivery days | per stretch, the days with `units_received > 0` equal the real days of the set computed by research R2 and R3 (data-model V8: recovery anchor after a run, opening-stock anchor in the first stretch with day 0 as an ordinary cycle day; drop the offending day closest to the sell-out day, recompute, repeat); every skipped cycle day `c` satisfies `S(c, end) ≤ (kept deliveries after c) + 1`, i.e. it was infeasible given the kept set; 10 skips on demo data (planning trials); 92,561 deliveries; median gap between deliveries 3 days |
| Day 0 | `units_received > 0` on day 0 exactly when day 0 is an unflagged cycle day that R3 keeps (134 pairs on demo data), and 0 otherwise (343 unflagged non-cycle pairs, 3 flagged pairs); `opening_stock > 0` on 477 pairs, 0 on the 3 pairs flagged on day 0 (data-model V8 day 0 assertions; repair-round-2 trial) |
| Units sold | equal the sales files' `units_sold` on 335,185 rows; on the 335 corrupted rows the inventory holds the true value: non-negative, with its store present |
| Byte identity | the run's 23 inventory files are byte-identical to the committed `data/inventory/` (generated with the default seed, so this also proves run-to-run determinism with one run); stores, products, promotions and the 23 sales files are byte-identical to the committed pre-F6 files in `data/`, which the planning trial confirmed match today's generator byte for byte (read-only comparison; research R1, R15) |

**Small fixture.** Hand-built arrays go into `build_inventory`, imported without running `main()`. One case each for:
- first day flagged (opening 0);
- first day flagged and a cycle day (opening 0, no receipt on day 0; recovery on the first unflagged day);
- first stretch all tail (opening 0);
- first stretch all tail with day 0 a cycle day (opening 0, no receipt on any day of the stretch);
- **day 0 a cycle day**, unflagged, with sales before the first run (opening stock ≥ 1 sized as R2's anchor over an empty range, `ceil(SAFETY_DAYS × mu[0])` unless capped, **and** `units_received > 0` on day 0; the stretch still sells out exactly on its sell-out day);
- **day 0 unflagged but not a cycle day** (`units_received = 0` on day 0; the opening stock covers sales up to the day before the first cycle day and stays ≥ 1 there);
- day 0 a cycle day that is itself the sell-out day and sells 1 unit (day 0 dropped by R3, FR-006(a2); opening stock 1, closing 0 on day 0);
- day 0 a cycle day that is itself the sell-out day and sells 2 or more units (opening ≥ 1 and receipt ≥ 1, closing exactly 0 on day 0);
- no flagged day at all (the whole period is the final stretch; day 0 a cycle day receives above zero; stock stays ≥ 1 to the last day);
- consecutive flagged days;
- a stretch with no sales between two runs (no receipts at all);
- a zero-sales day from noise outside a tail (stock stays positive);
- a cycle day on a flagged day;
- a cycle day on a tail day after the sell-out day;
- a cycle day on the sell-out day that sells 1 unit (skipped, FR-006(a2));
- two offending cycle days in one stretch, where dropping the one closest to the sell-out day makes the other feasible (only one skipped; R3's order of removal);
- a recovery delivery on a cycle day (one delivery);
- a recovery delivery the day after a cycle day;
- an earlier buffer larger than the sales left before the sell-out day (the look-ahead cap keeps the last delivery ≥ 1; review warning 2);
- the last day flagged.

Each case asserts the day states in data-model §3 exactly.

## 3. Pipeline tables on the local harness (US2, US3; FR-008 to FR-015)

New tests in `tests/pipeline/test_stock_cover.py`, using `tests/pipeline/retail_harness.py` on the real `src/pipeline/retail_pipeline.sql`. Fixture `bronze_inventory`, the dims and `gold_demand_forecast` with F4 columns (plus a B2B variant and a pre-F4 variant with only the columns today's `src/04_demand_forecast.py` writes).

| Scenario | Expected |
|---|---|
| Bad inventory rows (missing store, product or date; negative closing stock) | dropped from `silver_inventory`; violations counted per expectation; a balance mismatch is kept and reported |
| Fresh forecast (first day = latest stock date + 1) | one row per pair, all with the latest date, none for earlier dates (US2.1) |
| 40 in stock, 70 over 7 days | cover 4.00 (US2.2) |
| Zero 7-day forecast | cover NULL, reason `zero_forecast`, not below threshold (US2.3) |
| B2B rows added (`product_id` NULL, `demand_type` 'b2b') | identical output (US2.4) |
| Forecast stale (starts a day late, or the previous run's) | every row present with stock; cover and order NULL; reason `forecast_stale`; no error (US2.5) |
| Forecast table empty (placeholder) | reason `forecast_missing`; no error |
| A pair missing from the forecast, or with fewer than 7 days | reason `no_forecast_for_pair` |
| Lead time 3; point 10/12/8; p90 14/15/11; stock 20 | lead demand 30.0, safety 10.0, order 20 (US3.1) |
| Stock 200 | order 0 (US3.2) |
| Fractional result (for example 19.2 net) | order 20 (US3.4) |
| Settings `lead_time_days` set to 0 or 29 in a harness copy of the SQL | the `FAIL UPDATE` expectation is violated (FR-014) |
| Cover exactly 3.00 | `below_threshold = FALSE` |
| Stock 214, 7-day forecast 500.0 (unrounded cover 2.996) | `days_of_cover = 3.00`, `below_threshold = FALSE` (the threshold applies to the cover as shown, rounded to 2 decimals; cover computed as `closing_stock × 7 / forecast_7d_units`, not from `avg_daily_forecast_units`) |
| Pre-F4 forecast table (columns `sale_date, store_id, product_id, category, region, discount_pct, forecast_units, model_version, created_at`; no `forecast_p90`, no `model_set_run_id`), fresh | the pipeline runs with no error; one row per pair; cover and `below_threshold` as with F4 (40 in stock, 70 over 7 days → 4.00); `lead_time_demand_units` defined; `safety_stock_units` and `suggested_order_qty` NULL; reason `no_p90_forecast`; `model_set_run_id` NULL (research R16, spec edge case "Forecast without F4 columns") |
| Pre-F4 forecast table, stale | reason `forecast_stale` (stale wins over `no_p90_forecast`); no error |
| F4 table where one lead-window day has `forecast_p90` NULL | reason `no_p90_forecast` for that pair only |

## 4. Alert query (US4; FR-016, FR-017)

Tests in `tests/pipeline/test_stock_cover_alert.py` run `src/05_stock_cover_alert.sql` on the harness output. The cases are in [contracts/alert.md](./contracts/alert.md):
- all pairs ≥ 3 days → 0 rows;
- one pair lowered → exactly 1 row naming it, with `pairs_below_threshold = 1`;
- pairs with undefined cover never appear;
- on the pre-F4 forecast fixture, one pair lowered → exactly 1 row naming it (the alert works without F4; its `suggested_order_qty` is NULL).

## 5. Dashboard dataset and docs (US5; FR-019, FR-020)

- A test runs dataset 11 from `src/03_dashboard_queries.sql` on harness output. Rows come out ordered by cover with undefined rows last, and the columns are as in [contracts/consumers.md](./contracts/consumers.md).
- A test checks that datasets 1–10 are textually unchanged, by comparing them with the pre-F6 text.
- Manual check: the README data model, pipeline table, the "Stock cover and suggested orders" paragraph, the run steps and `genie/genie_space_setup.md` match contracts/consumers.md.

## 6. Workspace checks (manual, not in CI; run by the implementer in their own workspace)

1. **Free Edition alert availability — run at the start of Phase B**, before the alert query, README and Genie tasks depend on it (`docs/plan.md` asks to confirm availability before starting; plan review warning). In the Free Edition workspace, create a Databricks SQL alert on a trivial query (for example `SELECT 1 AS pairs_below_threshold`), with the trigger "first row's `pairs_below_threshold` > 0", and evaluate it once. Record the outcome (can be created / can be evaluated / not available) in the task notes; the README text written later states it (FR-018, research R12). If alerts are unavailable, the README task writes the full-workspace instructions instead.
2. **Fresh schema.** In a fresh schema, run `00_setup.sql`, then the pipeline before the forecast. The refresh succeeds and 480 rows show `forecast_missing`.
3. **Upgrade path: existing pre-F4 forecast table** (plan review blocker; research R16). **Early Phase B gate:** run it as soon as `retail_forecast_input` and `gold_stock_cover` pass their harness tests and are first deployed, before the alert, dashboard, README and Genie tasks, not at the end of Phase B. Start from a workspace whose `gold_demand_forecast` has the pre-F4 columns. Either it was written by the pre-F4 notebook, or recreate that shape in the demo schema with `CREATE OR REPLACE TABLE workspace.retail_demo.gold_demand_forecast AS SELECT sale_date, store_id, product_id, category, region, discount_pct, forecast_units, model_version, created_at FROM workspace.retail_demo.gold_demand_forecast` (the next job run rewrites it). Do **not** re-run `00_setup.sql` on purpose; if it is re-run, confirm `DESCRIBE TABLE` still shows no `forecast_p90` (the placeholder is `IF NOT EXISTS`). Deploy F4 and F6 Phase B.
   - First run only the pipeline (`databricks bundle run retail_pipeline`, the same update as the job's first task). It succeeds (no unresolved-column error), and `gold_stock_cover` has 480 rows, `model_set_run_id` is NULL, and `undefined_reason` is `no_p90_forecast` (or `forecast_stale` if the old forecast is out of date) on every row with stock; rows with `no_p90_forecast` have a non-NULL `days_of_cover` and a real `below_threshold`.
   - Then run `retail_daily`: all three tasks succeed (the first one again on the pre-F4 table). `DESCRIBE TABLE gold_demand_forecast` now shows `forecast_p90` and `model_set_run_id`, and `SELECT COUNT_IF(undefined_reason = 'no_p90_forecast'), COUNT_IF(model_set_run_id IS NULL) FROM gold_stock_cover` gives `0, 0`.
   - This also confirms that `to_json(struct(f.*))` with `get_json_object` resolves in a Lakeflow materialized view on Free Edition (research R16 open item). If it does not, stop and report it; do not switch to direct column references.
4. **Full job.** `databricks bundle validate`, then deploy, then run `retail_daily`. All three tasks succeed. `SELECT COUNT(*), COUNT(DISTINCT stock_date), MIN(forecast_start_date = stock_date + 1) FROM gold_stock_cover` gives `480, 1, true`, and `COUNT_IF(undefined_reason = 'forecast_stale') = 0`.
5. **Shipped alert.** Create the alert from `src/05_stock_cover_alert.sql` (on Free Edition if check 1 succeeded, otherwise on a full workspace if one is available, or record that it was not created). Write the outcome of checks 1 and 5 into the README (FR-018).
6. **Dashboard.** Add dataset 11 and check that the 10 riskiest pairs and their orders are readable in under a minute (SC-005).
7. **Upgrade path: existing workspace without `inventory/`** (plan review warning; research R6). Run it when Phase A is first deployed to a workspace that already runs `retail_daily`, before Phase B; the number only keeps checks 1–6 stable.
   - Before deploying: record `SELECT COUNT(*) FROM workspace.retail_demo.bronze_sales` and confirm `/Volumes/workspace/retail_demo/raw/inventory/` does not exist.
   - Follow the README "Upgrading an existing workspace" order: re-run the F6 `01_generate_data.py` notebook into the volume first; `inventory/` now holds 23 files (or `MONTHS_TO_WRITE` files in the incremental demo).
   - Then deploy the F6 pipeline SQL and run `retail_daily`. `refresh_pipeline` succeeds, `bronze_inventory` and `silver_inventory` have rows, and `bronze_sales` has the same row count as before (the re-written, byte-identical sales files are not re-ingested). If the count grew, stop and report it; the fix returns to planning.
   - Recovery check (optional): if the pipeline SQL was deployed before the generator re-run, the refresh fails on the missing folder; running the generator and then the job again recovers.
