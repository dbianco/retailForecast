# Feature Specification: Inventory, stock cover and stock-out alerts

**Feature Branch**: `nsandrin-clean` (spec directory `006-inventory-stock-cover`; no new branch)

**Created**: 2026-12-28

**Status**: Draft

**Input**: User description: "F6. Inventory, stock cover and stock-out alerts. Why: the generator simulates about 1% stock-out days, but there is no inventory data, so the demo can forecast demand but not say what to order. User story: as a replenishment analyst, I want to see each store's stock cover in days against the forecast, so that I can act before products run out. Scope: extend the generator with daily closing stock per store and product, consistent with sales: deliveries every few days. Today the roughly 1% stock-out days are only a random zeroing of units (`rng.random(...) < 0.01` in `01_generate_data.py`) and are not recorded, so the generator must keep that mask and derive stock from it. Zero-sales days that come from ordinary Poisson noise are not stock-outs. Pipeline: `silver_inventory` and `gold_stock_cover` (stock ÷ forecast daily units over the next 7 days). Suggested order quantity: forecast for the lead time plus safety stock from F4's p90, minus stock on hand. A Databricks SQL alert when any store–product pair has less than 3 days of cover. Acceptance: every day flagged as a stock-out by the generator has zero closing stock and zero units sold, and no day shows negative stock; `gold_stock_cover` has one row per store and product for the latest date; the alert fires in a test where stock for one product is set low. Touches `src/01_generate_data.py`, `src/pipeline/retail_pipeline.sql`, new dashboard dataset, README data model." Operator constraints: source is `docs/plan.md` (F6, dependencies F1 and F4) and the current local code on `nsandrin-clean`; accepted designs F2 to F5 (`specs/002` to `specs/005`) are inputs and are not modified; F4 (`specs/004-forecast-prediction-intervals`) is a design dependency (accepted design, not yet implemented code), and F5 (`specs/005-b2b-known-demand`) adds B2B rows to `gold_demand_forecast`; `.specify/memory/constitution.md` is an unfilled template and is not project policy.

## Current State (planning context, not requirements)

This section describes the code as it is today so the plan has a starting point. Tool, file and code names here are context; only the Requirements, Success Criteria and named deliverables below are binding.

- **Generator** (`src/01_generate_data.py`): 12 stores, 40 products, daily sales from 2025-01-01 to 2026-11-30 (699 days, 335,520 store–product–day rows). Units are a gamma–Poisson draw; then `units[rng.random(units.shape) < 0.01] = 0` zeroes about 1% of cells as stock-outs. The mask is not kept and nothing records it. After that, 0.1% of rows (335) are deliberately corrupted (missing store, or negative units) for the pipeline's expectations to drop. Output is byte-identical for the same seed, and F1 tests check this (`tests/test_generator.py`). There is no inventory, delivery or stock data anywhere.
- **Pipeline** (`src/pipeline/retail_pipeline.sql`): `bronze_sales` → `silver_sales` (expectations drop bad rows) → dimensions and gold views. No inventory tables.
- **Forecast** (`src/04_demand_forecast.py`): writes `gold_demand_forecast`, 28 days after the last sale date, one row per store, product and day with `forecast_units`. With F4 (designed, not built) it also has `forecast_p10` and `forecast_p90` per day, with the documented warning not to sum them over several days as an 80% interval. With F5 (designed, not built) it also has `demand_type = 'b2b'` rows with `product_id` NULL, and product-level consumers must filter `demand_type = 'retail'`.
- **Job order** (`databricks.yml`, job `retail_daily`): the pipeline refreshes first, then the forecast notebook runs. A table inside the pipeline that reads `gold_demand_forecast` therefore sees the previous run's forecast, and on a brand-new workspace the forecast table does not exist yet when the pipeline first runs.
- **Dashboard** (`src/03_dashboard_queries.sql`): ten datasets; no stock or replenishment view.
- **Tests**: `tests/test_generator.py` (generator), `tests/pipeline/` (a local SQL harness for the CRM pipeline, no Databricks), CI from F1.
- **Stock-out shape on the seeded data** (read-only check of the current generator, default seed): 3,342 flagged days (0.996% of cells) in 3,309 runs of consecutive flagged days; 3 pairs are flagged on the first day; 1,549 unflagged days have zero sales from noise. A trial of the inventory rules in FR-003 to FR-006 on these exact sales (a scratch script outside the repository, using simple buffer sizing), with a 2 to 7 day cycle per pair, gave 0 negative stock, 0 balance errors, 0 deliveries on flagged days, 0 flagged days with stock, and 3,323 unflagged zero-stock days, all inside a pre-stock-out tail (3,306 sell-out days plus 17 zero-sales days between the sell-out day and the run). This shows the rule set can hold on every pair; the plan still owns the sizing method.
- **Free Edition**: `docs/plan.md` requires confirming that Databricks SQL alerts are available on Free Edition before F6 starts, or stating that the alert needs a full workspace.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Recorded stock-outs and daily stock in the demo data (Priority: P1)

