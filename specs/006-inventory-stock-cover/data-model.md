# Data model: Inventory, stock cover and stock-out alerts (F6)

Phase 1 of [plan.md](./plan.md). Exact column contracts are in [contracts/](./contracts/). This file describes the entities, their relationships, the rules that hold between them and the states a day or a stock cover row can be in.

## 1. Entities and flow

```
generator (in memory)                 volume /Volumes/workspace/retail_demo/raw/
  units[d,s,p]  (true units)  ──┐
  stockout[d,s,p] (kept mask) ──┼─► build_inventory ─► inventory/inventory_YYYY_MM.csv.gz ─► bronze_inventory ─► silver_inventory ─┐
  mu[d,s,p]  (expected demand) ─┘        ▲                                                                                       │
  cycle_days[s,p], phase[s,p] ───────────┘  (rng([SEED, 6]))                                                                     │
                                                                                                                                  ▼
stock_cover_settings (1 row) ──────────────────────────────────────────────────────────────────────────────────────────► gold_stock_cover ─► dataset 11, alert query, Genie
gold_demand_forecast (retail rows: product_id IS NOT NULL; written by 04_demand_forecast.py; placeholder from 00_setup.sql) ─┘
dim_store, dim_product ───────────────────────────────────────────────────────────────────────────────────────────────────┘
```

| Entity | Grain | Where | Key |
|---|---|---|---|
| Daily inventory record | store × product × day of the sales period | inventory files → `bronze_inventory` → `silver_inventory` | (`stock_date`, `store_id`, `product_id`) |
| Stock-out day | a daily inventory record with `is_stockout = true` | same | same |
| Delivery | a daily inventory record with `units_received > 0` | same | same |
| Pre-stock-out tail day | a daily inventory record, unflagged, in a tail (§3) | derived; not a column | same |
| Delivery cycle | store × product: `cycle_days` 2–7, `phase` | generator only (not written) | (`store_id`, `product_id`) |
| Stock cover settings | one row | `stock_cover_settings` | none |
| Stock cover row | store × product, latest stock date only | `gold_stock_cover` | (`store_id`, `product_id`) |
| Forecast (input) | retail: store × product × day; B2B: store × category × day | `gold_demand_forecast` (F4/F5 contracts, unchanged) | F5 guarantee 6 |
| Stock-out alert | condition over stock cover rows | `src/05_stock_cover_alert.sql` + workspace alert | none |

## 2. Daily inventory record

Fields (file and `silver_inventory`; types in [contracts/inventory-files.md](./contracts/inventory-files.md)):

| Field | Meaning |
|---|---|
| `stock_date` | day |
| `store_id`, `product_id` | pair |
| `opening_stock` | closing stock of the previous day; for the first day, the opening stock (FR-003). The opening stock is not a delivery: it is sized separately from any day 0 receipt (research R2) |
| `units_received` | units delivered that day (0 if none) |
| `units_sold` | true units the generator drew for that day (equals the sales file except the 335 corrupted rows, where the sales file is corrupted and the inventory is not) |
| `closing_stock` | `opening_stock + units_received − units_sold` |
| `is_stockout` | the generator's kept stock-out mask (file: `0`/`1`; silver: BOOLEAN) |

Validation rules (generator guarantees, checked by tests; the pipeline re-checks the ones marked *pipeline*):

| # | Rule | Source | Pipeline |
|---|---|---|---|
| V1 | exactly one row per store, product and day of the sales period (335,520 on demo data) | US1.1 | test on `silver_inventory` |
| V2 | `closing_stock = opening_stock + units_received − units_sold`; and `opening_stock` = previous day's `closing_stock` | FR-003 | warn-only expectation `stock_balance_holds` (row form) |
| V3 | `closing_stock ≥ 0`, `units_received ≥ 0`, `units_sold ≥ 0` | FR-004 | DROP expectation `stock_not_negative` (closing stock) |
| V4 | `is_stockout ⇒ closing_stock = 0 ∧ units_sold = 0 ∧ units_received = 0` | FR-004 | test |
| V5 | `closing_stock = 0 ⇒ is_stockout ∨ tail day` (zero only on flagged and tail days) | FR-005 | test (generator) |
| V6 | `units_received = 0` on every tail day after the sell-out day and on every day of an all-tail stretch | FR-004, review warning 1 | test (generator) |
| V7 | after every flagged run, `units_received > 0` on the first unflagged day unless that stretch is all tail | FR-006(b), SC-002 | test (generator) |
| V8 | delivery days (`units_received > 0`) = cycle days ∪ recovery days − flagged days − tail days after the sell-out day − days of all-tail stretches − FR-006(a2) skipped days, where the skipped days are exactly those removed by research R3's rule (see below); day 0 is a cycle day like any other, and the opening stock is not a delivery; typical gap = the pair's cycle | FR-006, US1.5 | test (generator) |
| V9 | `units_sold` = sales file `units_sold` on every row except the 335 corrupted rows; on those, inventory holds the true value | FR-003 | test |
| V10 | `is_stockout` share between 0.8% and 1.2% (3,342 / 335,520 = 0.996% on demo data) | SC-002 | test |
| V11 | missing `store_id`, `product_id` or `stock_date` | FR-008 | DROP expectations `store_present`, `product_present`, `date_present` |

