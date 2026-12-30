# Feature Specification: B2B contracts as known future demand in the forecast

**Feature Branch**: `nsandrin-clean` (spec directory `005-b2b-known-demand`; no new branch)

**Created**: 2026-12-28

**Status**: Draft

**Input**: User description: "F5. B2B contracts as known future demand in the forecast. Why: Odoo knows about contracts that start next month, but the forecast only learns from past retail sales. A won hotel contract for household products is future demand the model ignores. User story: as a store manager, I want won B2B contracts included in my store's forecast, so that I order enough for new business customers. Scope: define how a won contract turns into daily units (monthly value ÷ average price of the contract's category ÷ days in the month, starting on the close date) and document the assumption; opportunity names already carry the category ('…: Dairy monthly supply') but only as text, so make it structured (for example a category tag) and add a contract start date in the seed script, and bring both in through the extractor; new feature `b2b_known_units` per store, category and day in `forecast_lib.py`, and a separate B2B line in `gold_demand_forecast`; backtest comparing the forecast with and without the B2B feature. Acceptance: the forecast for a store with a contract won in the forecast period is higher than the same forecast without it, by roughly the contract's daily units; the backtest error does not get worse for stores without B2B contracts; the design decision on how to represent the category in Odoo (tag, product line, or custom field) is recorded, including why a custom module was or wasn't used. Touches `odoo/seed_odoo_crm.py`, `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, `src/forecast_lib.py`, `src/04_demand_forecast.py`." Operator constraints: source is `docs/plan.md` (F5) and the current local code on `nsandrin-clean`; accepted designs F2 (`specs/002-reliable-odoo-extractor`), F3 (`specs/003-detect-odoo-deletes`) and F4 (`specs/004-forecast-prediction-intervals`) are inputs and are not modified; F4 is a design dependency (accepted design, not yet implemented code); `.specify/memory/constitution.md` is an unfilled template and is not project policy.

## Current State (input for planning)

Observed in the local code, not requirements:

- The Odoo seed script creates 12 store tags on opportunities ("S04 Nueva Cordoba"), 7 industry tags on companies and ~700 opportunities between Jan 2025 and Nov 2026 (as-of date 2026-11-30, the same last day as the sales data). Each opportunity's product category (Beverages, Snacks, Dairy, Household, Personal Care) exists only inside its name ("<customer>: Dairy monthly supply"). `expected_revenue` is the expected monthly contract value in USD. Won opportunities get `date_closed` = decision date; there is no contract start date, end date or term.
- The extractor reads `crm.lead` with a fixed field list (name, partner, team, salesperson, stage, `tag_ids`, `expected_revenue`, probability, `won_status`, active, lost reason, `date_open`, `date_deadline`, `date_closed`, city, create/write dates) and reads `crm.tag` names. F2 added retries, structured logging and per-model watermarks; F3 added id-snapshot reconciliation that removes deleted opportunities from silver.
- The CRM pipeline maps store tags to stores (`dim_crm_tag.store_id` parsed from the tag name), publishes `gold_crm_opportunities` (store, region, status, monthly value, closed date) and `gold_store_b2b_monthly` (won/lost counts and new monthly contract value per store and month). No category column exists anywhere in the CRM tables.
- The retail data generator does not simulate B2B deliveries: historical retail sales contain no B2B demand.
- The forecast library builds a store × product × day panel and trains one global retail model; every sales feature looks back at least 28 days; promotions are the only known-future input today. The forecast notebook backtests on the last 28 days, registers the model and overwrites `gold_demand_forecast` (store × product × day, `forecast_units`). F4's accepted design adds `forecast_p10`, `forecast_p90`, per-model versions and a run id to that table and changes dashboard dataset 5.
- Products belong to 5 categories (8 products each) with a list price; sales rows carry the realized unit price, discount and net revenue.
- Consumers of `gold_demand_forecast`: `src/03_dashboard_queries.sql` (datasets 5 and 6), `genie/genie_space_setup.md`, `README.md`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Won contracts raise my store's forecast (Priority: P1)

