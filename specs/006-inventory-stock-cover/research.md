# Research: Inventory, stock cover and stock-out alerts (F6)

Phase 0 of [plan.md](./plan.md). Each item gives a decision, its rationale and the alternatives considered.

Inputs:
- `docs/plan.md` F6 (dependencies F1, F4).
- The current local code on `nsandrin-clean`, including uncommitted F3 work in the working tree: `tests/pipeline/pipeline_harness.py` and the reconcile folders in the generator.
- The accepted designs `specs/004-forecast-prediction-intervals`, a design dependency that is not built yet, and `specs/005-b2b-known-demand`.

The constitution file is an unfilled template and is not used as policy.

**Planning trial.** The delivery rules were tried on the seeded sales with a scratch script outside the repository. It exec'd a read-only copy of `src/01_generate_data.py` in a throwaway virtualenv (numpy 2.5.5, pandas 3.1.2) and changed nothing in the repository. The trial reproduced the spec's figures exactly: 3,342 flagged days and 3,323 pre-stock-out tail days. It then applied R2 to R4 below and found:

| Check | Result |
|---|---|
| Negative closing stock | 0 |
| Flagged days with stock, or with a receipt | 0 |
| Unflagged zero-stock days outside a tail | 0 |
| Tail days with non-zero stock | 0 |
| Opening stock zero | 3 pairs (the 3 pairs flagged on day 1) |
| Deliveries | 92,427 in the first trial; 92,561 in the repair-round-2 re-run with R2's day 0 rule (the difference is exactly the 134 day 0 cycle receipts) |
| Median gap between deliveries | 3 days (mean 3.6) |
| Cycle days kept | 90,162 of 90,172; 10 skipped as infeasible (R3), none of them on day 0 |
| Look-ahead cap (R2) changed a delivery size | 3,237 times (3,240 in the re-run) |
| Pairs below 3 days of cover on the last day | 45 of 480 at R4's 4-day safety level (proxy: closing stock ÷ the generator's mean expected demand over the last 7 days); the same 45 in the re-run |

The trial also checked that `pandas.to_csv(..., compression={"method": "gzip", "mtime": 0})` writes byte-identical files for the same basename (R1).

**Repair-round-2 re-run (day 0, plan review blocker).** A second scratch script, also outside the repository (`python -I`, NumPy 2.0.2 and pandas 2.3.3 from a local virtualenv outside the repository), exec'd a read-only copy of `src/01_generate_data.py` without its final `main()` call, captured `units`, the mask and `mu`, and applied R2 to R4 with the day 0 rule below. It again reproduced 3,342 flagged days, the 10 skipped cycle days and the 45 pairs below 3 days. Day 0 results:

| Check | Result |
|---|---|
| Pairs whose day 0 is a cycle day | 134, all unflagged; all 134 have `units_received > 0` on day 0 (none dropped by R3, none in an all-tail stretch) |
| Pairs whose day 0 is unflagged and not a cycle day | 343; all have `units_received = 0` on day 0 |
| Opening stock | positive on 477 pairs (minimum 4, median 68 units); zero on the 3 pairs flagged on day 0 |
| Day 0 is itself the sell-out day (first run starts on day 1) | 3 pairs, all sell out exactly |
| First stretch all tail | 0 pairs on the seeded data (covered by the fixture, quickstart §2) |
| US1.5 delivery set (cycle ∪ recovery − flagged − tail after sell-out − all-tail − R3 skips) vs the days with `units_received > 0` | equal on 480 of 480 pairs |
| V8 infeasibility assertion on every skipped day | holds on all 10 |
| `lower_i > upper_i`, a delivery ≤ 0, negative stock, a flagged day with stock or a receipt, a receipt on a tail day after the sell-out day, a zero-stock day outside a tail, a missing recovery | 0 each |

The figures depend on the exact form of R4's cycle draw. The vectorized draw in R4 reproduces the first trial's 10 skips and 45 pairs. A per-pair interleaved draw (cycle, then phase, pair by pair) gave other figures (8 skips, 43 pairs) with the same 0 violations, so R4 now fixes the draw form.

---

## R1. Inventory file format and location

**Decision.** Monthly files `inventory/inventory_YYYY_MM.csv.gz`, next to `sales/` in the same output root.
- They are gzip-compressed CSV, written with `compression={"method": "gzip", "mtime": 0}`, so the gzip header carries no timestamp and two runs write identical bytes.
- The months follow the same list as the sales files, including `MONTHS_TO_WRITE`, so the incremental demo holds back inventory together with sales.
- `data/inventory/` is regenerated with the default seed and committed next to `data/sales/` (23 files, about 3 MB compressed). Every existing file under `data/` stays byte-identical. The planning trial regenerated stores, products, promotions and the first and last sales files into a scratch folder and found them byte-identical to the committed `data/` files, so `data/` can serve as the pre-F6 reference for SC-003.

**Rationale.** F1's `tests/test_generator.py::test_runs_are_byte_identical` asserts that a run writes exactly 26 `*.csv` files (`rglob("*.csv")`). SC-003 requires F1's existing tests to pass unchanged, so plain `.csv` inventory files (49 files) would break that test.
- `Path.rglob("*.csv")` does not match `*.csv.gz`.
- Spark's CSV reader (`read_files(..., format => 'csv')`, Auto Loader) and DuckDB's `read_csv` both decompress `.gz` by file extension.
- Gzip also keeps the 335,520-row inventory small in the volume and in git.

