# Feature Specification: Forecast prediction intervals

**Feature Branch**: `nsandrin-clean` (spec directory `004-forecast-prediction-intervals`; no new branch)

**Created**: 2026-12-28

**Status**: Draft

**Input**: User description: "F4. Forecast prediction intervals. Why: the forecast gives one number per day. Planners need to know the likely range, especially for products with a high backtest error. User story: as a demand planner, I want a low and a high estimate with each forecast, so that I can choose safety stock based on the uncertainty. Scope: train two extra models with quantile loss (10th and 90th percentile) in `forecast_lib.py`, reusing the same features; add `forecast_p10` and `forecast_p90` to `gold_demand_forecast` (separately trained quantile models can cross, so sort the three values per row, or clip p10 and p90 to the point forecast, before writing); backtest metric: interval coverage (share of actual values inside the range), logged to MLflow; dashboard dataset 5 shows the range as a band around the forecast line. Acceptance: in the backtest, the 10–90 interval covers between 75% and 85% of actual daily units; p10 ≤ forecast ≤ p90 for every row; the three models are registered as one MLflow model or as three versions with clear names and aliases, and the choice is documented. Touches `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, Genie instructions." Operator constraints: source is `docs/plan.md` (F4) and the current local code on `nsandrin-clean`; F1–F3 specs and evidence are not modified; `.specify/memory/constitution.md` is an unfilled template and is not project policy.

## Current State (input for planning)

Observed in the local code, not requirements:

- The forecast library trains one global model (Poisson loss) for every store × product and predicts daily units up to 28 days ahead; every sales feature looks back at least 28 days.
- The forecast notebook runs a backtest on the last 28 days of actuals (WAPE, bias, weekly WAPE, promo-day WAPE, seasonal-naive baseline), logs it to the experiment `retail-demand-forecast`, writes per store/product error to `forecast_accuracy`, retrains on all history, registers `demand_forecast` with the alias `champion`, and writes the next 28 days to `gold_demand_forecast` with `forecast_units` rounded to one decimal and a single `model_version`.
- Dashboard dataset 5 (`actual_and_forecast_weekly`) sums daily units per week and category into two series, actual and forecast. Dataset 6 (`forecast_watchlist`) reads `forecast_units` and `forecast_accuracy`.
- The Genie instructions describe `gold_demand_forecast` as daily forecast units and point reliability questions to `forecast_accuracy`.
- Unit tests for the forecast library run on a small fixture dataset (2 stores, 3 products, 120 days of history) without Databricks.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Low and high estimate on every forecast row (Priority: P1)

A demand planner opens the forecast for a store and product and sees, for each of the next 28 days, a low estimate, the point forecast and a high estimate. The low estimate is a level that demand is expected to fall below on about 1 day in 10; the high estimate is a level demand is expected to exceed on about 1 day in 10. The planner uses the gap between the point forecast and the high estimate to set safety stock, so products with uncertain demand get more cover than steady ones.

**Why this priority**: This is the reason for the feature. Without the range on each row, nothing else (dashboard band, Genie answers) has data to show.

**Independent Test**: Run the forecast on the fixture dataset without Databricks and confirm every forecast row has a low, point and high value, none negative, with low ≤ point ≤ high; then inspect the published forecast table after a full run and confirm the same for all rows.

**Acceptance Scenarios**:

1. **Given** a forecast run completes, **When** the planner reads the forecast table, **Then** every store × product × day row has a low estimate, a point forecast and a high estimate, and low ≤ point ≤ high holds on every row.
2. **Given** the separately trained low or high model predicts a value on the wrong side of the point forecast for some row (crossing), **When** the run writes the forecast, **Then** the published row still satisfies low ≤ point ≤ high.
3. **Given** a product whose sales vary a lot from day to day and a product whose sales are steady, **When** the planner compares their rows, **Then** the range of the variable product is wider relative to its point forecast than the range of the steady product.
4. **Given** values are rounded for publication, **When** rounding is applied, **Then** the ordering low ≤ point ≤ high still holds on the rounded values.
5. **Given** the existing consumers of the point forecast (dashboard dataset 6, Genie, any query on the forecast column), **When** the feature is released, **Then** the point forecast column keeps its name, meaning and values, so those consumers work unchanged.