A store manager opens the forecast for their store. A hotel served by the store signed a household-products contract worth 8,500 USD a month starting on December 1. For each day the contract is active in the forecast horizon, the forecast shows a separate B2B line for the store and the Household category with the contract's daily units, next to the unchanged retail forecast, and the store's total for Household is the retail forecast plus the B2B line. The manager orders enough for the new business customer.

**Why this priority**: This is the reason for the feature; without it the known demand is invisible to ordering.

**Independent Test**: Using a hand-made set of won contracts and the fixture sales data, run the forecast with and without contracts and confirm that, for the store and category with a contract, the total differs by exactly the contract's daily units on each active day, and that nothing else changes.

**Acceptance Scenarios**:

1. **Given** a won contract for store S, category C, monthly value V, start date D, and an average category price P, **When** the forecast runs, **Then** for every forecast day d ≥ D on which the contract is active, the B2B line for (S, C, d) equals V ÷ P ÷ (days in the month of d), summed over all active contracts for (S, C).
2. **Given** the same data with and without that contract, **When** both forecasts are compared, **Then** the total forecast for store S and category C on the contract's active days is higher by the contract's daily units (within rounding to one decimal), and the forecast for every other store, category and day is identical.
3. **Given** a contract whose start date is after the forecast horizon, or whose end date is before it, **When** the forecast runs, **Then** it contributes no B2B units.
4. **Given** the retail rows of the forecast, **When** the feature is released, **Then** their values (point and, once F4 is in place, low and high estimates) are unchanged compared with a run without the feature on the same data.
5. **Given** a contract that starts mid-month or spans a month boundary, **When** the forecast runs, **Then** each active day uses the number of days of its own month, so a full month adds up to the contract's monthly value ÷ P.

---

### User Story 2 - Category and start date are structured data from Odoo (Priority: P1)

A data engineer needs each won contract's product category and start date as fields, not as text in the opportunity name. The salesperson records the category and the contract start date on the opportunity in Odoo; the seed script creates demo opportunities with both; the extractor brings both into the lakehouse; the CRM pipeline exposes them on the opportunity tables.

**Why this priority**: Story 1 cannot be computed reliably without structured category and start date; parsing names breaks on any wording change.

**Independent Test**: Seed a fresh Odoo database, run the extractor and the pipeline, and confirm every seeded opportunity has a category from the product catalog and every won opportunity has a contract start date, matching what the seed script wrote.

**Acceptance Scenarios**:

1. **Given** a freshly seeded Odoo database, **When** the extractor and pipeline run, **Then** every opportunity in the CRM gold table has a category that matches the category in its name and is one of the 5 product categories, and every won opportunity has a contract start date on or after its close date.
2. **Given** the seed data, **When** a reviewer inspects it, **Then** at least one store has a won contract active during the forecast horizon that starts inside the horizon, and at least one store has no contract active during the forecast horizon.
3. **Given** a salesperson changes the category or start date on an opportunity in Odoo, **When** the next incremental extract and pipeline run finish, **Then** the lakehouse shows the new value.
4. **Given** the decision on how the category and the start date are represented in Odoo, **When** a reviewer looks for it, **Then** it is recorded with the options considered (tag, product line, custom field), the choice, and why a custom Odoo module was or wasn't used.
5. **Given** the F2 retry/watermark behavior and the F3 reconciliation, **When** the extractor brings in the new data, **Then** both keep working as specified; an opportunity deleted in Odoo stops contributing B2B units after reconciliation removes it.

---

### User Story 3 - Proof that the B2B line helps and does no harm (Priority: P2)

Before trusting the B2B line, the data scientist wants the backtest to compare the forecast with and without it, so the effect on stores with contracts is visible and stores without contracts are shown to be unaffected.

**Why this priority**: It is an acceptance criterion, but the forecast is usable once Stories 1 and 2 exist.

