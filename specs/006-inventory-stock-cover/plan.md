# Implementation Plan: Inventory, stock cover and stock-out alerts

**Branch**: `nsandrin-clean` (spec directory `006-inventory-stock-cover`; no new branch. `setup-plan.ps1` reported `BRANCH` as the directory name; the checked-out branch is `nsandrin-clean`) | **Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

The generator gets daily stock per store and product that agrees with sales and with the stock-out mask it already draws. The pipeline gets `silver_inventory` and `gold_stock_cover`, which compares stock with the next 7 days of retail forecast and suggests an order quantity from F4's p90. The feature also ships a tested alert query, a dashboard dataset and documentation. The plan has six parts:

1. **Generator** (`src/01_generate_data.py`):
   - Keep the stock-out mask with the same single random draw. `build_sales` also returns the true units (before corruption), the mask and the expected demand `mu`.
   - A pure `build_inventory` simulates each pair over the stretches of unflagged days between flagged runs:
     - cycle deliveries every 2 to 7 days, drawn from a separate generator `rng([SEED, 6])`;
     - a recovery delivery after each run;
     - an opening stock on day 0, sized separately as the first stretch's anchor; day 0 is a cycle day like any other, so when it is one it also gets a receipt above zero (US1.5, research R2; plan review blocker, repair round 2);
     - order-up-to sizing with 4 days of expected demand as safety;
     - a **look-ahead cap** that ties every buffer to the sales left before the next sell-out day, so the last delivery sells out exactly and is never negative (research R2, review warning 2).
   - Cycle days where no positive delivery is possible are skipped. That is 10 of 90,172 on the seeded data; spec amendment FR-006(a2), research R3.
   - An all-tail stretch gets no receipts at all (review warning 1).
   - On an existing workspace the F6 generator must run into the volume before the F6 pipeline SQL is deployed, so that `inventory/` exists; the README gets an "Upgrading an existing workspace" note (R6, contracts/consumers.md, quickstart §6.7).
   - Output goes to `inventory/inventory_YYYY_MM.csv.gz`. Gzip keeps F1's "26 `*.csv` files" test unchanged; the `mtime` is fixed so the bytes are identical across runs (R1).
   - `main()` moves under `if __name__ == "__main__"` so tests can import the module (R5).
2. **Pipeline** (`src/pipeline/retail_pipeline.sql`):
   - `bronze_inventory` and `silver_inventory` (DROP expectations for a missing key or negative stock, plus a warn-only balance check).
   - A one-row `stock_cover_settings` view: lead time 3 (allowed 1–28, `FAIL UPDATE` outside), threshold 3.0, horizon 7.
   - `gold_stock_cover`: one row per pair for the latest stock date.
     - Cover and order use exact one-decimal sums. Cover is `closing_stock × 7 / forecast_7d_units`, rounded once to 2 decimals, and `below_threshold` applies to the cover as shown (R9).
     - Undefined cases (missing, stale, partial or zero forecast) are values with a reason, never a failed refresh.
     - The forecast is read only through a temporary view `retail_forecast_input` that makes F4's `forecast_p90` and `model_set_run_id` optional. A forecast table written before F4 gives cover and the alert as usual and a NULL order with reason `no_p90_forecast`, never an analysis error (R16, plan review blocker).
     - Retail rows are read through `product_id IS NOT NULL`, which equals F5's `demand_type = 'retail'` and also works before F5 (R6–R9).
3. **Job order** (FR-015, review warning 3):
   - `databricks.yml` adds a third task `refresh_stock_cover`, which refreshes the same pipeline after `demand_forecast`. On the scheduled job, cover is computed against the forecast that starts on latest stock date + 1.
   - `src/00_setup.sql` creates an empty `gold_demand_forecast` placeholder (F4 columns, `IF NOT EXISTS`). On a new workspace the first pipeline update therefore succeeds with reason `forecast_missing` instead of failing before the forecast ever runs (R10).
   - `gold_stock_cover` stays in the pipeline.
4. **Build order** (review warning 3, spec Assumptions "F4 dependency"):
   - Phase A (US1) needs only F1.
   - Phase B (US2–US5) starts after **F4 is merged**, so the code that writes `forecast_p90` and `model_set_run_id` ships first.
   - Merging F4 orders the code, not the table in an existing workspace: a forecast written by the pre-F4 notebook keeps its old columns until F4's notebook runs. R16's column-tolerant read covers that state on every refresh path (scheduled job, manual job, manual pipeline refresh), so the first job run after the upgrade cannot deadlock (R10 point 4).
   - F5 is not required (R11).
