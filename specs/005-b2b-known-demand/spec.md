# Feature Specification: B2B Contracts as Known Future Demand

**Feature Branch**: `005-b2b-known-demand`

**Created**: 2026-12-21

**Status**: Completed (2026-12-21)

**Input**: User description: "F5. B2B contracts as known future demand in the forecast. The CRM knows about contracts that start next month, but the forecast only learns from past retail sales. A won hotel contract for household products is future demand the model ignores. As a store manager, I want won B2B contracts included in my store's forecast, so that I order enough for new business customers. Define how a won contract turns into daily units (monthly value / average price of the contract's category / days in the month, starting on the close date) and document the assumption; make the contract category structured instead of text in the opportunity name, and add a contract start date, in the seed data and the extract; add a known B2B units feature per store, category and day, and a separate B2B line in the demand forecast table; backtest the forecast with and without the B2B feature. Acceptance: a store with a contract won in the forecast period gets a higher forecast by roughly the contract's daily units; backtest error does not get worse for stores without B2B contracts; the design decision on how to represent the category in the CRM (tag, product line, or custom field) is recorded, including why a custom module was or was not used."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A won contract raises my store's forecast (Priority: P1)

A store manager has a store with a newly won B2B contract, for example a hotel buying household products every month. When they open the 28-day demand forecast for their store, the expected units for that category are higher on the days the contract is active, by about the contract's daily volume. The extra volume is shown as its own B2B line, so the manager can see how much of the forecast comes from regular retail sales and how much from the contract.

**Why this priority**: This is the whole value of the feature: ordering enough stock for new business customers.

**Independent Test**: Take a store with no B2B contract, record its forecast for a category. Add a won contract for that store and category starting inside the forecast period. Re-run the forecast. The category total is higher on each active day by roughly the contract's daily units, and the B2B line shows that amount.

**Acceptance Scenarios**:

1. **Given** a store with a won contract for a category that starts within the next 28 days, **When** the forecast is produced, **Then** the forecast for that store and category is higher than the same forecast without the contract by roughly the contract's daily units, from the start date onward.
2. **Given** the same store and category, **When** the manager reads the forecast, **Then** the B2B contribution appears as a separate line, distinct from the retail line.
3. **Given** a store with no won contracts, **When** the forecast is produced, **Then** its forecast and its B2B line (zero) are not affected by contracts of other stores.

---

### User Story 2 - Contract demand is derived by a documented, predictable rule (Priority: P1)

A demand planner or analyst wants to know where the B2B units come from. The rule is written down: the daily units of a won contract are its monthly value divided by the average price of the contract's product category, divided by the number of days in the month, starting on the contract start date. They can check any contract by hand and get the same number.

**Why this priority**: A forecast input that cannot be explained or reproduced will not be trusted, and the other stories depend on this rule.

**Independent Test**: Pick a won contract, compute its daily units by hand with the documented rule, and compare with the B2B line in the forecast.

**Acceptance Scenarios**:

1. **Given** a won contract with a monthly value, a category and a start date, **When** daily units are computed, **Then** they equal monthly value / average category price / days in that month, for each day from the start date.
2. **Given** a contract that starts mid-month or spans a month boundary, **When** daily units are computed, **Then** each day uses the length of its own month.
3. **Given** the documentation, **When** a reader looks for the assumption, **Then** the rule and its limits (for example, that contracts are assumed to run until further notice) are stated.

---

### User Story 3 - Contract category and start date are structured data (Priority: P2)

Today the category of a B2B opportunity exists only as text inside its name ("...: Dairy monthly supply"), and the CRM has no contract start date. After this feature, the category and the start date are structured fields on each opportunity, present in the seed data and carried through the extract into the analytics tables, so nothing needs to parse names.

**Why this priority**: The forecast needs reliable category and date values; without them story 1 cannot work, but it is an enabling data change rather than user-visible value.

**Independent Test**: Seed the CRM, run the extract, and check that every won B2B opportunity arrives in the analytics tables with a category and a start date, and that no value was taken from the opportunity name.

**Acceptance Scenarios**:

1. **Given** the seed script, **When** it creates B2B opportunities, **Then** each one carries a category and a contract start date.
2. **Given** an incremental extract, **When** an opportunity's category or start date changes in the CRM, **Then** the change reaches the analytics tables on the next run.
3. **Given** an opportunity with no category, **When** it is loaded, **Then** it is kept in the CRM data but contributes no B2B units, and the gap is visible in a data-quality count.
4. **Given** an opportunity with no contract start date but a close date, **When** it is loaded, **Then** its daily units start from the close date as the fallback that F5 names ("starting on the close date"), and the fallback is recorded in a data-quality count so the fall-through is visible without blocking the contract.

---

### User Story 4 - Backtest shows the B2B feature helps and does no harm (Priority: P2)

A data scientist runs the backtest twice, with and without the B2B feature, and compares the error. They need evidence that stores without contracts are not made worse, and that stores with contracts are better or at least no worse.

**Why this priority**: It guards against regressions in the existing forecast and justifies keeping the feature.

**Independent Test**: Run the backtest in both configurations and compare the error per group (stores with contracts, stores without).

**Acceptance Scenarios**:

1. **Given** the backtest, **When** it runs with and without the B2B feature, **Then** results for both are recorded side by side with the other backtest metrics.
2. **Given** stores without any B2B contract, **When** the two runs are compared, **Then** the error with the feature is not worse than without it, within a stated tolerance.

---

### User Story 5 - Category representation decision is recorded (Priority: P3)