**Independent Test**: Run the backtest on the fixture data with a hand-made contract for one store and confirm the comparison reports error with and without B2B for all stores, stores with contracts and stores without, and that the last group is identical.

**Acceptance Scenarios**:

1. **Given** the backtest holds out the last 28 days, **When** it runs, **Then** it uses only contracts known at the backtest cutoff (won on or before the cutoff) and computes B2B units with category prices from data up to the cutoff.
2. **Given** the backtest, **When** it finishes, **Then** WAPE and bias with and without B2B units are recorded for all stores, for stores with at least one contract active in the test window and for stores without, together with the number of contracts used and excluded, in the same tracked run as the existing backtest metrics.
3. **Given** stores without contracts active in the test window, **When** the comparison is made, **Then** their error with B2B equals their error without B2B.
4. **Given** historical retail sales contain no B2B deliveries, **When** the comparison is reported, **Then** the report says that the error for stores with contracts is measured against retail-only actuals and is expected to show over-forecast equal to the B2B units, so readers do not read it as model degradation.

---

### User Story 4 - Planners and Genie see the B2B line (Priority: P3)

A planner using the dashboard or Genie can tell retail and B2B demand apart and see totals that include B2B. Genie answers "How much Household demand does Cordoba Shopping have next week, including business contracts?" using the B2B line.

**Why this priority**: Useful, but depends on Stories 1–3 and only needs consumer updates.

**Independent Test**: Run every existing dashboard dataset and Genie sample question against a forecast table that holds B2B rows and confirm each returns the documented result (retail-only or retail plus B2B, as stated for that consumer).

**Acceptance Scenarios**:

1. **Given** the forecast table holds B2B rows, **When** existing dashboard datasets run, **Then** each returns results, none double-counts or silently drops B2B units, and each states whether it shows retail only or retail plus B2B.
2. **Given** the Genie setup document, **When** a reviewer reads it, **Then** it describes the B2B line, how it is computed, that it is aggregated per store, category and day (no customer identity), and includes at least one sample question about B2B demand.

### Edge Cases

- **Several contracts for the same store and category**: their daily units add up on the B2B line.
- **Contract won without a store tag, without a category, or with a category not in the product catalog**: it contributes no units; the run counts and reports such contracts so they can be fixed in Odoo.
- **Won contract with no start date** (for example, records created before this feature): the start date defaults to the close date, as in `docs/plan.md`; the run counts how many used the default.
- **Start date before the close date**: units start on the close date (demand cannot be known before the contract is won); counted and reported.
- **Lost, open or archived opportunities**: contribute nothing; only won opportunities that are not deleted in Odoo count. A won contract later marked lost or deleted stops contributing on the next run.
- **Contract end**: a contract with an end date (or term) stops contributing after its last day; a contract without one is treated as active through the whole horizon.
- **Category with no sales in the price window** (no average price): fall back to the category's average list price; if that is also missing, the contract contributes nothing and is reported. A zero or negative price is never used.
- **Zero or missing monthly value**: contributes nothing.
- **Days in month**: February (28 or 29 days) and 30/31-day months each use their own day count.
- **Store tag points to a store not in the store dimension**: contributes nothing; reported.
- **Lakehouse already holds opportunity extracts from before this feature**: those versions lack the new fields; the change must state how existing data gets the new fields (for example a one-time full re-extract), without moving F2 watermarks incorrectly.
- **Future contracts known in production but not at backtest cutoff**: excluded from the backtest (no leakage), included in the production forecast.
- **F4 not yet implemented when F5 is built**: the B2B line still works with the point forecast only; when F4's columns exist, the B2B line fills them as specified in FR-017.

## Requirements *(mandatory)*

### Contract to daily units