As a replenishment analyst, I want the demo data to include each store's daily closing stock per product, with deliveries every few days and the stock-out days recorded, so that stock figures agree with sales and I can trust what the later views show.

**Why this priority**: Everything else (stock cover, order quantity, alert) is computed from closing stock. Without consistent inventory data there is nothing to show.

**Independent Test**: Run the generator on the default seed and on the small test fixture; check the inventory output against the sales output and the stock-out flag, without running any pipeline.

**Acceptance Scenarios**:

1. **Given** the generator runs with the default seed, **When** inventory is written, **Then** there is exactly one inventory row per store, product and day in the sales period (335,520 rows on demo data), and every day flagged as a stock-out has zero closing stock and zero units sold.
2. **Given** any store–product–day, **When** its inventory row is read, **Then** closing stock is never negative, and closing stock equals the previous day's closing stock plus units received minus units sold.
3. **Given** a day with zero units sold that the generator did not flag as a stock-out (ordinary demand noise), **When** its inventory row is read, **Then** it is not flagged as a stock-out, and its closing stock is positive unless the day is in the pre-stock-out tail (it lies between the sell-out day and the next flagged run, with no sales in between).
4. **Given** the generator ran before F6 with the same seed, **When** it runs with F6, **Then** the existing outputs (stores, products, promotions, sales files, including the 335 bad rows) are byte-identical to before, and two runs with the same seed produce byte-identical inventory too.
5. **Given** any store and product, **When** its delivery days are listed, **Then** they are the pair's regular cycle days (every 2 to 7 days, fixed per pair) plus one recovery delivery on the first unflagged day after each flagged run, minus any cycle day that falls on a flagged day or on a tail day after the sell-out day, and minus any cycle day skipped under FR-006(a2) because too few units are sold from it to the sell-out day; every listed delivery has units received above zero; no delivery arrives on a flagged day or between a sell-out day and its run, and the typical gap between deliveries is the pair's cycle (deliveries are not daily and not only once).
6. **Given** a flagged run that follows unflagged days with sales, **When** the days before it are read, **Then** closing stock reaches exactly zero on the last day with sales before the run (the sell-out day), stays zero on any zero-sales days from there to the run, and is positive on every earlier unflagged day back to the previous delivery.

---

### User Story 2 - Stock cover per store and product against the forecast (Priority: P1)

As a replenishment analyst, I want one row per store and product for the latest stock date, showing stock on hand and how many days it covers at the forecast rate for the next 7 days, so that I can see which products will run out first.

**Why this priority**: This is the user story in `docs/plan.md`. It turns the forecast into an action signal.

**Independent Test**: Load fixture inventory and a fixture forecast into the local pipeline harness, refresh, and check `gold_stock_cover` row counts and values by hand.

**Acceptance Scenarios**:

1. **Given** inventory up to the latest stock date and a forecast that starts the day after it, **When** the pipeline refreshes, **Then** `gold_stock_cover` has exactly one row per store and product (480 rows on demo data) for that latest date, and no rows for earlier dates.
2. **Given** a store–product with 40 units in stock and a forecast of 70 units over the next 7 days, **When** stock cover is computed, **Then** days of cover is 4.0 (40 ÷ (70 ÷ 7)).
3. **Given** a store–product whose forecast over the next 7 days is zero, **When** stock cover is computed, **Then** days of cover is shown as undefined (not infinite, not zero) with a reason, and the pair is not counted as below the alert threshold.
4. **Given** the forecast contains F5's B2B rows, **When** stock cover is computed, **Then** only retail rows (one per store and product) are used, and B2B rows neither add rows nor change any product's cover.
5. **Given** the forecast's first day is not the day after the latest stock date (stale or missing forecast), **When** stock cover is computed, **Then** every row still exists with stock on hand, cover is undefined, and the reason says the forecast is stale or missing; the pipeline refresh does not fail.

---

### User Story 3 - Suggested order quantity (Priority: P2)

As a replenishment analyst, I want a suggested order quantity per store and product, equal to the forecast over the lead time plus safety stock from the high estimate, minus stock on hand, so that I know how much to order, not only that I should.

**Why this priority**: It completes "what to order" from the plan's "Why", but stock cover and the alert already deliver value without it, and it needs F4's high estimate.

**Independent Test**: With a fixture forecast that has known point and high estimates, check the suggested order quantity of a few rows by hand.

**Acceptance Scenarios**:

1. **Given** lead time 3 days, a point forecast of 10, 12 and 8 units, a high estimate of 14, 15 and 11 units for those days, and 20 units on hand, **When** the order quantity is computed, **Then** lead-time demand is 30, safety stock is 10 ((14−10)+(15−12)+(11−8)), and the suggested order is 20 units (30 + 10 − 20).
2. **Given** stock on hand larger than lead-time demand plus safety stock, **When** the order quantity is computed, **Then** the suggested order is 0, never negative.
3. **Given** the forecast is stale or missing for a pair, **When** the order quantity is computed, **Then** it is undefined for that pair, with the same reason as the cover.
4. **Given** a fractional result, **When** it is shown, **Then** the suggested order is rounded up to a whole unit.

---

### User Story 4 - Alert when any product has less than 3 days of cover (Priority: P2)

As a replenishment analyst, I want to be notified when any store–product pair has less than 3 days of cover, so that I act before it runs out without having to open the dashboard every day.

**Why this priority**: It is the "act before products run out" half of the story, and it depends on stock cover (US2).

**Independent Test**: With fixture data where every pair has at least 3 days of cover, the alert condition is not met; set the stock of one product low and the condition is met and names that pair. This runs locally without Databricks.

**Acceptance Scenarios**:

1. **Given** fixture data where every pair has 3 or more days of cover, **When** the alert condition is evaluated, **Then** it does not fire.
2. **Given** the same data with one store–product's stock set so cover is below 3 days, **When** the alert condition is evaluated, **Then** it fires, and the result lists that store and product, its stock, cover and suggested order.
3. **Given** a pair whose cover is exactly 3.0 days, **When** the alert condition is evaluated, **Then** it does not fire for that pair (strictly less than 3).
4. **Given** pairs whose cover is undefined (zero forecast, stale or missing forecast), **When** the alert condition is evaluated, **Then** they do not make it fire.
5. **Given** the workspace is Databricks Free Edition, **When** the README is read, **Then** it states whether the alert can be created there, and if not, that it needs a full workspace; either way the alert's condition query is shipped and tested.

---

### User Story 5 - Stock cover on the dashboard and in the docs (Priority: P3)

As a replenishment analyst, I want a dashboard view of the pairs with the lowest cover and their suggested orders, and a README that explains the new tables, so that I can read the numbers without opening SQL.