---

### User Story 2 - Proof that the range is honest (Priority: P1)

Before trusting the range, the planner (or the data scientist responsible for the model) wants evidence that it means what it says. The backtest that already measures forecast error also measures interval coverage: the share of held-out actual daily units that fall inside the low–high range. The result, together with how often actuals fall below the low and above the high estimate, is recorded with the other backtest metrics.

**Why this priority**: A range that covers 50% or 99% of outcomes would lead planners to the wrong safety stock. Coverage is the acceptance criterion of the feature.

**Independent Test**: Compute coverage on known inputs (for example 10 actuals, 8 inside the range, one on a boundary, one outside) and confirm the result; then run the backtest and read the recorded coverage.

**Acceptance Scenarios**:

1. **Given** the backtest holds out the last 28 days, **When** it finishes, **Then** interval coverage, the share of actuals below the low estimate and the share above the high estimate are recorded with the existing backtest metrics in the same run.
2. **Given** the demo data, **When** the backtest runs, **Then** the low–high interval covers between 75% and 85% of actual daily units.
3. **Given** an actual value equal to the low or the high estimate (including a zero-sales day with a low estimate of 0), **When** coverage is computed, **Then** that value counts as inside the range.
4. **Given** coverage falls outside 75–85% on some later run, **When** the run finishes, **Then** a clear warning naming the coverage value is shown, the metric is still recorded, and the run is not failed.
5. **Given** the backtest computes coverage, **When** it orders and rounds the three values, **Then** it uses the same ordering and rounding rules as the published forecast, so the measured coverage describes what planners actually see.

---

### User Story 3 - Range shown as a band on the dashboard (Priority: P2)

On the weekly actual-versus-forecast chart (dashboard dataset 5), the planner sees the forecast line with a shaded band from the low to the high estimate for the forecast weeks, filtered by category as today.

**Why this priority**: The dashboard is where most planners look, but the data in the forecast table (Story 1) is usable on its own through Genie and direct queries.

**Independent Test**: Run dataset 5 against a forecast table that holds the new columns and confirm it returns, for every forecast week and category, the forecast value together with a low and a high value, with low ≤ forecast ≤ high, while actual weeks are unchanged.

**Acceptance Scenarios**:

1. **Given** the forecast table holds the range, **When** dataset 5 runs, **Then** each forecast week and category has a forecast value, a low band value and a high band value, with low ≤ forecast ≤ high.
2. **Given** historical weeks, **When** dataset 5 runs, **Then** the actual series is unchanged and no band is shown for actual weeks.
3. **Given** the band is a weekly total of daily low and high estimates, **When** a planner reads it, **Then** the dataset comment and widget description say so and do not present it as a weekly 80% interval.

---

### User Story 4 - Genie answers questions about the range (Priority: P3)

A planner asks Genie "What is the worst case for Cola 2.25L at Cordoba Shopping next week?" or "How much safety stock should I plan for Dairy?". Genie uses the low and high estimates and explains them as the likely range (about 8 days in 10 fall inside).

**Why this priority**: Useful but depends on Stories 1 and 2, and only needs updated instructions.

**Independent Test**: Review the Genie setup document: it describes the two new columns, how to read them, and includes at least one sample question about the range.

**Acceptance Scenarios**:

1. **Given** the updated Genie instructions, **When** a planner asks for a worst case, high case or range, **Then** the instructions direct Genie to the high and low estimate columns and describe them as the 90th and 10th percentile of daily units.
2. **Given** the instructions, **When** a planner asks about weekly or multi-day ranges, **Then** the instructions say that summing daily low and high estimates gives a wider range than a true multi-day 80% interval.

