# Feature Specification: Forecast Prediction Intervals

**Feature Branch**: `004-forecast-prediction-intervals`

**Created**: 2026-12-20

**Status**: Completed (2026-12-21), workspace gates pending

**Input**: User description: "F4. Forecast prediction intervals. The forecast gives one number per day. Planners need to know the likely range, especially for products with a high backtest error. As a demand planner, I want a low and a high estimate with each forecast, so that I can choose safety stock based on the uncertainty. Add a low (10th percentile) and a high (90th percentile) estimate to every daily forecast row, ordered so that low <= forecast <= high; measure interval coverage in the backtest and record it with the other backtest metrics; show the range as a band around the forecast line in the forecast dashboard dataset; the three models are registered under a documented naming and alias scheme; update the Genie space instructions."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every forecast row carries a low and a high estimate (Priority: P1)

A demand planner opens the demand forecast for a store and product. Next to the single expected number for each of the next 28 days, they see a low estimate (only about 1 day in 10 should come in below it) and a high estimate (only about 1 day in 10 should come in above it). They use the gap between them to decide how much safety stock to hold.

**Why this priority**: This is the core value. Without the range per row, nothing else in the feature is usable.

**Independent Test**: Run the forecast and read the forecast table: every row has a low, an expected and a high value, and low <= expected <= high.

**Acceptance Scenarios**:

1. **Given** a completed forecast run, **When** the planner reads the forecast table, **Then** every row has a low estimate, an expected value and a high estimate.
2. **Given** any row of the forecast table, **When** the three values are compared, **Then** low <= expected <= high holds.
3. **Given** two products with different historical volatility, **When** the planner compares their ranges, **Then** the more volatile product shows the wider range on comparable volumes.

---

### User Story 2 - The range is shown as a band on the dashboard (Priority: P2)

A demand planner looks at the forecast chart on the dashboard. Around the forecast line they see a shaded band from the low to the high estimate, so uncertainty is visible without reading numbers.

**Why this priority**: It makes the range easy to consume, but it depends on Story 1.

**Independent Test**: Open the forecast dashboard dataset and confirm each row returns the low, expected and high values the chart needs to draw the line and band.

**Acceptance Scenarios**:

1. **Given** a forecast with ranges, **When** the planner views the forecast chart, **Then** a band between the low and high estimates is drawn around the forecast line.
2. **Given** a store and product selection, **When** the chart refreshes, **Then** the band reflects the selected store and product only.

---

### User Story 3 - The range is checked against history and its quality is recorded (Priority: P2)

A planner or analyst wants to know whether the range can be trusted. Each time the forecast is evaluated on the last 28 days of known sales, the share of actual daily units that fall inside the low-to-high range (coverage) is measured and recorded next to the existing accuracy metrics. The 10-90 interval is expected to cover between 75% and 85% of actual daily units.

**Why this priority**: It proves the range is calibrated; without it the range is decoration. Needed before planners rely on it.

**Independent Test**: Run the evaluation and read the recorded coverage value; confirm it is between 75% and 85%.

**Acceptance Scenarios**:

1. **Given** an evaluation run, **When** it completes, **Then** the coverage value is recorded with the other evaluation metrics of that run.
2. **Given** the evaluation on the last 28 days, **When** coverage is computed, **Then** it is between 75% and 85%.
3. **Given** the accuracy table already shows per-product error, **When** the planner looks for products with high error, **Then** they can also see how wide and how well-covered the range is for them.

---

### User Story 4 - The three models are findable and documented (Priority: P3)

A data engineer needs to know which stored models produce the expected value, the low estimate and the high estimate, and which version is the current one. The naming and alias scheme, and the reason it was chosen, are written down.

**Why this priority**: Operational clarity; does not change what planners see.

**Independent Test**: Read the documentation, then look up the current model for each of the three estimates by name and alias.

**Acceptance Scenarios**:

1. **Given** the model registry after a run, **When** the engineer looks up the current model for each estimate, **Then** each is identifiable by a clear name and alias.
2. **Given** the project documentation, **When** the engineer looks for the registration choice (one model with three outputs, or three separately named models), **Then** the choice and its rationale are stated.

---

### User Story 5 - The Genie space explains the range (Priority: P3)

A business user asks the Genie space about forecast uncertainty ("what is the likely range for product X next week?"). The space knows the new columns and what they mean, and answers with the low and high estimates.