**Why this priority**: It presents data that US2 to US4 already produce.

**Independent Test**: Run the new dashboard dataset query on the demo data and check it lists pairs ordered by cover; read the README data model section.

**Acceptance Scenarios**:

1. **Given** `gold_stock_cover` is populated, **When** the new dashboard dataset runs, **Then** it lists pairs with store name, product name, category, stock on hand, days of cover, suggested order and whether they are below the threshold, lowest cover first, with undefined cover listed after the defined ones.
2. **Given** a reader opens the README data model, **When** they look for inventory, **Then** they find the inventory files, `silver_inventory` and `gold_stock_cover`, how cover and order quantity are computed, the threshold, the lead time and the safety stock caveat.

---

### Edge Cases

- **Stock-out on the first day of the period** (3 pairs on the seeded data): opening stock is zero, so the first day has zero closing stock, zero sales and no negative stock; stock recovers with the recovery delivery on the first unflagged day.
- **First days unflagged but only zero sales before a first-week run**: opening stock is zero and those days are a pre-stock-out tail (see FR-003).
- **Consecutive stock-out days**: each flagged day has zero closing stock and no delivery; stock recovers with the recovery delivery on the first unflagged day after the run, which arrives off-cycle when needed.
- **Sell-out day and zero-sales days just before a run**: the last day with sales before a run ends at zero stock; any zero-sales days between it and the run also end at zero stock and are not flagged. These are the only unflagged zero-stock days (FR-005).
- **Unflagged days between two runs with no sales at all**: no delivery, zero stock throughout, not flagged (a pre-stock-out tail with no sell-out day).
- **Zero sales without a stock-out flag, outside a pre-stock-out tail**: ordinary noise; stock stays positive and the day is not a stock-out.
- **Cycle delivery day falls on a flagged day or on a tail day after the sell-out day**: that cycle delivery is skipped; the recovery delivery after the run replaces it, and the cycle continues on its usual days afterwards.
- **Cycle day too close to the sell-out day to receive anything** (FR-006(a2); 10 of 90,172 cycle days in the planning trial on the seeded data): stock must still be at least 1 unit at the end of the day before and exactly 0 on the sell-out day, so a positive delivery there is impossible; that cycle delivery is skipped and the earlier delivery is sized to sell out exactly.
- **Stretch of unflagged days with no sales before a run (all tail)**: no delivery of any kind, cycle or recovery; units received are zero on every day of the stretch.
- **Recovery delivery on the day before or after a cycle day**: allowed; deliveries can then be one day apart. A recovery delivery that falls on a cycle day counts as one delivery.
- **Stock-out on the last day of the period** (6 pairs on the seeded data): the latest closing stock is zero, so cover is 0 days (below the threshold) if the forecast is defined.
- **Deliberately corrupted sales rows** (missing store or negative units): the inventory reflects the true units the generator drew before corruption; the corrupted rows are dropped from `silver_sales` as today, and `silver_inventory` is not affected.
- **Inventory rows with missing keys or negative stock** (should not happen, but the pipeline must be robust): dropped by expectations and counted, like `silver_sales`.
- **Forecast table missing** (first pipeline run on a new workspace, before the forecast notebook has ever run): the refresh still succeeds and cover is undefined with reason "forecast missing".
- **Forecast from the previous run** (the job refreshes the pipeline before scoring): the cover is computed against a forecast whose first day matches the day after the latest stock date, or it is flagged stale; it is never silently computed against the wrong 7 days.
- **Forecast without F4 columns** (F4 not yet built): stock cover and the alert still work; the suggested order quantity requires F4 (see Assumptions).
- **F5 B2B rows present** (`product_id` NULL): excluded from per-product cover and order quantity.
- **Store or product missing from the forecast but present in inventory**: the row exists with cover undefined, reason "no forecast for this pair".
- **Store or product in the forecast but not in inventory**: no row (one row per pair with stock data).
- **Lead time longer than the forecast horizon**: not allowed; the lead time must be between 1 and 28 days.