**Alternatives considered.**
- *Plain CSV and a change to the F1 count.* Rejected: it violates SC-003 ("F1's existing tests pass unchanged").
- *Parquet.* Rejected: pyarrow is not in `requirements-test.txt`, and the files would be harder to inspect.
- *Writing outside the output root.* Rejected: FR-002 asks for "a new raw folder next to the sales files".
- *A `.txt` extension with CSV content.* Rejected as misleading.

## R2. Delivery sizing: look-ahead with a cap, and day 0 (review warning 2; plan review blocker, repair round 2)

**Decision.** Pairs are simulated one by one over the stretches of unflagged days between flagged runs, using the sales the generator already drew (`units` after the stock-out mask, before row corruption).

For a stretch `[a, b]` followed by a run, the sell-out day `s` is the last day in `[a, b]` with units > 0.
- If no day in the stretch has sales, the whole stretch is tail. It gets **no delivery of any kind**, so units received are 0 on every day of the stretch (review warning 1).
- The final stretch of the period, with no run after it, has no sell-out day: `end = b`. Otherwise `end = s`.

Each stretch is sized as a sequence `r_0, r_1, …, r_{k−1}` whose first element is the **anchor**:
- **A stretch after a run** (`a ≥ 1`): the anchor is the recovery delivery on day `a`, a real receipt. The sequence is `[a] ∪ {cycle days in (a, end]}`, so a recovery that falls on a cycle day counts as one delivery.
- **The first stretch** (`a = 0`, day 0 unflagged): the anchor is the **opening stock**, which is not a receipt. It is written as `opening_stock` on day 0 (the closing stock of the day before the period) and covers sales from day 0. The sequence is `[opening] ∪ {cycle days in [0, end]}`. **Day 0 is a cycle day like any other** (US1.5 has no day 0 exception): when it is a cycle day and R3 keeps it, it receives `units_received > 0` on day 0 *in addition to* the opening stock. When it is not a cycle day, `units_received = 0` on day 0 and the opening stock covers the sales up to the first cycle day.
- For sizing, the anchor's day is `r_0 = a` (after a run) or `r_0 = 0` (opening). So when day 0 is a cycle day, `r_0 = r_1 = 0` and the opening stock covers an empty range of sales before the day 0 receipt.
- The real delivery days of the stretch (the days with `units_received > 0`) are the sequence without the opening anchor: `{a} ∪ kept cycle days` after a run, `kept cycle days in [0, end]` in the first stretch.
- If day 0 is flagged, the opening stock is 0 (FR-003), day 0 has no receipt (FR-004), and the first stretch starts after that run with a recovery anchor. If the first stretch is all tail, the opening stock is 0 and no day of it has a receipt, a cycle day 0 included: FR-005 forces closing stock 0 on every day of it, and with no sales any receipt would leave stock above 0 (also the spec edge case "Stretch of unflagged days with no sales before a run (all tail)").

With `S(x, y)` the units sold from day x to day y (0 when `y < x`), `stock_i` the stock just before element i (`stock_0 = 0`), and `k` the length of the sequence (the anchor counts), element i receives:

```
target_i = ceil( Σ mu[r_i .. next_i − 1] + SAFETY_DAYS × mean(mu[r_i .. next_i − 1]) ) − stock_i     (order-up-to, R4)
lower_i  = S(r_i, next_i − 1) + 1 − stock_i                 (stock stays ≥ 1 until the day before the next element)
upper_i  = S(r_i, end) − stock_i − (k − i − 1)              (look-ahead cap: leaves at least 1 unit for each later element
                                                              and never more than the stretch sells up to the sell-out day)
q_i      = min(upper_i, max(1, lower_i, target_i))          for i < k − 1 in a stretch followed by a run
q_{k−1}  = S(r_{k−1}, end) − stock_{k−1}                    last element before a run: sells out exactly on day s
q_i      = max(1, lower_i, target_i)                        in the final stretch (no run after it, no cap)
```

`next_i` is `r_{i+1}`, or `end + 1` for the last element. `mu` is the generator's own expected demand, the array `build_sales` already computes, not the model forecast. `q_0` is the recovery receipt on day `a`, or the opening stock in the first stretch; every other `q_i` is the receipt on cycle day `r_i`.

**Empty range (opening stock when day 0 is a cycle day).** Then `next_0 = r_1 = 0`, so the opening stock covers no sales: `S(0, −1) = 0` and `lower_0 = 1`. The mean over the empty range is taken as `mu[0]`, so `target_0 = ceil(SAFETY_DAYS × mu[0])`: the store opens with about the safety stock on hand, and the day 0 receipt `q_1` is sized by the same formulas with `stock_1 = q_0`. This is the only place where a range can be empty, because a recovery on a cycle day counts once and the opening is the only element without a day of its own.

**Why this always holds (after R3).** R3 guarantees `S(r_i, end) ≥ k − i + 1` for every i ≥ 1 in a stretch followed by a run. Induction on i with the invariant `stock_i ≤ S(r_i, end) − (k − i)`:
- i = 0: `stock_0 = 0`, and `S(r_0, end) ≥ S(r_1, end) ≥ k` (R3 at i = 1; for k = 1, `S(r_0, end) ≥ u[s] ≥ 1`).
- The invariant gives `upper_i ≥ 1`. And `lower_i ≤ upper_i` ⇔ `S(r_{i+1}, end) ≥ k − i`, which is R3 at i + 1.
- `q_i ≤ upper_i` gives `stock_{i+1} = stock_i + q_i − S(r_i, next_i − 1) ≤ S(r_{i+1}, end) − (k − i − 1)`, the invariant at i + 1. `q_i ≥ lower_i` gives `stock_{i+1} ≥ 1`.
- The last element `q_{k−1} = S(r_{k−1}, end) − stock_{k−1} ≥ 1` by the invariant at k − 1.
- The empty range changes nothing: with `r_0 = r_1 = 0` the same steps hold term by term.