A maintainer wonders why the category is stored the way it is in the CRM. A short decision record compares a tag, a product line and a custom field, states the choice, and explains why a custom CRM module was or was not used.

**Why this priority**: Required deliverable, but it does not change behaviour.

**Independent Test**: Open the decision record and confirm it lists the three options, the chosen one, and the custom-module reasoning.

**Acceptance Scenarios**:

1. **Given** the repository documentation, **When** a maintainer looks for the decision, **Then** the record names the three options, the choice and the reasons, including the custom-module question.

---

### Edge Cases

- A contract is won but its start date is in the past: units apply from the start date, and only days within the forecast period affect the forecast.
- A contract's start date is after the forecast period: no effect on this forecast.
- A won contract has no explicit start date: the close date is used as the start date (the F5 "starting on the close date" rule), and the fallback is reported in the data-quality count.
- A contract is lost, reopened or archived after being won: it stops contributing from the next run.
- A contract has no store link or an unknown store: it contributes nothing and is counted as a data-quality exception.
- A contract's category has no sales history or no average price: it contributes nothing and is reported rather than silently producing zero or an error.
- Several won contracts for the same store, category and day: their units add up.
- Retail history already includes sales from a past contract: the feature must not double count, which is why only contracts active in the forecast period add units (see assumptions).
- Contract value is zero or negative: ignored and counted.
- Months of 28, 29, 30 and 31 days all give the correct per-day divisor.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST convert each won B2B contract into daily units using monthly value / average price of the contract's category / days in the contract day's month, for each day from the contract start date, falling back to the opportunity close date when the start date is missing.
- **FR-002**: The system MUST document this conversion rule and its assumptions in the project documentation.
- **FR-003**: Each B2B opportunity MUST carry a structured product category and a contract start date, both created by the seed data and carried through the extract into the analytics tables without parsing the opportunity name. The extract MUST tolerate real-world opportunities whose start date is absent and let the close-date fallback (FR-001) apply; the seed MUST still set 100% of them (SC-003) so backtest and demos are deterministic.
- **FR-004**: The extract MUST pick up changes to category and start date incrementally, like any other opportunity change.
- **FR-005**: The forecast MUST receive a known-B2B-units input per store, category and day, equal to the sum of daily units of all won contracts active that day, and zero when there are none.
- **FR-006**: The demand forecast table MUST show B2B units as a separate line from the retail forecast, per store, category and day, and the combined total MUST be available.
- **FR-007**: For a store with a contract won in the forecast period, the forecast for its category MUST be higher than the forecast without the contract by roughly the contract's daily units.
- **FR-008**: The backtest MUST be runnable with and without the B2B input, and both results MUST be recorded with the other backtest metrics.
- **FR-009**: For stores without B2B contracts, the backtest error with the B2B input MUST NOT be worse than without it, within a stated tolerance.
- **FR-010**: Contracts that cannot be converted (no store, no category, no price, non-positive value, or no start date **and** no close date) MUST contribute zero units and MUST be counted in a visible data-quality measure. A missing start date alone is not a disqualifier (FR-001 falls back to the close date) but MUST still show up in the data-quality count as a `start_date_fallback` reason.
- **FR-011**: Retail revenue and B2B contract value MUST NOT be summed in any output (existing project rule).
- **FR-012**: A decision record MUST compare tag, product line and custom field for representing the category in the CRM, state the choice, and explain why a custom CRM module was or was not used.
- **FR-013**: Existing outputs (point forecast, intervals, accuracy tables, dashboards) MUST keep working for stores without contracts.

### Key Entities

- **B2B contract (won opportunity)**: A business deal won in the CRM. Attributes: store, customer, monthly value, product category, contract start date, won/lost state.
- **Product category**: The retail category the contract buys; links the contract to the retail catalog and its average price.
- **Known B2B units**: Expected units per store, category and day from active won contracts; known in advance, unlike retail sales.
- **Forecast row**: Per store, category and day: retail forecast, B2B line and total.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every store with a won contract starting in the forecast period, the category forecast is higher than the no-contract forecast by 90% to 110% of the contract's daily units on each active day.
- **SC-002**: For stores without B2B contracts, backtest error with the B2B input is no more than 1% worse (relative) than without it, aggregated over those stores.
- **SC-003**: 100% of won B2B opportunities in the sample data have a category and a start date, and 0 values are obtained from parsing opportunity names.
- **SC-004**: A reader can reproduce the daily units of any sample contract by hand from the documentation and match the forecast's B2B line.
- **SC-005**: The decision record exists and covers all three category options and the custom-module question.
- **SC-006**: Unusable contracts are reported by count, and none of them changes any forecast value.

## Assumptions

- A won contract is a recurring monthly purchase that continues until it is lost or archived; no end date is modelled in this version.
- The contract's monthly value is in the same currency (USD) as retail prices, and units are value / average price, using the category's average retail price over recent history.
- One category per opportunity; multi-category contracts are split into separate opportunities or are out of scope.
- The store link stays as it is today (derived from the store tag on the opportunity).
- Only won contracts count; open pipeline opportunities are not weighted into the forecast in this version.
- B2B units are added to the forecast as a known input and shown as a separate line; the retail model learns from retail history only, which avoids double counting while contract volumes are not yet in history.
- The sample data can be extended with a few won contracts (including one starting inside the forecast period) so the acceptance checks can be run.
- Free Edition limits still apply: no new infrastructure, extraction still runs outside the workspace.
- A custom CRM module is out of scope unless the decision record finds the standard options inadequate.