**V8 test, written against research R3 (not against a reading of the FR-006(a2) wording).** For every stretch that ends in a sell-out day `s` (`end = s`), the test computes the expected delivery set independently of the generator:
1. Build R2's sequence. After a run: `D = [a] ∪ {cycle days in (a, end]}`, anchor = the recovery day `a`. In the first stretch (day 0 unflagged, stretch with sales): `D = [opening] ∪ {cycle days in [0, end]}`, anchor = the opening stock at position `r_0 = 0`; day 0 is in the list as element 1 when it is a cycle day. The anchor is never dropped.
2. While some element with 0-based index i ≥ 1 has `S(r_i, end) < k − i + 1` (`k` = length of the list, anchor included; `S` = true units sold from `r_i` through `end`), remove **the offending day closest to `s`** and recompute `k`.
3. The result is `D*`. Its real days (`D*` without the opening anchor: `a` and the kept cycle days after a run; the kept cycle days, day 0 included, in the first stretch) must equal the days with `units_received > 0` in that stretch. In the final stretch (no run after it) nothing is dropped, and its real days are built the same way.

It also asserts that every skipped cycle day `c` really was infeasible given the kept set: `S(c, end) ≤ |{d ∈ D* real days : d > c}| + 1`, that is, adding `c` back alone to `D*` would leave it no positive delivery (for c = 0 the stock before it is the opening stock, which must be ≥ 1).

Day 0 assertions (plan review blocker, repair round 2), on every pair:
- `units_received > 0` on day 0 ⇔ day 0 is unflagged, is a cycle day, its stretch is not all tail, and R3 keeps it. Otherwise `units_received = 0` on day 0, in particular when day 0 is unflagged but not a cycle day.
- `opening_stock > 0` on day 0 ⇔ day 0 is unflagged and the first stretch has sales (FR-003); otherwise it is 0.
- On the seeded data (repair-round-2 trial): day 0 is a cycle day on 134 pairs, all receiving above zero; unflagged but not a cycle day on 343 pairs, all receiving 0; opening stock positive on 477 pairs and 0 on the 3 pairs flagged on day 0. (A day dropped by R3 stays infeasible: days after it were not offending when it was dropped, later passes only remove days, so the count after it is the same in `D*`.) On demo data the skipped total is 10 (planning trial). The fixture case "cycle day on the sell-out day that sells 1 unit" and a case with two offending days in one stretch (only the one closest to `s` dropped first, then recompute) check the order of removal.

## 3. Day states (per pair, per day)

A day is in exactly one state:

| State | `is_stockout` | `closing_stock` | `units_received` | `units_sold` |
|---|---|---|---|---|
| **Flagged** (stock-out day) | true | 0 | 0 | 0 |
| **Sell-out day** (first day of a tail, when the stretch has sales) | false | 0 | ≥ 0 (a delivery on this day is allowed) | > 0 |
| **Tail after sell-out** | false | 0 | 0 | 0 |
| **All-tail stretch day** (stretch before a run with no sales at all) | false | 0 | 0 | 0 |
| **Normal** | false | > 0 | ≥ 0 | ≥ 0 (0 = ordinary noise) |

Order within a stretch of unflagged days followed by a run: Normal… → Sell-out day → Tail after sell-out… → Flagged run. A stretch with no sales: All-tail… → Flagged run. The last stretch of the period (no run after it) is all Normal. The first day may be Flagged (opening stock 0), start an all-tail stretch (opening stock 0, no receipt even on a cycle day), or be Normal or a Sell-out day with a positive opening stock. On day 0 a receipt arrives exactly when day 0 is a cycle day that R3 keeps (US1.5); the opening stock never takes its place. When day 0 is not a cycle day, `units_received = 0` on day 0 and the opening stock covers sales up to the first cycle day (research R2).

Transitions on a day boundary: Flagged → Normal only through a recovery delivery on the first unflagged day (or Flagged → All-tail if the stretch has no sales; or Flagged → Sell-out day if the first unflagged day is itself the last day with sales before the next run, which the recovery delivery sizes to sell out exactly).

## 4. Delivery cycle (generator only)