Consequences:
- Every element is ≥ 1, so the opening stock is positive whenever the first stretch has sales (FR-003), and every receipt, day 0 included, is above zero (US1.5, FR-004).
- Stock stays ≥ 1 before `s`, ends at exactly 0 on `s`, and stays 0 on the tail days after it, which have no sales and no receipts. A flagged run then starts and stays at 0.
- In the final stretch there is no cap and `q_i ≥ max(1, lower_i)`, so stock stays ≥ 1 to the last day.
- Closing stock = previous + received − sold by construction (FR-003).
- When no receipt comes before the first run's sell-out day (day 0 not a cycle day, or dropped by R3, and no later cycle day kept), the opening stock is the last element and sells out exactly (FR-003, review warning 2).
- The trials asserted `lower_i ≤ upper_i` on every element and found no violation, with the day 0 rule included in the repair-round-2 re-run.

**Rationale.** The review found that "enough buffer" and "exactly zero on the sell-out day" conflict once an earlier buffer exceeds the remaining sales, which would force a negative last delivery. The cap ties every buffer to the sales left before the next sell-out day, so the last delivery is never negative, and with R3 never zero. The generator knows its own future, which is acceptable for a simulation (spec Assumptions).

**Alternatives considered.**
- *A fixed buffer, with the last delivery = remainder.* Rejected: the remainder can be negative (review warning 2).
- *Clamping the last delivery at 0.* Rejected: stock would not reach 0 on the sell-out day (FR-005) and the flagged day would hold stock (FR-004).
- *Flagging extra days.* Rejected: the flag must stay exactly the existing mask (FR-001, FR-007).

## R3. Infeasible cycle days (spec amendment FR-006(a2))

**Decision.** Before sizing a stretch that ends in a sell-out day, cycle days are dropped while any element of R2's sequence with 0-based index i ≥ 1 has `S(r_i, end) < k − i + 1`. Each pass removes the offending day closest to the sell-out day and recomputes `k`. The anchor is never dropped: the recovery day `a` after a run, or the opening stock in the first stretch. `S(r_0, end) ≥ u[s] ≥ 1`, so the anchor alone is always feasible. Day 0, when it is a cycle day, is element 1 of the first stretch and follows the same rule as any other cycle day: it is dropped only when `S(0, end) < k`, for example when day 0 is itself the sell-out day and sells 1 unit (the opening stock must be ≥ 1, so a positive receipt is impossible; the opening stock then sells out exactly).

