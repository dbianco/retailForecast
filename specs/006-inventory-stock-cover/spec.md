# Feature Specification: Inventory, Stock Cover and Stock-Out Alerts

**Feature Branch**: `feature/F6-inventory-stock-cover`

**Created**: 2026-12-21

**Status**: Completed (2026-12-21), workspace gates pending

**Input**: User description: "F6. Inventory, stock cover and stock-out alerts. The generator simulates about 1% stock-out days, but there is no inventory data, so the demo can forecast demand but not say what to order. As a replenishment analyst, I want to see each store's stock cover in days against the forecast, so that I can act before products run out."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consistent daily inventory data (Priority: P1)

The sample data includes a daily closing stock figure for every store and product, consistent with the sales already generated. Stock falls as units are sold, rises when deliveries arrive every few days, and is zero on the days the generator marks as stock-outs. Those stock-out days are recorded explicitly, so they can be told apart from ordinary zero-sales days caused by random demand.

**Why this priority**: Every later piece (cover, order suggestion, alert) depends on inventory data that is believable and consistent with sales. Without it nothing else can be shown.

**Independent Test**: Generate the sample data and check the inventory output alone: no negative stock, stock-out days have zero stock and zero units sold, and zero-sales days not flagged as stock-outs are allowed to have stock on hand.

**Acceptance Scenarios**:

1. **Given** generated data, **When** every day flagged as a stock-out is inspected, **Then** its closing stock is zero and its units sold are zero.
2. **Given** generated data, **When** all store, product and day rows are scanned, **Then** no closing stock value is negative.
3. **Given** a day with zero units sold that is not flagged as a stock-out, **When** its stock is inspected, **Then** it is not treated as a stock-out and stock is not forced to zero.
4. **Given** the same random seed, **When** the data is generated twice, **Then** sales, stock-out flags and stock are identical, and the sales figures are unchanged compared with before this feature.

---

### User Story 2 - Stock cover against the forecast (Priority: P1)

A replenishment analyst opens the latest data and sees, for each store and product, how many days the current stock will last given the expected daily demand over the next 7 days (stock divided by average forecast daily units).

**Why this priority**: This is the core user value: seeing which products will run out, before they do.

**Independent Test**: With inventory and forecast data present, check that the stock cover table has exactly one row per store and product for the latest date, with cover computed as stock divided by average forecast daily units for the next 7 days.

**Acceptance Scenarios**:

1. **Given** inventory and a forecast covering the next 7 days, **When** stock cover is produced, **Then** there is exactly one row per store and product, all for the latest inventory date.
2. **Given** a pair with stock of 30 units and forecast of 10 units per day, **When** cover is computed, **Then** cover is 3 days.
3. **Given** a pair with zero forecast demand over the next 7 days, **Then** cover is shown as undefined (not a division error, not zero) and the pair is not flagged as at risk.
4. **Given** a pair with zero stock and positive forecast demand, **Then** cover is 0 days.

---

### User Story 3 - Suggested order quantity (Priority: P2)

For each store and product the analyst also sees a suggested order quantity: the forecast demand over the supplier lead time, plus safety stock taken from the upper (90th percentile) forecast, minus stock on hand, never below zero.

**Why this priority**: It answers the "what to order" question the demo cannot answer today, but it is only useful once cover is visible.

**Independent Test**: With known stock, point forecast and 90th percentile forecast for a pair, check the suggested quantity against a hand calculation.

**Acceptance Scenarios**:

1. **Given** lead-time demand of 40 units, safety stock of 10 units and stock on hand of 20, **When** the suggestion is computed, **Then** it is 30 units.
2. **Given** stock on hand larger than lead-time demand plus safety stock, **Then** the suggestion is 0, never negative.
3. **Given** the suggestion for a pair, **When** the analyst reads it, **Then** the lead time and the safety stock used are visible alongside it.

---

### User Story 4 - Low-cover alert (Priority: P2)

The analyst is notified when any store and product pair has less than 3 days of stock cover, so they can act before the product runs out.

**Why this priority**: It turns the data into action without anyone having to look at a dashboard, but depends on cover being right.

**Independent Test**: Lower the stock of one product in a test dataset and confirm the alert condition is met; with healthy stock it is not met.

**Acceptance Scenarios**:

1. **Given** at least one pair with cover below 3 days, **When** the alert is evaluated, **Then** it fires and lists the affected store and product pairs.
2. **Given** no pair with cover below 3 days, **When** the alert is evaluated, **Then** it does not fire.
3. **Given** stock for one product is set low in a test, **When** the alert is evaluated, **Then** it fires for that product.

---

### User Story 5 - Dashboard view (Priority: P3)

The dashboard datasets include a stock cover view (cover days, stock, suggested order, risk flag) so that the analyst can sort and filter by store, product and risk.

**Why this priority**: Useful presentation of data that already exists elsewhere in the feature.

**Independent Test**: Run the new dataset query on the stock cover table and check it returns one row per store and product with the expected columns.

**Acceptance Scenarios**:

1. **Given** the stock cover table, **When** the dashboard dataset is queried, **Then** pairs are returned ordered with the lowest cover first.

---

### Edge Cases