- **FR-001**: The daily B2B units of a won contract for a store, category and day MUST be: monthly contract value (USD) ÷ average price per unit of the contract's category (USD) ÷ number of days in that day's month, for every day from the contract start date through its end (or through the forecast horizon when it has no end). This rule and its assumptions (steady daily consumption, every category unit valued at the category average price, contract value fully converted into units of that one category, all fulfilled from the serving store) MUST be documented in the README.
- **FR-002**: The average category price MUST be the average realized net price per unit (net revenue ÷ units sold) of that category across all stores over the last 28 days of actuals before the forecast start (for the backtest: before the backtest cutoff), with the category's average list price as fallback. The window and fallback MUST be logged with the run.
- **FR-003**: The contract start date MUST come from the structured start date on the opportunity; if missing, the close date is used. Units never start before the close date.
- **FR-004**: Only opportunities that are won, carry a store and a catalog category, have a positive monthly value and are not removed by F3 reconciliation MUST contribute. Every won contract that is excluded MUST be counted per reason in the run output.
- **FR-005**: The forecast library MUST provide `b2b_known_units` per store, category and day as a function that runs without Databricks, so it can be unit tested on hand-made contracts and the fixture dataset.

### Odoo data: category and start date

- **FR-006**: Each opportunity MUST carry its product category as a structured value in Odoo, chosen from the 5 product categories, and each won opportunity MUST be able to carry a contract start date (and optionally an end date or term) as structured values.
- **FR-007**: The representation MUST work on Odoo Community (no Enterprise-only features), be creatable through the same API the seed script and extractor use today, and survive a reseed on a fresh database. The design decision (tag, product line or custom field, for the category and for the dates) MUST be recorded with the options considered and why a custom Odoo module was or wasn't used.
- **FR-008**: The seed script MUST set the category on every opportunity consistent with the category in its name, and a start date on every won opportunity. The seed data MUST include contracts that start inside the forecast horizon, contracts that ended before it, and at least one store with no contract active during the horizon, and MUST stay reproducible with the existing seed.
- **FR-009**: The extractor MUST bring the category and the dates into the lakehouse with the existing F2 guarantees (retries, structured logs, watermark only after confirmed upload) and without changing the F3 reconciliation contract. If a new Odoo model must be extracted for this, it follows the same rules as the existing ones.
- **FR-010**: The CRM pipeline MUST expose the category and the contract start (and end, if any) date on the opportunity silver and gold tables. Category from the opportunity name MUST NOT be the source of truth; the existing columns of these tables keep their names and meanings.

### Forecast

- **FR-011**: The retail models (point and, per F4, low and high) MUST stay unchanged: same features, loss and training rows. Because historical retail sales contain no B2B deliveries, B2B units are added as known demand next to the model output, not learned by the model. If the plan proposes using `b2b_known_units` also as a model input, it MUST show that the retail forecast and backtest error for stores without contracts do not change.
- **FR-012**: The forecast table MUST hold B2B demand as separate rows, one per store, category and day with B2B units, clearly marked as B2B (for example by a demand-type column) and distinguishable from retail rows, without customer names or opportunity identities. Retail rows keep their grain, columns and values.
- **FR-013**: For any store, category and day, the total forecast (retail rows plus B2B row) MUST be obtainable by a simple sum, and the table comment MUST explain retail rows, B2B rows and how to total them.
- **FR-014**: The production forecast MUST use every contract that is won and known at run time, including contracts won after the last sales day, if active in the horizon.
- **FR-015**: B2B units MUST be rounded to one decimal, like the point forecast; a B2B row is only written for days with units greater than 0.
- **FR-016**: If computing B2B units fails, the run MUST stop before overwriting the forecast table (no partial table without the B2B line and no stale B2B line next to new retail rows).
- **FR-017**: Once F4 is in place, a B2B row MUST carry low = point = high = its B2B units (contracted demand treated as certain), so totals keep 0 ≤ low ≤ point ≤ high; F4's guarantees on retail rows are unchanged.

### Backtest

- **FR-018**: The backtest MUST compute WAPE and bias with and without B2B units for all stores, stores with at least one contract active in the test window and stores without, using only contracts won on or before the cutoff and prices from before the cutoff, and MUST record them with the existing metrics in the same tracked run, plus the number of contracts used and excluded per reason.
- **FR-019**: The backtest output MUST state that actuals are retail-only, so error for stores with contracts includes the B2B units as over-forecast by construction.