**Rationale.** A delivery at `r_i` needs stock ≥ 1 at the end of the previous day (on day 0, the opening stock, which FR-003 requires to be positive) and exactly 0 on the sell-out day. When the units sold from `r_i` to `s` cannot cover that stock plus at least one unit for each delivery from `r_i` on, no positive delivery exists. The plainest case is a cycle day on the sell-out day itself that sells 1 unit.
- The trial found 10 such days out of 90,172 cycle days, the same at every buffer size tried, because the condition depends only on sales and the cycle.
- The spec's US1.5 ("delivery days are the cycle days … minus flagged and tail days") could not hold on those days.
- The spec was amended during planning with exception (a2) in FR-006, matching text in US1.5 and an edge case (see the plan's "Spec amendments" section).

**Alternatives considered.**
- *Zero-unit "deliveries" on those days.* Rejected: a delivery with no units is not a delivery, and the US1.5 test would still fail.
- *Moving the delivery one day earlier.* Rejected: it breaks the fixed cycle with no gain.
- *Changing the cycle per pair until no conflict exists.* Rejected: complex, and it still cannot be guaranteed.

## R4. Cycle length, phase and buffer level

**Decision.**
- A **separate** random generator, `np.random.default_rng([SEED, 6])`, draws per pair `cycle_days ∈ {2..7}` and a phase in `[0, cycle_days)`, in two vectorized calls: `cycle_days = rng6.integers(2, 8, size=(n_stores, n_products))`, then `phase = rng6.integers(0, cycle_days)` (arrays indexed stores × products, in the order of `stores` and `products`). Day t (0 = the first day of the sales period) is a cycle day when `(t − phase) % cycle_days == 0`, so day 0 is a cycle day exactly when `phase = 0` (134 of 480 pairs on the seeded data). This draw form is the one the trials used; the figures in quickstart §2 depend on it.
- The order-up-to safety level is `SAFETY_DAYS = 4` days of expected demand, a module constant.
- No other new random draw is made.

**Rationale.**
- The existing `rng` stream and every existing output stay byte-identical (FR-007). The trial confirmed the existing stream reproduces the spec's mask figures exactly.
- With 4 days of safety, about 45 of 480 pairs (≈ 9%) end the period below 3 days of cover on the proxy, plus the 6 pairs that end on a flagged day with 0 stock. So the alert and the dashboard have a meaningful short list instead of most pairs.
- The levels the trial tried: 3 days gave 259 pairs below 3 days; 5 days gave 11. The plan picks 4.

**Alternatives considered.**
- *Drawing the cycles from the existing `rng` after the sales.* Rejected: same bytes today, but fragile, because any later draw would shift.
- *A percentage buffer (1.5 × cycle demand).* Rejected: 318 of 480 pairs fell below 3 days, which floods the alert.

## R5. Generator structure and testability

**Decision.** Everything stays in `src/01_generate_data.py`, which is on the F6 "Touches" list.
1. The stock-out line becomes `stockout = rng.random(units.shape) < 0.01; units[stockout] = 0`. This is the same single draw, now kept.
2. `build_sales` also returns `units` (true units, before corruption), `stockout` and `mu`.
3. A pure function `build_inventory(units, stockout, mu, cycle_days, phase, dates, stores, products) -> DataFrame` implements R2 and R3 per pair. It holds no I/O and no randomness.
4. `main()` writes inventory after sales.
5. The last line `main()` becomes `if __name__ == "__main__": main()`. Databricks notebooks and `python 01_generate_data.py` both run as `__main__`. Tests can then import the module with `importlib.util.spec_from_file_location` without writing any files.

**Rationale.** FR-021 asks for tests "on the small fixture". Hand-built arrays fed to `build_inventory` are that fixture: a few pairs over about 20 days, covering every edge case in the spec. Today the module runs `main()` on import, so it cannot be imported in a test.

**Alternatives considered.**
- *A new `src/inventory_lib.py`, like `forecast_lib.py`.* Rejected: a file outside "Touches", plus a deployment step (keep it next to the notebook).
- *Testing only through a subprocess.* Rejected: edge cases cannot be forced on seeded data.

## R6. Pipeline tables

**Decision.** All in `src/pipeline/retail_pipeline.sql`; the column contracts are in [contracts/pipeline-tables.md](./contracts/pipeline-tables.md).
- `bronze_inventory`: a streaming table, Auto Loader on `/Volumes/workspace/retail_demo/raw/inventory/`, mirroring `bronze_sales`.
  - **Upgrade path (plan review warning).** A workspace that already runs the daily job has no `inventory/` folder in its volume until the F6 generator runs there, and a streaming `read_files` on a missing or empty folder with only `schemaHints` fails at schema inference. So after the new pipeline SQL is deployed, `refresh_pipeline` would fail and the scheduled job would stop. Rule: **on an existing workspace, re-run the F6 `01_generate_data.py` into the volume before deploying the F6 pipeline SQL.** The README gets an "Upgrading an existing workspace" note with that order (contracts/consumers.md). The re-run rewrites stores, products, promotions and the sales files with the same bytes (FR-007), and Auto Loader, whose default `cloudFiles.allowOverwrites` is false, does not re-ingest files it has already loaded; quickstart §6.7 confirms in a workspace that `bronze_sales` keeps its row count. If the pipeline was deployed first, recovery is the same: run the generator, then re-run the job. The job does not run the generator, so this is a one-time manual step per workspace. Alternatives rejected: an empty `inventory/` folder created by setup does not help (an empty folder fails the same way); a placeholder inventory file would load fake rows into `bronze_inventory`; a batch `read_files` with an explicit schema changes the streaming design that mirrors `bronze_sales`.
- `silver_inventory`: a streaming table. DROP expectations for a missing store, product or date and for negative `closing_stock`, plus a warn-only `stock_balance_holds`.
- `stock_cover_settings`: a one-row materialized view of constants: `lead_time_days = 3`, `cover_threshold_days = 3.0`, `cover_horizon_days = 7`. An expectation `lead_time_in_range` (`BETWEEN 1 AND 28`) uses `ON VIOLATION FAIL UPDATE` (FR-014).
- `gold_stock_cover`: a materialized view. It joins the latest `silver_inventory` date, retail rows of `gold_demand_forecast`, `dim_store`, `dim_product` and the settings.

**Rationale.**
- The settings view gives one documented, configurable value without pipeline parameters (`${…}`). The F3 DuckDB harness fails loudly on `${`, and parameters would add a manual setting for UI-created pipelines.
- `FAIL UPDATE` makes an out-of-range lead time impossible to publish.

**Alternatives considered.**
- *A pipeline `configuration` key.* Rejected for the reasons above.
- *Constants repeated inline.* Rejected: they are not one value.

## R7. Retail filter on `gold_demand_forecast`

**Decision.** `gold_stock_cover` reads forecast rows `WHERE product_id IS NOT NULL`, with a SQL comment saying this is exactly `demand_type = 'retail'`.

**Rationale.**
- F5's guarantee 5 (`product_id IS NULL ⇔ demand_type = 'b2b'`) makes the two filters equivalent.
- `product_id IS NOT NULL` also works before F5, when `demand_type` does not exist.
- F6 depends on F1 and F4, not F5 (`docs/plan.md`), so F6 must not reference a column only F5 adds.
- B2B rows never add rows or change any product's cover (US2.4).

**Alternatives considered.**
- *`demand_type = 'retail'`.* Rejected: it fails if F6 lands before F5.
- *Joining on store and product only.* Rejected: it relies on the NULL join implicitly, which F5's consumers contract asks consumers not to do.

## R8. Forecast freshness and undefined reasons (FR-012)

**Decision.**
- `latest_stock_date = MAX(stock_date)` in `silver_inventory`.
- `forecast_start = MIN(sale_date)` of retail forecast rows.
- The 7-day window is `latest_stock_date + 1 … + 7`; the lead-time window is `+ 1 … + lead_time_days`.

`undefined_reason` is the first that applies:

| Reason | Condition | Cover | Order |
|---|---|---|---|
| `forecast_missing` | no retail forecast rows at all (empty or placeholder table, R10) | NULL | NULL |
| `forecast_stale` | `forecast_start ≠ latest_stock_date + 1` | NULL | NULL |
| `no_stock_on_latest_date` | the pair has no `silver_inventory` row on `latest_stock_date` (dropped by an expectation) | NULL | NULL |
| `no_forecast_for_pair` | the pair has fewer than 7 forecast days in the 7-day window, or fewer than `lead_time_days` in the lead window | NULL | NULL |
| `zero_forecast` | 7-day point forecast sum = 0 | NULL | NULL |
| `no_p90_forecast` | a lead-window day has no `forecast_p90` (forecast written before F4, so the value is absent; R16) | defined | NULL |
| NULL | otherwise | defined | defined |

The table lists one row per pair in `silver_inventory`, so every pair appears even when undefined (FR-009, US2.5).

**Rationale.**
- The refresh never fails: every case is a value, not an error. This includes a forecast table without F4's columns (R16).
- `no_p90_forecast` is last, so it applies only when cover is defined: cover, `below_threshold` and the alert work, and only the order waits for F4 (spec edge case "Forecast without F4 columns", US3.3 for the earlier reasons).
- The window is anchored on the stock date, never on the forecast's own first day, so a stale forecast is flagged instead of silently used (edge case "Forecast from the previous run").

**Alternatives considered.**
- *Cover = 0 or infinity on a zero forecast.* Rejected by US2.3.
- *Dropping undefined pairs.* Rejected by FR-009 and US2.5.

## R9. Arithmetic: cover, order quantity, rounding

**Decision.**
- `forecast_7d_units = SUM(forecast_units)`, cast to `DECIMAL(18,1)`.
- `avg_daily_forecast_units = forecast_7d_units / 7`, stored as `DECIMAL(18,4)` for display only.
- `days_of_cover = ROUND(closing_stock × 7 / forecast_7d_units, 2)`, computed in exact decimals (`CAST(closing_stock AS DECIMAL(18,0)) * 7 / forecast_7d_units`) from the one-decimal 7-day sum, **never** from the 4-decimal `avg_daily_forecast_units` column. That avoids a second rounding step close to the threshold (plan review warning). It is the same value as stock ÷ (7-day forecast ÷ 7) in FR-011; US2.2's 40 × 7 / 70 = 4.00.
- `below_threshold = days_of_cover < cover_threshold_days`, computed on the stored value **as shown, rounded to 2 decimals**; NULL cover gives `FALSE`. So a pair whose unrounded cover is in [2.995, 3.0) shows 3.00 and is not flagged. FR-016's "defined days of cover strictly less than 3" is read on the defined, stored value. The README paragraph "Stock cover and suggested orders", the alert query's header comment and the `gold_stock_cover` table comment say that the threshold applies to the cover as shown, rounded to 2 decimals (contracts/consumers.md, contracts/alert.md, contracts/pipeline-tables.md).
- `lead_time_demand_units = SUM(forecast_units)` and `safety_stock_units = SUM(forecast_p90 − forecast_units)` over the lead window, both as `DECIMAL(18,1)`.
- `suggested_order_qty = CAST(CEIL(GREATEST(lead_time_demand_units + safety_stock_units − closing_stock, 0)) AS INT)`.
- `safety_stock_units` is NULL unless every lead-window day has a `forecast_p90` (read through `retail_forecast_input`, R16); a NULL safety stock gives a NULL order with reason `no_p90_forecast`.

**Rationale.**
- Forecast values have one decimal (F4 contract). Exact decimals keep CEIL from turning a binary-float 20.000000001 into 21, so US3.1's 30 + 10 − 20 = 20 holds exactly.
- The flag on the stored value means the dashboard never shows "3.00 days" flagged or "2.99" unflagged.
- Cover exactly 3.0 is not flagged (US4.3).

**Alternatives considered.**
- *DOUBLE arithmetic.* Rejected for the CEIL hazard.
- *A flag on the unrounded value.* Rejected for the inconsistency above.

## R10. Job order and the missing forecast table (FR-015, review warning 3)

**Decision.**
1. **The job order changes.** `databricks.yml` job `retail_daily` gets a third task `refresh_stock_cover`. It is a `pipeline_task` on the same pipeline, `depends_on: demand_forecast`. The order becomes refresh_pipeline → demand_forecast → refresh_stock_cover.
   - The first refresh still loads the day's files for the forecast. `gold_stock_cover` may then show `forecast_stale` for a few minutes.
   - The second refresh recomputes `gold_stock_cover` against the forecast that starts at latest stock date + 1.
   - The streaming tables find no new files and the other materialized views see unchanged inputs, so the extra update is cheap and idempotent.
   - `gold_stock_cover` itself **stays in the pipeline**, as FR-009 and `docs/plan.md` require.
2. **A placeholder forecast table.** `src/00_setup.sql` adds `CREATE TABLE IF NOT EXISTS workspace.retail_demo.gold_demand_forecast (…)` with F4's column list and no rows. On a brand-new workspace, the first pipeline update, which runs before the forecast notebook has ever run, then resolves the table and publishes `forecast_missing` instead of failing with TABLE_OR_VIEW_NOT_FOUND.
   - Without the placeholder, a failed first update would stop the job before the forecast task, so the forecast would never be created.
   - The notebook's existing `mode("overwrite")` with `overwriteSchema=true` replaces the placeholder unchanged. This is consistent with the F4 and F5 contracts, which keep the notebook as the only writer of rows.
3. **README, manual path.** Step 10 adds "then run the pipeline again so `gold_stock_cover` uses the new forecast".
4. **Existing workspaces (upgrade path).** The placeholder is `IF NOT EXISTS`, so it does not touch a forecast table that the pre-F4 notebook already wrote (`src/04_demand_forecast.py` today writes `sale_date, store_id, product_id, category, region, discount_pct, forecast_units, model_version, created_at`, with no p10, p90 or run id). The pipeline therefore must not need F4's columns to resolve: `gold_stock_cover` reads the forecast only through `retail_forecast_input`, which makes `forecast_p90` and `model_set_run_id` optional (R16). On the first job run after deploying F4 and F6 Phase B together: `refresh_pipeline` succeeds and publishes cover with reason `no_p90_forecast` (or `forecast_stale` if the old forecast is out of date); `demand_forecast`, now F4's notebook, rewrites the table with `overwriteSchema`, adding the F4 columns; `refresh_stock_cover` fills the order. No missing-column deadlock exists, and neither the job nor setup needs a schema-upgrade step.

**Files outside the F6 "Touches" list, justified.**
- `databricks.yml`: the job order (FR-015).
- `src/00_setup.sql`: the placeholder, required by the FR-012 "missing" case on new workspaces. (The pre-F4 upgrade case needs no file outside the Touches list: R16 is inside `retail_pipeline.sql`.)
- `genie/genie_space_setup.md`: named by FR-020.
- `src/05_stock_cover_alert.sql`: the alert's condition query, which FR-017 says must be shipped.
- `tests/…`: FR-021.

**Rationale.** FR-015 requires the scheduled job to compute cover against the same-day forecast. Lakeflow job pipeline tasks refresh the whole pipeline, with no per-table selection in a job task, so a second update is the simplest correct order. Free Edition allows one active pipeline per type, so a separate stock-cover pipeline would compete with the existing one. Two sequential updates of the same pipeline do not.

**Alternatives considered.**
- *Computing `gold_stock_cover` in the forecast notebook.* Rejected: FR-009 says the pipeline produces it.
- *A pipeline-defined `CREATE VIEW` evaluated at read time.* Rejected for now: it would need no job change, but it is a newer pipeline feature that the demo would have to verify on Free Edition, and it still fails at analysis time when the table is missing.
- *A second pipeline.* Rejected: Free Edition's one-active-pipeline limit and more setup.
- *Running the forecast before the pipeline.* Rejected: the forecast trains on `silver_sales`.

## R11. Build order with F4 and F5 (review warning 3)

**Decision.**
- **Phase A** (US1: generator, inventory files, `bronze_inventory`, `silver_inventory`, generator tests) depends only on F1 and may be built at any time.
- **Phase B** (US2 to US5: settings, `gold_stock_cover`, alert, dashboard dataset, README and Genie, the job and setup changes) **starts only after F4 is merged**, so the code that writes `forecast_p90` and `model_set_run_id` exists when Phase B ships.
- F5 is **not** required before or after; R7 keeps F6 correct either way.
- The whole of US3 ships with Phase B. Merging F4 first orders the **code**, but not the **state of the table** in a workspace: a `gold_demand_forecast` written by the pre-F4 notebook stays without F4's columns until F4's notebook runs again. That state is handled by one column-tolerant read (R16), not by a second SQL version: cover and the alert work, and the order is NULL with reason `no_p90_forecast` until the forecast is rewritten.

**Rationale.**
- The spec leaves the choice to the plan ("If F6 is built before F4, the order quantity part waits for F4").
- Building Phase B after F4 keeps US3 complete in one delivery; the only allowance for the table state is R16's single projection, which the harness tests with a pre-F4 fixture.
- `docs/plan.md` already lists F4 as an F6 dependency.
- `model_set_run_id` is NULL in the placeholder case (no rows) and, transiently, while the table still has the pre-F4 shape (R16); after a full job run it is never NULL on real data (quickstart §6).

**Alternatives considered.**
- *Building all of F6 before F4, with NULL order quantities.* Rejected: a long-lived degraded mode and a later migration. R16 handles only the transient table state, with the same SQL.
- *Waiting for F5 too.* Rejected: not needed (R7).

## R12. Alert (FR-016 to FR-018)

**Decision.**
- The new file `src/05_stock_cover_alert.sql` holds the condition query. It selects the pairs from `gold_stock_cover` with `below_threshold`, with store, product, closing stock, days of cover, suggested order and `pairs_below_threshold = COUNT(*) OVER ()`, ordered by cover.
- The alert is created by hand in Databricks SQL. It triggers when the first row's `pairs_below_threshold > 0`. An empty result sets the state to OK. The notification body uses the query result table. The schedule is daily after the job, and the destination is the creating user by default.
- No secret, email address or webhook goes in the repository.
- The alert is not added to `databricks.yml`; resources-as-code is F8's scope.

**Free Edition.**
- The Free Edition limitations page (docs.databricks.com, `getting-started/free-edition-limitations`, read 2026-12-28) does not list Databricks SQL alerts among unsupported features. Its limits are serverless only, one 2X-Small SQL warehouse, one active pipeline per type and 5 concurrent job tasks.
- Alerts run on the SQL warehouse, which Free Edition has.
- No live workspace was used in planning. One implementation task is a manual check: create the alert in a Free Edition workspace and record the result.
- The README states the outcome. If alerts turn out to be unavailable, it says the alert needs a full workspace and how to create it there (FR-018).
- Either way, the query ships and is tested locally.

**Rationale.**
- The local test runs the shipped query in DuckDB on fixture data: no rows means no fire, rows means it fires and names the pair (FR-017, SC-006).
- Undefined cover never fires, because `below_threshold` is FALSE when cover is NULL.

**Alternatives considered.**
- *Alerts in the bundle.* Rejected: F8 scope, and support varies by CLI version.
- *Condition "rows > 0" with no count column.* Kept as an equivalent option in the README, but the count column makes the trigger explicit.

## R13. Local pipeline harness (FR-021)

**Decision.**
- A new `tests/pipeline/retail_harness.py` reuses the SQL reader from F3's `tests/pipeline/pipeline_harness.py`: `strip_comments`, `split_statements`, `translate_body` (with DATEDIFF) and the constraint parser. It does not edit that file.
- It parses `src/pipeline/retail_pipeline.sql`. `read_files` statements (bronze and dims) are replaced by fixture tables.
- A `STREAMING TABLE … FROM STREAM (x)` with DROP expectations becomes `CREATE TABLE … AS SELECT … FROM x WHERE <all DROP predicates>`, so `silver_inventory`'s real expectations are exercised. Warn-only and `FAIL UPDATE` predicates are evaluated and reported (`violations()`).
- Materialized views become tables in file order.
- `gold_demand_forecast` and the dims are fixture tables.
- The alert query file runs as-is.
- F6's SQL uses only constructs both engines accept: `date + 1`, two-argument `DATEDIFF` (translated), `COUNT_IF`, `GREATEST`, `CEIL`, `DECIMAL` casts, window `COUNT(*) OVER ()`, and `CREATE TEMPORARY VIEW` (already handled by F3's reader).
- R16's column-tolerant read needs two explicit translations in `retail_harness.py` (not in F3's file): `struct(<alias>.*)` becomes `<alias>` (DuckDB turns a table alias into a struct of the row) and `get_json_object(` becomes `json_extract_string(` (DuckDB's bundled JSON functions; DuckDB's `to_json` keeps NULL fields as JSON `null`, which extracts to NULL just as Spark's omitted field does). The harness runs `gold_stock_cover` on a forecast fixture with F4's columns and on one with the pre-F4 column list.

**Rationale.**
- It tests the real pipeline SQL rather than a copy.
- It needs no Databricks and no network.
- Only DuckDB, already in `requirements-test.txt`, is used. No new dependency.

**Alternatives considered.**
- *Extending `pipeline_harness.py`.* Rejected: it is F3's file, and F3's golden tests depend on it.
- *A standalone copy of the parser.* Rejected: duplicated code.

**Risk.** The harness depends on F3's helpers, which exist in the working tree but are not committed. If F3 changes their names, the import is the single place to adapt.

## R14. Dashboard, README and Genie (FR-019, FR-020)

**Decision.**
- **Dataset 11 `stock_cover_watchlist`**, appended to `src/03_dashboard_queries.sql`. Datasets 1 to 10 are byte-unchanged.
  - Columns: store name, product name, category, closing stock, days of cover, suggested order, below threshold, undefined reason.
  - Order: `days_of_cover IS NULL, days_of_cover, store_id, product_id`.
  - Widgets: a table, plus a counter of pairs below the threshold.
- **README**:
  - Data model: an inventory files row and a bullet on deliveries and stock-outs.
  - Pipeline table: three rows.
  - A short "Stock cover and orders" paragraph: formulas, the 3-day threshold (applied to the cover as shown, rounded to 2 decimals), the 3-day lead time and where to change it, and the safety-stock caveat (summing daily p90 is a conservative buffer, not an 80% interval).
  - Run steps: setup placeholder, second pipeline run, alert creation, the Free Edition outcome.
  - An "Upgrading an existing workspace" note: re-run the F6 generator into the volume before deploying the F6 pipeline SQL (R6).
  - "ten datasets" becomes "eleven".
- **Genie**: table rows for `silver_inventory` and `gold_stock_cover`, plus an instruction bullet (cover is for the latest date only; undefined reasons; order quantity is a suggestion).

**Alternatives considered.** A dashboard JSON: rejected, F8 scope.

## R15. CI budget (SC-007)

**Decision.** CI is unchanged; new tests are picked up by `pytest`.
- `tests/test_inventory.py` runs the generator **itself**: one subprocess run into its own temp folder in a module-scoped fixture, plus in-process calls of `build_inventory` on the hand-built arrays. It does not import or share the `runs` fixture of `tests/test_generator.py`, which stays a module fixture in that F1 file (moving it to a conftest would edit an F1 test file, which plan.md and SC-003 forbid).
- Byte identity is checked with that single run: the fresh inventory files, stores, products, promotions and the 23 sales files are compared byte for byte with the committed `data/` files (R1). Because `data/inventory/` is itself generated with the default seed, this also proves the inventory is deterministic across runs, so no second run is needed.
- Re-estimated added time: the two existing F1 runs each also build and write the inventory (about 1–2 s build plus the 23 gzip writes, so about 2–5 s for both), one extra full generator run for `test_inventory.py`, the checks on 335,520 rows (about 1–2 s) and the DuckDB harness tests (a few seconds). Budget: **≤ ~25 s added**, replacing the earlier ≤ ~15 s, which assumed the F1 runs could be shared.
- **F1 baseline for the pre-F6 generator** (plan review warning). F1 already measured it: `specs/001-ci-pipeline/tasks.md` T017 (line 91) records `29 passed in 4.64s`, with the slowest item `4.12s setup tests/test_generator.py::test_runs_are_byte_identical` (both generator runs), and `specs/001-ci-pipeline/reviews/branch-review-claude-r2.md` line 55 records `29 passed in 8.19s`, generator setup 7.39 s (that setup also hashes `data/` twice). So one pre-F6 generator run takes about 2–4 s, and the extra run adds about that much plus its inventory build. The ≤ ~25 s budget is realistic against the 1-minute pytest step (`.github/workflows/ci.yml`, `timeout-minutes: 1`).
- An implementation task measures the real added time with `--durations`, compares it with the F1 baseline above (4.12 s and 7.39 s for the two pre-F6 generator runs), and records it against the 1-minute pytest step timeout and F1's 5-minute job budget. If the measurement leaves less than about 15 s of headroom under the 1-minute step, the task stops and reports it as an open item; changing the CI timeout or F1's tests is not in F6's scope.

**Rationale.** Sharing F1's fixture would save one generator run but needs an F1 test edit. A second, independent run is the simplest design that keeps F1 unchanged.

**Alternatives considered.**
- *Marking the default-seed inventory checks as slow and skipping them in CI.* Rejected: FR-021 requires them in CI.
- *Moving `runs` from `tests/test_generator.py` to a shared conftest.* Rejected: it edits an F1 test file (SC-003).
- *Two runs in `test_inventory.py` for byte identity.* Rejected: the comparison with the committed `data/inventory/` proves the same with one run.

## R16. Forecast table without F4 columns (plan review blocker; FR-012, spec edge case "Forecast without F4 columns")

**Problem.** Merging F4 before Phase B orders the code, not the table. An existing workspace whose `gold_demand_forecast` was written by today's `src/04_demand_forecast.py` (columns `sale_date, store_id, product_id, category, region, discount_pct, forecast_units, model_version, created_at`) keeps that shape until F4's notebook rewrites it. The `00_setup.sql` placeholder is `CREATE TABLE IF NOT EXISTS`, so it does not add columns to that table. If `gold_stock_cover` named `forecast_p90` or `model_set_run_id` directly, the first `refresh_pipeline` after deployment would fail at analysis, `demand_forecast` would never run, and the scheduled job would fail every day: the same deadlock R10 prevents for a missing table, here for missing columns. That would break FR-012 ("In none of these cases MAY the refresh fail") and the spec edge case "stock cover and the alert still work; the suggested order quantity requires F4".

**Decision.** A forecast without F4 columns is a value with a reason, never a failure.
- The pipeline reads `gold_demand_forecast` only through a temporary view `retail_forecast_input` (contracts/pipeline-tables.md). It names only the pre-F4 columns directly and reads `forecast_p90` and `model_set_run_id` with `get_json_object(to_json(struct(f.*)), '$.<name>')`, which yields NULL when the column is absent.
- `gold_stock_cover` then computes cover and `below_threshold` as usual. When any lead-window day of a pair has no `forecast_p90`, `safety_stock_units` and `suggested_order_qty` are NULL with `undefined_reason = 'no_p90_forecast'` (last in the R8 order, so it applies only when cover is defined). `model_set_run_id` is NULL.
- Upgrade sequence on the scheduled job: first task succeeds with `no_p90_forecast` or `forecast_stale`; `demand_forecast` (F4) rewrites the table with `overwriteSchema`, adding the F4 columns; `refresh_stock_cover` fills the orders. Quickstart §3 tests this offline with a pre-F4 fixture and §6 checks it in a workspace.
- No file outside the F6 Touches list is needed for this case; `databricks.yml` and `00_setup.sql` change only as R10 already states. The spec is not amended: FR-010 already allows a NULL run id before F4, FR-012 and the edge case are met as written.

**Rationale.**
- It covers every path that refreshes the pipeline (the scheduled job, a manual job run and a manual pipeline refresh from the UI), not only the job.
- It keeps the single pipeline SQL; the tolerance is one projection, tested on both table shapes.
- It does not write to `gold_demand_forecast`, so the F4 and F5 contracts (the notebook is the only writer) stay intact.

**Alternatives considered.**
- *An idempotent column-add step in `00_setup.sql`.* Rejected: setup is "Run once", so an existing workspace would not re-run it on upgrade, and it would make setup write to a table the F4/F5 contracts reserve for the notebook.
- *A schema-upgrade task before `refresh_pipeline` in the job.* Rejected: a new file and a new task outside the Touches list, and a manual pipeline refresh from the UI would still fail.
- *Narrowing the edge case with a README upgrade step ("run the forecast notebook before the pipeline").* Rejected: R16 meets the spec as written, so no amendment is justified.

**Open item (recorded, not resolved in planning).** That `to_json(struct(f.*))` with `get_json_object` resolves in a Lakeflow materialized-view definition on Free Edition serverless was not verified in a live workspace (none was used in planning); it is standard Spark SQL. Quickstart §6.3 checks it, as an **early Phase B gate**: right after `retail_forecast_input` and `gold_stock_cover` pass their harness tests and are first deployed, before the alert, dashboard, README and Genie tasks build on them, not at the end of Phase B. If it fails there, the implementer stops and reports it, and the fix returns to planning; the implementation must not switch to direct column references.