5. **Alert** (US4):
   - The new `src/05_stock_cover_alert.sql` lists the pairs with `below_threshold`, plus a `pairs_below_threshold` count column. It is tested locally in DuckDB.
   - The workspace alert is created by hand: it triggers on a count > 0, and an empty result means OK. No secrets.
   - Free Edition: the limitations page does not exclude alerts. The implementation confirms this in a workspace **at the start of Phase B** (quickstart §6.1) and records the result in the README (R12).
6. **Consumers and tests**:
   - Dataset 11 `stock_cover_watchlist` is appended; datasets 1–10 are unchanged.
   - README data model, pipeline, formulas and caveat, run steps; Genie rows and an instruction.
   - New tests: generator inventory on the default seed and the hand-built fixture, and a DuckDB harness for the retail pipeline that reuses F3's SQL reader (R13).

## Technical Context

**Language/Version**: Python 3.11 (CI and ruff target) for the generator and tests; Lakeflow Declarative Pipelines SQL for `retail_pipeline.sql`; Databricks SQL for the dashboard dataset and the alert query; Databricks Asset Bundle YAML for the job.

**Primary Dependencies**: unchanged. NumPy and pandas for the generator; pytest, pytest-cov and DuckDB for the tests; ruff and sqlfluff for lint. No new runtime or test dependency.

**Storage**:
- Volume `/Volumes/workspace/retail_demo/raw/inventory/` (gzip CSV, 23 monthly files).
- Delta tables `bronze_inventory`, `silver_inventory` (streaming), `stock_cover_settings` and `gold_stock_cover` (materialized views).
- `gold_demand_forecast` is read only, with an empty placeholder from `00_setup.sql`.
- `data/inventory/` is committed, generated with the default seed.

**Testing**:
- pytest offline:
  - `tests/test_inventory.py`: default seed plus hand-built fixture arrays.
  - `tests/pipeline/retail_harness.py`, `tests/pipeline/test_stock_cover.py` and `tests/pipeline/test_stock_cover_alert.py`: DuckDB, on the real pipeline SQL and the alert query.
  - A dashboard test for dataset 11 and the unchanged datasets 1–10.
- `ruff check .` and `sqlfluff lint src`.
- Manual workspace checks in [quickstart.md](./quickstart.md) §6. They are not run during planning.

**Target Platform**: Databricks Free Edition serverless (notebook, pipeline, job, SQL warehouse, AI/BI dashboard, Genie, SQL alert to be confirmed); local Python; CI on `ubuntu-latest`.

**Project Type**: synthetic-data generator, SQL pipeline, BI queries and bundle configuration in an existing analytics repository.