- Store and product pairs with inventory but no forecast, or a forecast but no inventory: they are excluded from the cover table (not shown with undefined cover) and the exclusion is documented; they never produce duplicates.
- A delivery arrives on the same day as a stock-out flag: the stock-out flag wins and closing stock is zero (stock-out days always close at zero).
- A store or product that has not opened yet or has no sales history has no inventory rows and no cover row.
- Forecast shorter than 7 days for a pair: cover uses the days available with the smaller denominator made visible as a column (`days_used`) so the shortfall is explicit; the pair is not excluded.
- Latest inventory date earlier than the forecast start (stale data): cover is computed against the forecast days that follow the latest inventory date; the number of days actually used is the same `days_used` column.
- Planned B2B contract demand (F5) is not part of this feature's cover; cover uses retail forecast units only.
- The intentionally injected bad rows (no store, negative units) must not generate negative or orphan stock rows.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The generator MUST produce a daily closing stock for every day in the store × product grid (every day a sales row exists, including zero-sales days from ordinary demand noise and stock-out days), not just days with positive units sold.
- **FR-002**: The generator MUST keep the existing random stock-out mask (about 1% of store-product-days) and record it, so stock-out days are explicit in the output and distinct from zero-sales days caused by ordinary demand noise.
- **FR-003**: Every day flagged as a stock-out MUST have zero units sold and zero closing stock.
- **FR-004**: Closing stock MUST never be negative on any day.
- **FR-005**: Stock MUST be consistent with sales: on days not flagged as stock-outs, closing stock equals previous closing stock plus deliveries minus units sold, with deliveries arriving every few days. On stock-out days FR-003 takes precedence (closing stock is forced to zero), so the identity holds except on those days.
- **FR-006**: Adding inventory MUST NOT change the generated sales values for a given seed.
- **FR-007**: The pipeline MUST expose a cleaned inventory table that drops or rejects invalid rows (missing store or product, missing date, negative stock) and keeps the stock-out flag.
- **FR-008**: The pipeline or a scheduled job task after the forecast MUST expose a stock cover data product with exactly one row per store and product for the latest inventory date, containing stock on hand, forecast units for the next 7 days, cover in days (stock divided by average forecast daily units over those 7 days), and `days_used` (the actual number of forecast days used when the forecast horizon or the window from the latest inventory date is shorter than 7). The data product MAY be exposed as a view rather than a materialised table; the row shape is what callers depend on. The cover computation anchors to the latest inventory date; forecast rows strictly after that date are the ones taken into account.
- **FR-009**: Cover MUST be undefined, not an error, when forecast demand is zero, and such pairs MUST NOT trigger the alert.
- **FR-010**: The stock cover table MUST include a suggested order quantity equal to forecast units over the lead time plus safety stock from the 90th percentile forecast, minus stock on hand, floored at zero.
- **FR-011**: The lead time and the safety stock method MUST be documented and visible with each suggestion; the lead time default MUST be stated in the assumptions below.
- **FR-012**: A Databricks SQL alert MUST fire when any store and product pair has less than 3 days of cover, and MUST include the affected pairs.
- **FR-013**: The alert threshold of 3 days MUST be a single named setting, not repeated in several places.
- **FR-014**: A new dashboard dataset MUST present stock cover, suggested order and risk per store and product.
- **FR-015**: The README data model MUST describe the new tables, columns and the alert.
- **FR-016**: Retail stock and forecast units MUST NOT be mixed with B2B contract values; no revenue figure is summed with units.
- **FR-017**: The new logic MUST be covered by automated tests, including a test where stock for one product is lowered and the alert condition is met.

### Key Entities *(include if feature involves data)*

- **Inventory snapshot**: Closing stock for one store and one product on one day, with a stock-out flag and, where useful, the units delivered that day.
- **Stock-out day**: A day on which a product was unavailable in a store, recorded explicitly with zero sales and zero closing stock.
- **Stock cover**: For one store and product at the latest date, stock on hand, forecast demand for the next 7 days, cover in days, the number of forecast days actually used (`days_used`), suggested order quantity and a low-cover flag.
- **Replenishment parameters**: Lead time, safety stock rule and the low-cover threshold, kept in one place.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In generated sample data, 100% of stock-out days have zero stock and zero units sold, and 0 days have negative stock.
- **SC-002**: Stock-out days are roughly 1% of store-product-days (between 0.8% and 1.2%).
- **SC-003**: The stock cover output has exactly one row per store and product for the latest date (0 duplicates, 0 missing pairs that have both stock and forecast).
- **SC-004**: An analyst can identify every pair with under 3 days of cover from the dashboard in under one minute.
- **SC-005**: In a test where one product's stock is set low, the alert fires and names that product; with healthy stock it does not fire.
- **SC-006**: Suggested order quantities match hand calculations on a set of test cases, with none negative.
- **SC-007**: Sales figures for a given seed are identical before and after the feature.

## Assumptions

- The stock-out mask lives inside the existing sales generation logic (the brief-mandated entry point is `01_generate_data.py`); the change is made where the mask is applied and the entry point continues to produce the same sales figures.
- Deliveries are simulated for the sample data only; real purchasing data is out of scope. A delivery cadence of every 3 to 5 days with an order-up-to level based on typical demand is a reasonable default, with a fixed seed. The exact cadence and order-up-to formula are left to the plan.
- The default supplier lead time is 7 days, the same for every product and store; per-product lead times are out of scope for this version.
- Safety stock is the difference between the 90th percentile forecast and the point forecast over the lead time, taken from the prediction intervals delivered by F4 (already in the forecast table). If the 90th percentile column is missing, the suggestion is not produced.
- The cover horizon (7 days) and the alert threshold (3 days) are fixed defaults for this version.
- Cover uses retail forecast units only; B2B known demand from F5 is excluded and can be added later.
- The alert is a single query evaluated on a schedule; sending notifications to external destinations is out of scope beyond what the alert surfaces in the workspace.
- The alert condition can be verified by an automated test outside the workspace, so coverage does not depend on scheduled execution.
- The forecast notebook is not changed beyond what is needed to read its output; retraining the model is out of scope.