---

### Edge Cases

- **Crossing quantiles**: the low model predicts above the point forecast, or the high model below it, for some rows. The published values are put back in order (FR-004); how often this happened in the run is recorded so a model problem is visible.
- **Negative predictions**: a quantile model can predict below zero; published and backtest values are never below 0 units.
- **Zero-sales days and pairs that never sell**: low estimate 0 is valid; an actual of 0 with a low estimate of 0 counts as covered.
- **Rounding collapses the range**: after rounding to one decimal, low, point and high may be equal on slow movers; this is valid as long as the order holds.
- **Unknown store or product at scoring time**: handled the same way as the point forecast today; all three values come from the same rows and features.
- **Coverage outside the target band on a later run**: warning, metric recorded, run continues (Story 2, scenario 4).
- **Promotion days and the pre-Christmas peak**: coverage on promotion days is recorded separately, like the existing promo-day error, because ranges are most likely to miss there.
- **Partial failure**: if the low or high model fails to train or register, the run fails before the forecast table is overwritten, so the table never mixes a new point forecast with missing or stale bounds.
- **Model version traceability**: a forecast row must identify which low, point and high model versions produced it, including when the three were registered at different times.

## Requirements *(mandatory)*

### Functional Requirements

**Models**

- **FR-001**: The forecast library MUST provide a way to train a low-estimate model (10th percentile of daily units) and a high-estimate model (90th percentile) with the same features, the same training rows and the same handling of categorical inputs as the point-forecast model.
- **FR-002**: The point-forecast model MUST stay as it is (same loss, parameters and features), so its backtest error and published values do not change because of this feature.
- **FR-003**: The quantile models MUST be reproducible: the same data and settings produce the same predictions, as the point model does today.

**Ordering and published values**

- **FR-004**: Before writing, the run MUST make every row satisfy 0 ≤ low ≤ point ≤ high. The rule used (sorting the three values or clipping low and high to the point forecast) MUST be one documented rule applied in both the backtest and the published forecast; the plan chooses which.
- **FR-005**: Ordering MUST hold after rounding. The low and high estimates MUST be rounded with the same precision as the point forecast (one decimal).
- **FR-006**: The run MUST record how many rows needed reordering in the backtest and in the published forecast.
- **FR-007**: The forecast table MUST gain two columns, `forecast_p10` (low estimate) and `forecast_p90` (high estimate), in daily units, next to the existing `forecast_units`, which keeps its name and meaning. The table comment MUST describe the new columns.
- **FR-008**: Each forecast row MUST identify the model version(s) that produced its low, point and high values.

**Backtest metrics**

- **FR-009**: The backtest MUST compute interval coverage: the share of held-out actual daily units (one count per store × product × day) with low ≤ actual ≤ high, boundaries inclusive.
- **FR-010**: The backtest MUST also compute the share of actuals below the low estimate, the share above the high estimate, and coverage on promotion days.
- **FR-011**: These metrics MUST be logged with the existing backtest metrics in the same tracked run, and the quantile levels (0.1 and 0.9) MUST be logged as parameters.
- **FR-012**: If coverage is outside 75–85%, the run MUST print a warning with the measured value and continue.
- **FR-013**: Coverage and the reordering rule MUST be implemented as library functions that run without Databricks, so they can be unit tested on the fixture dataset and on hand-made inputs.

**Registration**

- **FR-014**: The three models MUST be registered either as one registered model that returns all three values or as three registered models with clear names (for example the point model plus low and high models) and aliases that let the scoring step load a matching set. The choice and the reason MUST be documented in the plan and in the README.
- **FR-015**: The existing point model name and its `champion` alias MUST keep working for anyone loading the point forecast today, unless the plan documents a migration for that consumer.
- **FR-016**: The scoring step MUST use low, point and high models trained in the same run on the same data, never a mix of versions from different runs.
- **FR-017**: If training or registering any of the three models fails, the run MUST stop before overwriting the forecast table.