### Consumers and documentation

- **FR-020**: Every existing dashboard dataset and Genie sample question that reads the forecast table MUST keep returning results, with a documented choice per consumer (retail only or retail plus B2B), and none may double-count or silently drop B2B units.
- **FR-021**: The Genie setup document and README MUST describe the B2B line, the conversion rule and its assumptions, the category/date representation decision, and the latest backtest comparison.
- **FR-022**: Unit tests MUST cover: the conversion on known inputs, including mid-month starts, month boundaries and February; several contracts summing; each exclusion reason; start-date default and clamping to the close date; price fallback; no leakage at backtest cutoff; retail rows unchanged; and identical backtest error for stores without contracts. They run without Databricks or Odoo in the existing suite.

### Key Entities

- **B2B contract**: a won Odoo opportunity with a serving store (store tag), a product category, a monthly value in USD, a close date, a start date and optionally an end date or term.
- **Category average price**: average realized net price per unit for a category over a fixed window before the forecast (or backtest) start, with list-price fallback.
- **B2B known units**: daily units per store, category and day from all active contracts (`b2b_known_units`).
- **B2B forecast row**: a row in the forecast table marked as B2B, per store, category and day, holding B2B units, next to the retail rows at store, product and day.
- **Backtest comparison**: error with and without B2B units for all stores, stores with contracts and stores without, plus contract counts used and excluded.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every store with a contract active in the forecast horizon, the total forecast for the contract's category on each active day is higher than the forecast without contracts by the contracts' daily units, to within 0.1 units per day.
- **SC-002**: For stores without contracts active in the backtest window, backtest WAPE and bias with B2B equal those without B2B.
- **SC-003**: Retail forecast values are identical to a run without this feature on the same data (100% of retail rows).
- **SC-004**: 100% of seeded opportunities reach the lakehouse with a catalog category, and 100% of seeded won opportunities with a start date.
- **SC-005**: Every existing dashboard dataset and Genie sample question that worked before still returns results.
- **SC-006**: A reviewer can find the conversion rule, its assumptions and the Odoo representation decision (including the custom-module reasoning) in the README or design notes in under 2 minutes.
- **SC-007**: The new unit tests run in the existing suite without Databricks or Odoo, and the CI workflow still finishes within F1's 5-minute budget.

## Assumptions

- The serving store of a contract is the store tag on the opportunity, as today; the whole contract is fulfilled from that store.
- A contract buys a single category (the one recorded on the opportunity); mixed-category contracts are out of scope.
- `expected_revenue` on a won opportunity is the contracted monthly value in USD; Odoo and the retail data use the same currency.
- Contracts without an end date are treated as ongoing through the 28-day horizon; the seed gives contracts terms so that some end before the horizon, keeping stores without active contracts available for SC-002.
- B2B units are allocated at category level only; splitting them into products is out of scope (the B2B row has no product).
- Contracted demand is treated as certain for the F4 range; uncertainty in B2B consumption is out of scope.
- Retail actuals stay B2B-free; adding B2B deliveries to the generator is out of scope, so backtest error for stores with contracts is measured against retail-only actuals (FR-019).
- Open (pending) opportunities, probability-weighted pipeline and lost deals are out of scope; only won contracts count.
- Region-based access to B2B figures is F7's scope; the B2B row holds no customer identity.
- Inventory and order quantities using the B2B line are F6's scope.
- F4 is a design dependency: F5 follows F4's `gold_demand_forecast` contract (columns, ordering, single run id) and extends it only with B2B rows and the marker column; if F5 is built before F4, FR-017 applies when F4 lands.
- Default resolutions left for `/speckit-clarify` to confirm: additive known-demand rather than model input (FR-011); separate B2B rows rather than per-product allocation (FR-012); 28-day all-store net-price window (FR-002); ongoing contracts without end date.