- `cycle_days ∈ {2,…,7}` and `phase ∈ [0, cycle_days)` per pair, drawn from `np.random.default_rng([SEED, 6])` in two vectorized calls on a stores × products array (`integers(2, 8, size=(12, 40))`, then `integers(0, cycle_days)`; research R4). Day index t (0 = first day of the period) is a cycle day when `(t − phase) mod cycle_days = 0`; day 0 is a cycle day exactly when `phase = 0`.
- Delivery sizes follow research R2 (order-up-to with `SAFETY_DAYS = 4` days of expected demand, look-ahead cap, exact sell-out); infeasible cycle days are skipped (research R3, FR-006(a2)).
- Not written to any file: the analyst sees deliveries as `units_received`.

## 5. Stock cover settings

One row; changing a value means editing one line in `src/pipeline/retail_pipeline.sql` and refreshing.

| Field | Value | Rule |
|---|---|---|
| `lead_time_days` | 3 | integer 1–28 (FR-014); expectation `lead_time_in_range` FAIL UPDATE |
| `cover_threshold_days` | 3.0 | alert threshold (FR-017) |
| `cover_horizon_days` | 7 | fixed by FR-011 ("next 7 days"); kept here so it is named once |

## 6. Stock cover row

One per (`store_id`, `product_id`) in `silver_inventory`, for `stock_date = latest_stock_date` (global `MAX(stock_date)`). Columns in [contracts/pipeline-tables.md](./contracts/pipeline-tables.md). Derivation (research R8, R9):

```
forecast_7d_units        = Σ forecast_units,  sale_date ∈ [latest+1, latest+7]           (DECIMAL(18,1))
avg_daily_forecast_units = forecast_7d_units / 7                                       (DECIMAL(18,4), display only)
days_of_cover            = ROUND(closing_stock × 7 / forecast_7d_units, 2)                 (exact decimals; never from the 4-decimal average)
below_threshold          = COALESCE(days_of_cover < cover_threshold_days, FALSE)          (on the cover as shown, rounded to 2 decimals)
lead_time_demand_units   = Σ forecast_units,                sale_date ∈ [latest+1, latest+lead_time_days]
safety_stock_units       = Σ (forecast_p90 − forecast_units), same days                   (NULL unless every day has forecast_p90)
suggested_order_qty      = CEIL(GREATEST(lead_time_demand_units + safety_stock_units − closing_stock, 0))   (INT)
```

States of a row (`undefined_reason`, first match wins):

| State | Condition | Cover, order, lead/safety sums, `below_threshold` |
|---|---|---|
| `forecast_missing` | no retail forecast rows | NULL, NULL, NULL, FALSE |
| `forecast_stale` | `MIN(sale_date)` of retail rows ≠ latest + 1 | NULL, NULL, NULL, FALSE |
| `no_stock_on_latest_date` | pair has no `silver_inventory` row on the latest date | NULL (and `closing_stock` NULL), FALSE |
| `no_forecast_for_pair` | < 7 forecast days in the 7-day window, or < `lead_time_days` in the lead window | NULL, NULL, NULL, FALSE |
| `zero_forecast` | `forecast_7d_units = 0` | NULL, NULL, NULL, FALSE |
| `no_p90_forecast` | a lead-window day has no `forecast_p90` (forecast table written before F4; research R16) | cover defined, order NULL, lead-time demand defined, safety stock NULL, `below_threshold` computed |
| defined | otherwise | values as above |

`forecast_7d_units` and `avg_daily_forecast_units` are shown whenever the window is complete (also for `zero_forecast`). `model_version` and `model_set_run_id` are taken from the retail forecast rows (one value each, F4 guarantee 2); NULL in the `forecast_missing` state, and `model_set_run_id` is also NULL while the forecast table has the pre-F4 shape. The forecast is read only through `retail_forecast_input`, which makes `forecast_p90` and `model_set_run_id` optional so the refresh never fails on a pre-F4 table (research R16, FR-012).

Worked examples (fixture tests): 40 in stock, 70 over 7 days → cover 4.00 (US2.2). Lead time 3, point 10/12/8, p90 14/15/11, stock 20 → lead demand 30.0, safety 10.0, order 20 (US3.1). Stock 200 on the same forecast → order 0 (US3.2). Cover exactly 3.00 → not below threshold (US4.3). Stock 214, 7-day forecast 500.0 → 214 × 7 / 500 = 2.996, shown as 3.00 → not below threshold (the threshold applies to the cover as shown).

## 7. Relationships to existing tables

- `silver_inventory.store_id/product_id` reference `dim_store` and `dim_product`; `gold_stock_cover` left-joins the dims for names, so a pair whose store or product is missing from the dims still has its row (names NULL) and FR-009's one row per pair holds; on demo data all 480 match (tested).
- `silver_inventory` is independent of `silver_sales` (the corrupted sales rows do not affect it; edge case "Deliberately corrupted sales rows").
- `gold_demand_forecast` is read only; its contract (F4, extended by F5) is unchanged. The placeholder created by `00_setup.sql` has F4's columns and no rows. A table written before F4 (no p10, p90 or run-id columns) is also accepted (research R16).
