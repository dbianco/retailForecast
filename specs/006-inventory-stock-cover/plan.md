# Implementation Plan: Inventory, Stock Cover and Stock-Out Alerts

**Branch**: `feature/F6-inventory-stock-cover` (spec dir `006-inventory-stock-cover`) | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

## Summary

Extend the synthetic generator with a daily inventory table (closing stock, deliveries, explicit stock-out flag) built
from the sales arrays through a separate RNG stream, so sales stay byte-identical for seed 42. The pipeline adds
`bronze_inventory` and `silver_inventory`. A new job task, run after the forecast, creates the views `replenishment_params`
and `gold_stock_cover` (stock divided by the 7-day average forecast, suggested order from p90 safety stock, `at_risk` flag)
and a SQL alert query reads `gold_stock_cover`. A dashboard dataset 11 presents it.

## Technical Context

**Language/Version**: Python 3.9-compatible (ruff target py39), SQL for Databricks (Unity Catalog, Lakeflow)
**Primary Dependencies**: numpy, pandas (generator); DuckDB (SQL tests, already used); no new dependencies
**Storage**: CSV in volume `raw/inventory/`; Unity Catalog tables in `workspace.retail_demo`
**Testing**: pytest; SQL tested in DuckDB through `tests/sql_harness.py`; ruff and sqlfluff in CI
**Target Platform**: Databricks Free Edition (serverless only, one 2X-Small warehouse)
**Project Type**: Data pipeline plus notebooks (no application code)
**Performance Goals**: generator adds under 10 s for 335,520 rows; cover view returns 480 rows
**Constraints**: sales unchanged for seed 42; no new Python dependency; SQL alerts not confirmed on Free Edition (see research R6)
**Scale/Scope**: 12 stores x 40 products x 699 days = 335,520 inventory rows (about 12 MB CSV)

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template, so it defines no gates. The binding rules are taken
from `CLAUDE.md` instead and all pass:

- English source, comments and test names: planned.
- Do not change injected bad rows in `data/`: inventory is built from clean arrays, bad rows never reach it.
- Retail units never mixed with B2B revenue: cover uses retail `forecast_units` only (FR-016).
- Free Edition limits: no new compute, no outbound connections; the alert is the only unverified item (R6).
- Checks pass in CI: ruff, sqlfluff, pytest with coverage over `odoo/` unchanged.

Post-design re-check: still passing. Recommended follow-up: run `/speckit-constitution` so later features have real gates.

## Project Structure

### Documentation (this feature)

```text
specs/006-inventory-stock-cover/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── inventory_csv.md
│   ├── stock_cover.md
│   └── low_cover_alert.md
└── tasks.md             # created later by /speckit-tasks
```

### Source Code (repository root)

```text
src/
├── generate_data_lib.py        # split build_sales into a simulation step that also returns the stock-out mask; add build_inventory
├── 01_generate_data.py         # write inventory/ and report its row count
├── pipeline/retail_pipeline.sql  # add bronze_inventory, silver_inventory
├── 05_stock_cover.sql          # NEW job task: replenishment_params and gold_stock_cover views
├── 05b_low_cover_alert.sql     # NEW alert query (reads gold_stock_cover WHERE at_risk)
└── 03_dashboard_queries.sql    # add dataset 11, stock_cover
tests/
├── test_inventory_generator.py # NEW: US1 invariants, SC-001, SC-002, SC-007 against data/sales
├── test_stock_cover_sql.py     # NEW: US2, US3, US4 and edge cases in DuckDB
└── sql_harness.py              # extend to run retail inventory SQL and 05_stock_cover.sql
data/inventory/                 # NEW committed sample, regenerated with the generator, ~12 MB CSV (see Scale/Scope); CONTRIBUTING.md gets a one-line pointer
databricks.yml                  # add stock_cover task after demand_forecast; alert resource only if validate accepts it
README.md, genie/genie_space_setup.md  # data model, alert steps, tables
```

**Structure Decision**: keep the existing flat layout. Inventory logic lives in `generate_data_lib.py` (already shared by
the notebook and tests); cover logic is plain SQL because it is a join and a division, and the repo already tests SQL in DuckDB.

## Key design decisions