**Dashboard and Genie**

- **FR-018**: Dashboard dataset 5 MUST return, for forecast weeks, the weekly sum of the point forecast and the weekly sums of the low and high estimates per category, in a shape a line-with-band widget can draw; the actual series MUST be unchanged.
- **FR-019**: The dataset 5 comment MUST state that the band is the sum of daily 10th and 90th percentile estimates and is wider than a true weekly 80% interval.
- **FR-020**: Dashboard dataset 6 and any other existing query on the forecast table MUST keep working without change.
- **FR-021**: The Genie setup document MUST describe the two new columns, how to read them (low = about 1 day in 10 below, high = about 1 day in 10 above), the warning about summing them over several days, and add at least one sample question about the range.

**Documentation and tests**

- **FR-022**: The README forecast section MUST describe the range, the coverage metric and its latest demo value, and the registration choice.
- **FR-023**: Unit tests MUST cover: the quantile models train and predict on the fixture dataset; ordering and non-negativity on crossing and negative inputs; ordering after rounding; coverage on known inputs including boundary values; and that the point model's predictions on the fixture are unchanged by this feature. Tests MUST NOT need Databricks, MLflow tracking servers or live services.

### Key Entities

- **Forecast row**: one store × product × day in the next 28 days; holds the low estimate, point forecast, high estimate (daily units, ≥ 0, ordered, one decimal), discount, category, region, the producing model version(s) and creation time.
- **Quantile model set**: the low (10th percentile), point and high (90th percentile) models trained together in one run on the same data and features; registered as one model or as three named models with aliases.
- **Backtest interval metrics**: coverage, share below low, share above high, promo-day coverage, count of reordered rows, logged with the existing WAPE and bias metrics.
- **Dashboard band**: per forecast week and category, the summed point forecast and the summed low and high estimates.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the demo data, the backtest low–high interval covers between 75% and 85% of actual daily units.
- **SC-002**: 100% of published forecast rows satisfy 0 ≤ low ≤ point ≤ high.
- **SC-003**: The point forecast's backtest WAPE and bias are unchanged compared with a run before this feature on the same data.
- **SC-004**: A planner can read the low and high estimate for any store, product and day in the next 28 days from the forecast table, the dashboard band (weekly) or Genie, without extra calculation.
- **SC-005**: Every existing dashboard dataset and Genie sample question that worked before still returns results after the feature.
- **SC-006**: The new unit tests run in the existing test suite without Databricks, and the whole suite still finishes within the CI time budget set by F1 (under 5 minutes for the workflow).
- **SC-007**: A reviewer can find the model registration choice and its reason in the README in under 2 minutes.

## Assumptions

- The low and high estimates are the 10th and 90th percentiles of daily units per store × product × day, so the nominal interval is 80%; the 75–85% target allows for sampling noise over one 28-day backtest.
- Coverage is counted per store × product × day row (not weighted by units), matching "share of actual values inside the range" in the plan.
- The backtest split, horizon (28 days) and feature rules stay as they are; no new features are added.
- The weekly dashboard band is the sum of daily estimates; a statistically correct weekly interval is out of scope.
- A coverage miss on a later run is a warning, not a failure, because the forecast must still be published for planners; the 75–85% target is the definition of done on the demo data.
- Training two extra models roughly triples model training time; this is acceptable for the demo on Databricks Free Edition, and no new paid features or new dependencies outside the existing scientific Python stack are needed.
- Safety stock calculation itself, per store/product coverage in `forecast_accuracy`, other quantile levels, and changes to dataset 6 are out of scope.
- F5, F6 and F9 depend on this feature and will read the new columns; their needs are not designed here beyond keeping the columns stable and documented.
- No live Databricks, MLflow or Odoo calls are needed during specification or unit testing.