## Requirements *(mandatory)*

### Functional Requirements

**Generator (inventory data)**

- **FR-001**: The generator MUST keep the stock-out mask it already draws (the about-1% random zeroing of units) and record, for every store, product and day of the sales period, whether that day is a stock-out.
- **FR-002**: The generator MUST write daily inventory per store, product and day: units received, units sold, closing stock and the stock-out flag, as monthly files in a new raw folder next to the sales files.
- **FR-003**: Inventory MUST be consistent with sales: units sold in the inventory equal the units the generator drew for that store, product and day (the sales file value, except for the 335 deliberately corrupted rows, where the inventory keeps the true value); and closing stock = previous closing stock + units received − units sold on every day. Opening stock (the closing stock of the day before the first day) MUST be zero when the first day is flagged or when no units are sold before the pair's first flagged run (the first stretch is all tail, FR-005); otherwise it MUST be positive and is sized like a delivery (FR-006), including the exact sell-out sizing when no delivery comes before the first run's sell-out day.
- **FR-004**: Every day flagged as a stock-out MUST have zero closing stock and zero units sold; no day MAY have negative closing stock; units received MUST never be negative, and MUST be zero on every flagged day and on every pre-stock-out tail day after the sell-out day (a delivery on the sell-out day itself is allowed).
- **FR-005**: Because a flagged day has zero stock and zero sales, the unflagged day before a flagged run must already end at zero stock. The *pre-stock-out tail* of a run is the sell-out day (the last unflagged day with units sold above zero before the run, within the same stretch of unflagged days) plus every unflagged day between it and the run; if that stretch has no sales at all, the whole stretch is the tail. Closing stock MUST be zero only on flagged days and pre-stock-out tail days, and MUST be positive on every other day. Tail days and other zero-sales days from ordinary demand noise MUST NOT be flagged as stock-outs.
- **FR-006**: Each store–product pair MUST receive deliveries on a regular cycle (a cycle length between 2 and 7 days, fixed per pair), with these exceptions: (a) a cycle day that falls on a flagged day, or on a tail day after the sell-out day, gets no delivery; (a2) a cycle day in a stretch that ends in a sell-out day gets no delivery when the units sold from that day through the sell-out day are too few for every remaining delivery to be at least one unit while stock stays positive before the sell-out day (for example a cycle day on the sell-out day itself that sells 1 unit, after a day that must end with at least 1 unit); (b) a recovery delivery, off-cycle if needed, MUST arrive on the first unflagged day after each flagged run, unless that stretch of unflagged days has no sales before the next run (then it is all tail and gets no delivery). Delivery sizes come from the generator's own expected demand (not the model forecast) with enough buffer that stock stays positive until the next delivery, except that the last delivery before a flagged run MUST be sized so stock reaches exactly zero on the sell-out day. Under these rules stock-outs happen only on flagged days.
- **FR-007**: Adding inventory MUST NOT change any existing generator output for the same seed (stores, products, promotions, sales files and their 335 bad rows stay byte-identical), and inventory output MUST itself be byte-identical across runs with the same seed.

**Pipeline**