**Why this priority**: Extends the feature to conversational access.

**Independent Test**: Ask the Genie space a range question and confirm it uses the low and high columns.

**Acceptance Scenarios**:

1. **Given** the updated instructions, **When** a user asks for the likely range of forecast demand, **Then** the answer uses the low and high estimates and states they are the 10th and 90th percentiles.

---

### Edge Cases

- Separately trained low, expected and high models can disagree (for example low above expected); the written values must always be re-ordered or clipped so low <= expected <= high.
- A low estimate must never be negative, since units cannot be negative.
- Store and product pairs with near-zero or sparse sales: the range may collapse to zero width; it must still be valid and not break the chart.
- Coverage could fall outside 75-85% on a given backtest window; the run must still complete and record the value so the deviation is visible.
- Existing consumers of the forecast table (dashboard, metric queries, Genie) must keep working when the two new columns appear.
- A forecast produced before this feature has no range; reruns replace it entirely with the new columns populated.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The forecast MUST produce, for every store, product and day in the 28-day horizon, a low estimate (10th percentile) and a high estimate (90th percentile) in addition to the expected value.
- **FR-002**: The low and high estimates MUST be derived from the same inputs as the expected value, so planned promotions and history affect all three consistently.
- **FR-003**: The forecast table MUST expose the low and high estimates as two new columns, `forecast_p10` and `forecast_p90`, next to the existing forecast value.
- **FR-004**: Every written row MUST satisfy low <= expected <= high, and low MUST be >= 0.
- **FR-005**: The evaluation on the last 28 days MUST compute interval coverage: the share of actual daily units inside the low-to-high range (bounds inclusive).
- **FR-006**: The coverage value MUST be recorded with the other metrics of the evaluation run.
- **FR-007**: The 10-90 interval MUST cover between 75% and 85% of actual daily units in the evaluation on the last 28 days.
- **FR-008**: The forecast dashboard dataset MUST return the low and high estimates so the chart draws a band around the forecast line.
- **FR-009**: The three models MUST be registered either as one model or as three clearly named models/versions, each with an alias identifying the current one; the choice and its rationale MUST be documented.
- **FR-010**: The Genie space instructions MUST describe the new columns, that they are the 10th and 90th percentiles, and how to answer range questions.
- **FR-011**: Existing forecast columns, accuracy outputs and dashboard datasets MUST keep their current meaning and keep working.
- **FR-012**: Models and features MUST stay servable through the platform's standard model serving (standard, portable model types only), as with the existing forecast model.

### Key Entities

- **Daily forecast row**: One store, product and day with the expected value, a low estimate (10th percentile) and a high estimate (90th percentile), plus the existing identifying and promotion attributes.
- **Prediction interval**: The low-to-high range for a row; low <= expected <= high; nominal level 80%.
- **Interval coverage**: Share of actual daily units in the backtest window that fall inside their row's interval; recorded per evaluation run.
- **Registered forecast models**: The three stored models (expected, low, high), identified by name and alias, with the registration choice documented.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of forecast rows have a low and a high estimate, and 100% satisfy low <= expected <= high.
- **SC-002**: In the evaluation on the last 28 days, the 10-90 interval covers between 75% and 85% of actual daily units.
- **SC-003**: A planner can read the likely range for any store and product for any day in the horizon directly from the forecast dashboard without extra calculation.
- **SC-004**: The coverage value is present in every evaluation run's recorded metrics.
- **SC-005**: Existing dashboard views and Genie questions about the point forecast return the same results as before.
- **SC-006**: A data engineer can identify the current model for each of the three estimates in under 2 minutes using the documentation.

## Assumptions

- Demand planners are the primary users; the range is for choosing safety stock, not for automatic ordering.
- The interval is the 10th to 90th percentile (an 80% nominal range), as stated in the request.
- The expected value and its accuracy metrics are unchanged by this feature.
- The evaluation window stays the last 28 days, matching the forecast horizon.
- Clipping or sorting to enforce ordering is acceptable; the choice between them is a design decision left to planning.
- Whether the three models are one registered model or three named versions is decided at planning and documented; both options are acceptable.
- If coverage lands outside 75-85% at first, tuning the models is in scope until the criterion is met.
- Running in the Databricks Free Edition (serverless, one small warehouse) limits the extra training cost; training three models must stay within those limits.
- Per-product backtest error is already available in the accuracy outputs and is reused to highlight products where the range matters most.