1. **Stock simulation (D1).** Sequential day-by-day walk per store-product pair with two invariants that keep FR-004
   satisfied by construction:
   - **Day 1 is always a delivery day** (opening stock is non-zero before any sale is drawn), so start-of-series pairs
     whose random phase would otherwise land later do not sell from empty stock.
   - **The day after every stock-out is also a delivery day** (extra delivery, inserted independently of the regular
     3/4/5-day cycle), sized to cover the units that will be sold from that day through the next scheduled delivery plus
     a random buffer, less opening stock, floored at zero. The regular cycle continues unchanged from its original phase.
   On a stock-out day, `closing_stock` and `units_delivered` are both forced to zero (FR-003 wins over FR-005), and the
   day-after delivery restores stock before any further sale lands. On a non-stock-out, non-delivery day,
   `closing = previous + 0 - sold`; on a non-stock-out delivery day, `closing = previous + delivered - sold`. Peeking at
   the generated units is acceptable for synthetic data. Tests assert `closing_stock >= 0` on every one of the 335 520
   rows and `closing = previous + delivered - sold` on every non-stock-out day (US1 Acceptance Scenario 2 plus a new
   identity test).
2. **Sales untouched (D2).** The mask is captured inside the existing sales step with no extra draw from the main RNG. Inventory
   uses `np.random.default_rng([SEED, 1])`. A test compares regenerated sales with the committed `data/sales/` files.
3. **Sales CSV schema unchanged (D3).** The stock-out flag goes in the new inventory file, not in `sales_*.csv`, so existing
   bronze/silver tables and tests are not affected.
4. **Cover built after the forecast (D4).** `gold_demand_forecast` is written by the notebook, after the pipeline, so a
   pipeline view over it would fail on a fresh workspace. A job task after `demand_forecast` creates `gold_stock_cover`
   as a view in the same schema (`workspace.retail_demo.gold_stock_cover`). The spec FR-001 and FR-008 wording is
   amended **in this plan's spec edits** (not deferred), so the plan and the spec agree before `/speckit-tasks`: FR-008
   reads "the pipeline or a scheduled job task after the forecast MUST expose", and FR-001 reads "every day in the
   store × product grid" to match the full-grid inventory (335 520 rows). The one-row-per-pair-per-latest-date contract
   is kept by the view and tested in DuckDB; "view" vs "table" is an implementation choice that the spec does not fix.
5. **Single parameter definition (D5).** `replenishment_params` view holds `cover_horizon_days` 7, `lead_time_days` 7,
   `low_cover_threshold_days` 3. `gold_stock_cover` computes `at_risk`, so the alert query never repeats the threshold (FR-013).
6. **Alert (D6).** The alert query is a file plus README steps. A bundle `alerts` resource is added only if
   `databricks bundle validate` accepts it. A dedicated task in `tasks.md` runs the dry-run check (deploy an
   `alerts` resource against the Free-Edition workspace, observe accept/reject) and records the outcome in `README.md`
   under "First real-env dry-run". **Fallback decided now** (no further branching): if `alerts` are not supported on
   Free Edition, the bundle leaves the resource out, the standalone query `src/05b_low_cover_alert.sql` runs by hand
   from the SQL editor, and the README section "Low-cover alert" says the scheduled alert needs a full workspace. FR-012
   stays covered through the DuckDB test (FR-017) on both paths.
7. **p90 missing handling (D7).** F4's final pipeline guarantees `forecast_p90` on every row of `gold_demand_forecast`
   (plan Design Decision 3 of F4, enforced by `enforce_interval`), so `05_stock_cover.sql` reads the column
   unconditionally — no dynamic branching, no column-list probe. If F4 ever drops the column, the CAST in the view fails
   loud at run time and the follow-up is to fix the view, not to add silent NULL fill-in. One DuckDB test asserts the
   shape against the committed F4-shaped fixture.
8. **Job task shape and dependencies (D8).** `05_stock_cover.sql` runs as a `notebook_task` on a SQL notebook (same
   pattern as `00_setup.sql` under `setup_schema`). It `depends_on: demand_forecast` so the forecast table exists; the
   task does not need a SQL warehouse at run time — Databricks serverless notebook compute executes the DDL directly.
   The alert resource, when added, is the only thing that needs the Free-Edition warehouse, which the workspace already
   has (one 2X-Small).

## Complexity Tracking

No constitution violations. Two spec deviations are listed for the reviewer: D4 (cover is a view created by a job task after the forecast) and D7 (`forecast_p90` is read unconditionally and fails loud if F4 drops it, instead of being filled with NULL).