- **FR-008**: The pipeline MUST load the inventory files into a validated `silver_inventory` table with one row per store, product and day, dropping and counting rows with a missing key or negative stock, as `silver_sales` does.
- **FR-009**: The pipeline MUST produce `gold_stock_cover` with exactly one row per store and product present in `silver_inventory`, for the latest stock date only.
- **FR-010**: Each `gold_stock_cover` row MUST show: stock date, store, product, closing stock, forecast units over the next 7 days, average daily forecast over those days, days of cover (closing stock ÷ average daily forecast), a below-threshold flag, lead time, lead-time demand, safety stock, suggested order quantity, the forecast's model version and run identifier (F4's `model_set_run_id`; NULL until F4 is built, like the inputs of the order quantity), and a reason when cover or order quantity is undefined.
- **FR-011**: "Next 7 days" MUST mean the 7 forecast days immediately after the latest stock date, using retail forecast rows only (one per store and product; F5's B2B rows excluded).
- **FR-012**: Days of cover and the suggested order MUST be undefined, with a reason, when the 7-day forecast is zero, when the pair has no forecast, or when the forecast does not start the day after the latest stock date (stale) or does not exist (missing). In none of these cases MAY the refresh fail.
- **FR-013**: The suggested order quantity MUST equal lead-time demand (sum of the point forecast over the lead-time days) + safety stock (sum over the same days of the high estimate minus the point forecast, from F4's `forecast_p90`) − closing stock, floored at 0 and rounded up to a whole unit.
- **FR-014**: The lead time MUST be one documented, configurable value for all pairs, default 3 days, allowed from 1 to 28.
- **FR-015**: The stock cover MUST be computed against the forecast produced from the same sales data (first forecast day = latest stock date + 1) in a normal scheduled run, not the previous run's forecast; the plan decides how (job order or where the table is computed), and the result MUST hold on the scheduled job. The plan MUST record whether it changes the job order or where `gold_stock_cover` is computed, and justify any file it touches outside the F6 "Touches" list in `docs/plan.md` (for example the job definition).

**Alert**

- **FR-016**: An alert MUST fire when at least one store–product pair in `gold_stock_cover` has defined days of cover strictly less than 3, and its result MUST list each such pair with store, product, stock, cover and suggested order.
- **FR-017**: The alert's threshold MUST be one documented value (3 days) and the alert's condition query MUST be shipped in the repository and tested locally on fixture data, both with no pair below the threshold (no fire) and with one product's stock set low (fires and names it).
- **FR-018**: The feature MUST record whether Databricks SQL alerts are available on Free Edition; if they are not, the README MUST say the alert needs a full workspace and how to create it there. The alert MUST NOT need any secret in the repository; notification goes to the workspace user who creates it unless they choose another destination.

**Dashboard, docs and tests**

- **FR-019**: A new dashboard dataset MUST list store–product pairs by days of cover (lowest first, undefined last) with store name, product name, category, stock, cover, suggested order and below-threshold flag. Existing datasets MUST NOT change.
- **FR-020**: The README data model MUST describe the inventory files, `silver_inventory`, `gold_stock_cover`, the cover and order formulas, the threshold, the lead time, and the caveat that summing the daily high estimate over several days is a conservative buffer, not an 80% interval. `genie/genie_space_setup.md` MUST list the new tables.
- **FR-021**: Automated tests MUST cover FR-003 to FR-007 on the default seed and on the small fixture, and the `gold_stock_cover` and alert rules (FR-009 to FR-017) on fixture data in a local harness, with no Databricks or network access, and run in CI.

### Key Entities

- **Daily inventory record**: one per store, product and day; units received, units sold, closing stock, stock-out flag. Comes from the generator; validated into `silver_inventory`.
- **Stock-out day**: a store–product–day the generator chose to zero (the existing ~1% mask). Has zero sales and zero closing stock. Not the same as a zero-sales day from noise.
- **Delivery**: a units-received event, either on a pair's regular cycle (every 2 to 7 days) or a recovery delivery on the first unflagged day after a flagged run. Never on a flagged day or after a sell-out day before its run.
- **Pre-stock-out tail**: the sell-out day before a flagged run plus any zero-sales unflagged days between it and the run (or a whole unflagged stretch with no sales before a run). Zero closing stock, not flagged, no delivery after the sell-out day.
- **Stock cover row**: one per store and product for the latest stock date; stock, 7-day forecast, days of cover, threshold flag, lead time, lead-time demand, safety stock, suggested order, forecast version and run identifier (NULL before F4), undefined reason.
- **Forecast (input)**: `gold_demand_forecast` retail rows, point forecast and (with F4) high estimate per day; not changed by F6.
- **Stock-out alert**: a condition over stock cover rows (cover < 3 days) with a notification.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the default seed, 100% of flagged stock-out days have zero closing stock and zero units sold, 0 rows have negative stock, and the stock balance (previous + received − sold = closing) holds on 100% of rows.
- **SC-002**: The share of flagged stock-out days stays about 1% of store–product–days (between 0.8% and 1.2% on demo data), and 0 unflagged days have zero closing stock outside a pre-stock-out tail (FR-005). After every flagged run, units received are above zero on the first unflagged day unless that stretch of unflagged days is all tail.
- **SC-003**: Existing generator outputs are byte-identical to the pre-F6 output for the same seed (0 changed bytes), and F1's existing tests pass unchanged.
- **SC-004**: `gold_stock_cover` has exactly 480 rows on demo data (12 stores × 40 products), all for one date: the latest stock date.
- **SC-005**: An analyst can name the 10 store–product pairs at most risk of running out, and how much to order for each, from one dashboard view in under 1 minute.
- **SC-006**: In the local test, the alert condition fires when one product's stock is set low and does not fire otherwise (2 out of 2 cases correct), and pairs with undefined cover never make it fire.
- **SC-007**: The new tests run as part of CI and keep F1's CI run under 5 minutes.

## Assumptions

- **Delivery model**: deliveries follow a fixed cycle per pair (2 to 7 days), plus a recovery delivery after each flagged run, and are sized by the generator from its own expected demand (not from the model forecast) and from the sales it already drew, so stock-outs come only from the recorded mask. The generator knows its own future sales, so it can size the last delivery before a run to sell out exactly; this is a simulation for the demo, not a replenishment policy. The buffer size and the sizing method are left to the plan, bounded by FR-003 to FR-006.
- **Pre-stock-out tail**: a flagged day starts at zero stock and sells nothing, so the stock-out must already have happened by the end of the previous day. The spec models this as an unflagged sell-out day (and, rarely, a few zero-sales days after it) rather than flagging those days, because the flag must stay exactly the existing mask (FR-001, FR-007).
- **Lead time**: one value for all pairs, default 3 days, the same as the alert threshold: a pair with less than 3 days of cover may run out before an order placed today arrives. Per-product or per-store lead times are out of scope.
- **Safety stock**: the sum over the lead-time days of (daily high estimate − point forecast). F4 warns that summing daily p90 values over several days is not an 80% interval; here it is used as a deliberately conservative buffer, and the README says so. A statistical service-level model is out of scope.
- **F4 dependency**: the suggested order quantity requires F4's `forecast_p90` to exist (F4 is designed, not yet built), and the run identifier column in `gold_stock_cover` is NULL until F4 adds `model_set_run_id`. Stock cover and the alert need only `forecast_units` and do not depend on F4. If F6 is built before F4, the order quantity part waits for F4; the plan decides the build order and records it.
- **F5 interaction**: B2B demand is per store and category, not per product, so it is excluded from per-product cover and order quantity. Showing B2B demand next to stock is out of scope.
- **Cover formula**: "stock ÷ forecast daily units over the next 7 days" means closing stock ÷ (sum of the next 7 days' point forecast ÷ 7).
- **Latest date**: the latest stock date is the last day of the sales period (2026-11-30 on demo data); history of cover per day is out of scope (one row per pair for the latest date only).
- **Alert delivery**: Databricks SQL alerts and their notification destinations are configured in the workspace; no email address, webhook or token is stored in the repository. Deploying or running the alert against a live workspace is not part of the automated tests.
- **Out of scope**: purchase orders, supplier data, minimum order quantities and pack sizes, costs of holding stock, writing orders back to Odoo, inventory from Odoo, region-based access to the new tables (F7), and dashboard-as-code (F8).
- **Constitution**: `.specify/memory/constitution.md` is an unfilled template; this spec follows `docs/plan.md` and the accepted F2 to F5 designs instead.