**Performance Goals**:
- The inventory build is about 1–2 s per generator run (planning trial on 480 pairs × 699 days). The pre-F6 generator run takes about 2–4 s: F1 measured 4.12 s for both runs (`specs/001-ci-pipeline/tasks.md` T017, line 91) and 7.39 s in its branch review (`specs/001-ci-pipeline/reviews/branch-review-claude-r2.md` line 55).
- New tests add ≤ ~25 s (re-estimated in R15: `tests/test_inventory.py` runs the generator once itself, and F1's two runs also write inventory), so the pytest step stays under its 1-minute timeout and CI under F1's 5 minutes (SC-007). A task measures it; less than about 15 s of headroom is reported as an open item.
- The extra pipeline update in the daily job adds a few minutes on serverless: streaming tables find no new files and the other views see unchanged inputs.

**Constraints**:
- Existing generator outputs are byte-identical (FR-007, SC-003). The new randomness comes only from `rng([SEED, 6])`. The flag is exactly the existing mask.
- F1's tests are unchanged.
- F4's and F5's `gold_demand_forecast` contracts are read, not changed. The placeholder matches F4's columns, and the notebook stays the only writer of rows.
- No secrets, no network or Databricks access in tests.
- Planning stays on `nsandrin-clean`: no commits and no code edits. F1–F5 artifacts, review evidence and dirty files are untouched.

**Scale/Scope**: 12 stores × 40 products × 699 days = 335,520 inventory rows; 480 stock cover rows; 23 inventory files.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is an unfilled template, so it is treated as unapproved and gives no gates. The gates below come from `docs/plan.md` ("How to run each feature", F6 entry, Free Edition check) and from the conventions F1–F5 already accepted.

| Gate | Pre-design | Post-design |
|---|---|---|
| G1 Scope matches `docs/plan.md` F6 (generator stock, `silver_inventory`, `gold_stock_cover`, order quantity from F4 p90, SQL alert < 3 days, dashboard dataset, README) | PASS | PASS: all six parts map to F6 bullets and acceptance criteria |
| G2 Files outside the "Touches" list are justified (FR-015) | n/a | PASS: `databricks.yml`, `src/00_setup.sql`, `src/05_stock_cover_alert.sql`, `genie/genie_space_setup.md`, `data/inventory/`, tests (R10, R12, R14) |
| G3 Free Edition check before starting (`docs/plan.md`) | OPEN | PASS with follow-up: documentation does not exclude alerts (R12); the workspace confirmation is the first Phase B task (quickstart §6.1), before the alert and README work, and the README states the outcome |
| G4 Existing behaviour preserved: F1 tests unchanged, generator bytes identical, datasets 1–10 unchanged, F4/F5 contracts unchanged | PASS | PASS: R1 gzip naming, R4 separate generator, R7 filter, placeholder via `IF NOT EXISTS` |
| G5 Tests offline in CI, no new dependency, CI budget kept | PASS | PASS: R13 harness (DuckDB already pinned), R15 budget |
| G6 Security: no secrets, no new permissions, no new dependency | PASS | PASS: the alert destination is configured in the workspace; the bundle adds a task on an existing pipeline |
| G7 Spec MUSTs satisfiable | FAIL (review warning 2 risk, and the US1.5 cycle rule) | PASS after the R2 look-ahead cap and the FR-006(a2) amendment; the planning trial found 0 violations. FR-012 and the edge case "Forecast without F4 columns" hold on a pre-F4 table through R16 (repair round 1). US1.5 holds on day 0 with the opening stock sized separately; the repair-round-2 re-run found the US1.5 delivery set equal on 480 of 480 pairs, with no spec change (repair round 2) |

No unjustified violation remains. Complexity Tracking lists the two deliberate deviations from the "Touches" list.

## Review warnings addressed (`reviews/specify-review.md`)

| Warning | Resolution |
|---|---|
| 1. An all-tail stretch has no explicit receipt ban | Stated in research R2, data-model V6 and §3, the inventory contract (guarantee 4) and a new spec edge case. It is tested on the fixture ("stretch with no sales between two runs") and on the default seed. |
| 2. Buffer vs exact sell-out vs non-negative receipts | Look-ahead cap `upper_i = S(r_i, end) − stock_i − (remaining deliveries)` (R2). The opening stock is sized the same way, as the first stretch's anchor, separately from any day 0 receipt. Infeasible cycle days are skipped (R3, FR-006(a2)). Trial: 0 negative receipts, 0 zero-size deliveries, 0 rule violations. |
| 3. FR-015 job order, run-id NULL, F4 build order | The job order changes (third task) and `gold_stock_cover` stays in the pipeline, with a placeholder for new workspaces (R10, contracts/job-and-setup.md). Phase B waits for F4, so `model_set_run_id` is NULL only when the forecast is missing or, until F4's notebook rewrites it, when the table still has the pre-F4 shape (R11, R16). |
| 4. Named tools and files | Accepted as named contracts; no change. |

## Plan review findings addressed (`reviews/plan-review.md`, repair round 1)

| Finding | Resolution |
|---|---|
| Blocking: a forecast table without F4 columns would fail the first refresh and deadlock the job | Chosen resolution: a forecast without F4 columns is a value with a reason, never a failure. The pipeline reads the forecast only through `retail_forecast_input`, which takes `forecast_p90` and `model_set_run_id` from `to_json(struct(f.*))`, so a missing column is NULL, not an analysis error. Cover and the alert work; the order is NULL with the new last reason `no_p90_forecast`; the run id is NULL (R16, R8, R10 point 4, R11, data-model §6, contracts/pipeline-tables.md). No file outside the Touches list is added for it, and the spec is not amended (FR-010, FR-012 and the edge case already allow this). Tested offline with a pre-F4 fixture (quickstart §3, §4) and in a workspace on the upgrade path (quickstart §6.3). Open: Free Edition acceptance of the construct is verified in §6.3 (R16 open item). |
| Warn: V8 and the "Delivery days" check must follow R3's drop rule | data-model V8 and quickstart §2 recompute the delivery set with R3's rule (drop the offending day closest to the sell-out day, recompute) and assert every skipped day was infeasible given the kept set; a two-offending-days fixture case checks the order of removal. |
| Warn: Free Edition alert check scheduled last | Moved to the first Phase B task (quickstart §6.1, G3, phase notes). |
| Warn: R15 shared fixture would edit F1's test file | `tests/test_inventory.py` runs the generator itself once and compares with the committed `data/` for byte identity; F1's `runs` fixture stays put. Budget re-estimated to ≤ ~25 s; the measuring task stays (R15; repair round 2 cites F1's measured baseline). |
| Warn: coverage check | Nothing to fix. |

## Plan review findings addressed (`reviews/plan-review.md`, repair round 2)

| Finding | Resolution |
|---|---|
| Blocking: day 0 rules contradict (R2 swapped the day 0 delivery for opening stock; V8, quickstart §2 and US1.5 require a receipt on every listed delivery day) | Option (a), so spec.md and its specify PASS stay valid. Day 0 is a cycle day like any other: when it is a cycle day that R3 keeps, it gets `units_received > 0`. The opening stock is the first stretch's sizing anchor, written only as `opening_stock` and sized separately (over an empty range when day 0 is a delivery: `ceil(SAFETY_DAYS × mu[0])`, capped). R2 now indexes a sequence `r_i` whose anchor is the recovery day or the opening stock, with a proof that every element is ≥ 1 and that the caps hold, flagged day 0 and all-tail first stretches included; R3 treats day 0 as an ordinary droppable cycle day. data-model V8 (with day 0 assertions) and §3, quickstart §2 (a day 0 row and fixture cases "day 0 a cycle day", "day 0 unflagged but not a cycle day", flagged day 0 on a cycle day, all-tail first stretch on a cycle day, day 0 sell-out with 1 and with ≥ 2 units, no flagged day) and contracts/inventory-files.md guarantee 4 now agree. A re-run of the planning trial on the seeded data: 134 day 0 receipts, all above zero; 343 unflagged non-cycle day 0s with no receipt; opening stock positive on 477 pairs; the US1.5 set matches on 480 of 480 pairs; 0 violations. R4 now fixes the vectorized cycle draw the figures depend on. No spec amendment. |
| Warn: plan-1 blocker resolved; keep quickstart §6.3 early | §6.3 is an early Phase B gate, right after `retail_forecast_input` and `gold_stock_cover` are first deployed (phase notes, quickstart §6.3, R16 open item). The live Free Edition check of the R16 construct stays open. |
| Warn: no upgrade path for a workspace without `inventory/` | Rule: re-run the F6 generator into the volume before deploying the F6 pipeline SQL; README note "Upgrading an existing workspace" (R6, contracts/consumers.md), checked in quickstart §6.7, including that `bronze_sales` keeps its row count. A Phase A task. |
| Warn: rounding near the threshold | `below_threshold` applies to the cover as shown, rounded to 2 decimals, and the README paragraph, alert header and table comment say so; `days_of_cover = ROUND(closing_stock × 7 / forecast_7d_units, 2)`, never from the 4-decimal average (R9, data-model §6, contracts/pipeline-tables.md, alert.md, consumers.md; fixture "unrounded 2.996 shows 3.00"). |
| Warn: specify-review warnings | Already resolved in the plan; nothing to change. |
| Warn: R15 ignored F1's timing baseline | R15 and Performance Goals cite F1's 4.12 s (tasks.md T017) and 7.39 s (branch-review-claude-r2.md line 55); the measuring task compares with them. |
| Warn: coverage | Nothing to fix. |

## Spec amendments made during planning

The planning trial showed US1.5 and FR-006 could not hold on 10 cycle days. On those days a positive delivery is impossible: stock must be ≥ 1 the evening before and exactly 0 on the sell-out day. These minimal edits were made to [spec.md](./spec.md), and the specify review should re-check them:

1. **FR-006**: after exception (a), a new exception (a2): "a cycle day in a stretch that ends in a sell-out day gets no delivery when the units sold from that day through the sell-out day are too few for every remaining delivery to be at least one unit while stock stays positive before the sell-out day (for example a cycle day on the sell-out day itself that sells 1 unit, after a day that must end with at least 1 unit)".
2. **US1.5**: after "minus any cycle day that falls on a flagged day or on a tail day after the sell-out day", added ", and minus any cycle day skipped under FR-006(a2) because too few units are sold from it to the sell-out day; every listed delivery has units received above zero".
3. **Edge cases**: two new bullets, "Cycle day too close to the sell-out day to receive anything" (10 of 90,172 in the trial) and "Stretch of unflagged days with no sales before a run (all tail)" (no receipts; review warning 1).

No other requirement, success criterion or assumption changed. Repair round 2 made no spec change: the day 0 fix keeps US1.5 and FR-003 to FR-006 as written.

## Project Structure

### Documentation (this feature)

```text
specs/006-inventory-stock-cover/
├── spec.md              # amended during planning (see above)
├── plan.md              # this file
├── research.md          # Phase 0: R1–R16
├── data-model.md        # Phase 1: entities, rules V1–V11, day states, stock cover states
├── quickstart.md        # Phase 1: validation guide
├── contracts/
│   ├── inventory-files.md
│   ├── pipeline-tables.md
│   ├── alert.md
│   ├── consumers.md
│   └── job-and-setup.md
├── checklists/requirements.md   # from specify (unchanged)
├── reviews/                     # specify and plan reviews and history (unchanged)
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
src/
├── 00_setup.sql                 # + empty gold_demand_forecast placeholder (R10)
├── 01_generate_data.py          # + kept mask, build_inventory, inventory files, __main__ guard (R1–R5)
├── 03_dashboard_queries.sql     # + dataset 11 stock_cover_watchlist (datasets 1–10 unchanged)
├── 05_stock_cover_alert.sql     # new: alert condition query (R12)
└── pipeline/retail_pipeline.sql # + bronze_inventory, silver_inventory, stock_cover_settings, gold_stock_cover
databricks.yml                   # + task refresh_stock_cover after demand_forecast (R10)
genie/genie_space_setup.md       # + two tables, one instruction, one sample question
README.md                        # data model, pipeline, stock cover paragraph, alert, run steps, files
data/inventory/                  # new: 23 inventory_YYYY_MM.csv.gz from the default seed
tests/
├── test_inventory.py            # new: default seed + hand-built fixture (US1)
└── pipeline/
    ├── retail_harness.py        # new: DuckDB harness for retail_pipeline.sql, reusing F3's reader (+ R16 JSON translations)
    ├── test_stock_cover.py      # new: US2, US3, settings, silver expectations
    └── test_stock_cover_alert.py# new: US4 alert query; dataset 11 ordering
```

Not changed: `src/04_demand_forecast.py`, `src/forecast_lib.py`, `src/02_metric_view.sql`, `src/pipeline/crm_pipeline.sql`, `tests/test_generator.py` (F1 tests unchanged, SC-003), `tests/pipeline/pipeline_harness.py` (F3), `.github/workflows/ci.yml`, `pyproject.toml`, the requirements files, the Odoo code, and the F4/F5 contracts.

**Structure Decision**: Keep the existing single-repository layout. Generator logic stays in the one notebook file on the "Touches" list (R5). Pipeline objects stay in `retail_pipeline.sql`. The only new source file is the alert query, which FR-017 requires to be shipped.

## Phase notes for `/speckit-tasks`

- **Phase A** (US1, after F1): generator changes and inventory files, then `data/inventory/`, `bronze_inventory`/`silver_inventory` and their harness tests, then `tests/test_inventory.py` (runs the generator itself; F1's `runs` fixture stays in `tests/test_generator.py`; V8 written against R2's anchors and R3's drop rule, with the day 0 assertions and fixture cases). Measure the CI time against R15's ≤ ~25 s and F1's baseline. The README "Upgrading an existing workspace" note (generator before pipeline SQL) ships with Phase A, and quickstart §6.7 is run when Phase A is first deployed to an existing workspace.
- **Phase B** (US2–US5, after F4 is merged):
  - first, the Free Edition alert availability check in a workspace (quickstart §6.1), so the alert and README tasks know the outcome;
  - settings, `retail_forecast_input` and `gold_stock_cover` with harness tests, including the pre-F4 forecast fixture (R16);
  - **early gate**: deploy them and run the pre-F4 upgrade-path check (quickstart §6.3, R16 open item) before the tasks below build on them; if the column-tolerant read does not resolve on Free Edition, stop and report;
  - the alert query and its tests;
  - `00_setup.sql` placeholder and the `databricks.yml` third task (with `bundle validate`);
  - dataset 11;
  - README and Genie;
  - the remaining manual workspace checks (quickstart §6.2, §6.4–§6.6), including the shipped alert, with the outcome written into the README.
- Each task keeps F1's tests unchanged and the `data/` existing files byte-identical.

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|---|---|---|
| Edits outside the F6 "Touches" list: `databricks.yml` and `src/00_setup.sql` | FR-015 requires same-day forecast on the scheduled job; FR-012 requires the first refresh on a new workspace to succeed | Computing cover in the notebook breaks FR-009; a read-time view still fails on a missing table and needs Free Edition verification (R10) |
| Gzip inventory files instead of plain CSV | F1's test counts exactly 26 `*.csv` files and must pass unchanged (SC-003) | Changing the F1 test violates SC-003; Parquet needs pyarrow (R1) |
