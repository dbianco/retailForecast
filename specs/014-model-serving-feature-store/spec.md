# Feature Specification: Forecast Serving Endpoint with Online Features

**Feature Branch**: `feature/F14-model-serving-feature-store`

**Created**: 2026-12-22

**Status**: Draft (decisions Q1 and Q2 confirmed by the coordinator, 2026-12-22)

**Input**: User description: "F14. Model Serving endpoint + Feature Store online publishing (Lakebase)" (full text: `docs/plan.md`, section F14, and the F14 smoke test in the same file).

## User Scenarios & Testing *(mandatory)*

The user is an onboarding engineer who has the F4 forecast running in a Free Edition workspace.

### User Story 1 - Know whether the platform can do it (Priority: P1)

Before any feature code, the engineer runs a smoke test on scratch objects that exercises the whole path: publish a feature table online, look it up from a served model, invoke the endpoint, then delete the scratch objects.

**Why this priority**: Online publishing and serving on Free Edition are unproven here. A failure changes the scope of everything else.

**Independent Test**: Run the smoke test with a named profile the user chose (never `DEFAULT`) and read the result in `specs/014-model-serving-feature-store/gates.md`.

**Acceptance Scenarios**:

1. **Given** a live Free Edition profile, **When** the smoke test publishes a two-row scratch table keyed by strings (no time series designation) and invokes a scratch endpoint once per row and once for a key with no row, **Then** each of the two rows is returned for exactly its own key, the missing key gets an error, and a cold call answers within 10 seconds.
2. **Given** any step fails, **When** the test ends, **Then** `gates.md` records the step and the error, and F14 either continues with a reduced scope chosen by the user or is marked "needs full workspace".
3. **Given** the test has finished, passed or not, **When** the engineer lists the workspace, **Then** no scratch table, endpoint or online copy is left, and the shared Lakebase project is still there.
4. **Given** no workspace is available, **When** the feature is implemented, **Then** the test is recorded NOT RUN (FR-019) and nothing claims it passed.

---

### User Story 2 - Get a forecast from three identifiers (Priority: P1)

The engineer sends `{store_id, product_id, sale_date}` from a laptop with the README `curl` recipe and receives `{forecast_units, p10, p90}`. The caller sends no features.

**Why this priority**: This is the feature.

**Independent Test**: Call the endpoint for one store, product and future date and compare with `gold_demand_forecast`.

**Acceptance Scenarios**:

1. **Given** a completed daily run, **When** the engineer asks for a date in the next 28 days, **Then** the answer equals the row of `gold_demand_forecast` for that store, product and date.
2. **Given** a date among the last 28 days of sales, **When** the engineer asks for it, **Then** a forecast computed from that date's features is returned, with `0 <= p10 <= forecast_units <= p90`.
3. **Given** a date outside those 56 days, **When** the engineer asks for it, **Then** the answer is the error "feature date out of horizon" and no number, never the forecast of another date.
4. **Given** an unknown store or product, **When** the engineer asks, **Then** the answer is an error and no number.
5. **Given** a call without a valid token, **When** it is sent, **Then** it is rejected.

---

### User Story 3 - Trust that the served features are current (Priority: P2)

The engineer queries one view that says whether the online features come from the latest sales data.

**Why this priority**: A stale online copy returns plausible numbers, so it has to be visible.

**Independent Test**: Run the daily job with and without the publishing step and query the view after each.

**Acceptance Scenarios**:

1. **Given** a completed run including publishing, **When** the engineer queries the view, **Then** it reports zero runs of lag.
2. **Given** new sales were loaded and publishing did not run or failed, **When** the engineer queries the view, **Then** it shows the online date, the offline date and a lag above zero.

---

### Edge Cases

- The daily forecast keeps the current champion (candidate rejected): the endpoint serves that champion, the same models that wrote `gold_demand_forecast`.
- A new champion is promoted: the endpoint moves to it in the same run; until it does, it keeps answering with the previous one.
- Publishing fails halfway: the previous online features remain usable and the freshness view shows the lag.
- The horizon moves forward after a run: dates that left it must stop being answered, so old online rows cannot survive a rebuild.
- A malformed request (missing field, date not in `YYYY-MM-DD`): an error that names the field.
- The endpoint has scaled to zero: the first call is slow and still succeeds; the README says what to expect.
- The Free Edition quota is exhausted or the endpoint limit is reached: deployment fails with the platform's message; the rest of the daily job is unaffected.
- A store or product exists but has no feature row for a date in the horizon: an error, not a forecast from empty features.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The smoke test of User Story 1 MUST be the first task. A failed run MUST stop the other implementation tasks until the user chooses a scope; a NOT RUN deferral (FR-019) does not stop local work. It MUST also check that a table carrying a row filter can be published, and that the shared, scale-to-zero project can be the online store. The online lookup by `(store_id, product_id, feature_date)` returning exactly the requested row is a workspace item: NOT RUN until a workspace runs it.
- **FR-002**: A feature table `pos_forecast_features` in the project catalog and schema MUST hold one row per store, product and date (`feature_date`) for 56 dates: the last 28 days with sales and the 28 days after them.
- **FR-003**: Each row MUST carry every input the F4 champion uses (`FEATURES` in `src/forecast_lib.py`), already computed for that date, so scoring needs no date arithmetic. The values MUST come from the same code as training.
- **FR-004**: The table MUST be rebuilt after every run of the daily forecast, replacing the previous window.
- **FR-005**: The table MUST be published to an online store after each rebuild, as part of the same run, and the online copy MUST hold the same dates as the offline table.
- **FR-006**: For a request with `sale_date = D`, the served model MUST score the features of exactly `(store_id, product_id, D)`. The lookup is an exact match on the three values; the date is stored as a `YYYY-MM-DD` text key and the table has no time series designation (decision Q1).
- **FR-007**: When no row exists for the requested key and date, the endpoint MUST return a documented error, distinguishable for an out-of-horizon date, and MUST NOT return a forecast. Exception, accepted and made visible by the freshness view: between a publish and the endpoint update of the same run, or after a failed update, the endpoint still holds the previous window, so a date that has just left the window answers "no features for store_id, product_id, sale_date" instead of the out-of-horizon error (research R7).
- **FR-008**: The supported request contains only `store_id`, `product_id` and `sale_date`, and the documentation and the recipe say so. The endpoint cannot enforce it: Model Serving lets a caller add feature columns that override the looked-up values for that call, and the served model cannot tell them from looked-up ones (research R6, known limit). This is accepted because it changes only the sender's own answer and invoke rights are limited (FR-016). The response MUST contain `forecast_units`, `p10` and `p90`, from the three champion models with the same rounding and interval rule as the daily forecast.
- **FR-009**: The served model MUST name every feature it expects (the `FEATURES` list checked at predict time) and MUST fail when the looked-up columns differ from those of training. Its MLflow signature declares the request and response fields only (research R5); feature columns are injected by the feature client after the signature is evaluated, so the drift guard is the predict-time check, not the signature.
- **FR-010**: The endpoint MUST be named `retail-demand-forecast` and MUST scale to zero when idle.
- **FR-011**: A freshness view MUST show the last sales date behind the online features, the latest offline sales date and the lag between them.
- **FR-012**: The online store MUST live in one Lakebase project shared with F9, because Free Edition allows one per account. F14 MUST NOT create a Lakebase project: the shared project is a prerequisite documented in the README. F14 MUST use its own schema (`feature_store`) and its own publishing service principal and Postgres role, with no rights on F9's objects, and removing F14's objects MUST leave F9's data untouched (decision Q2). Membership of `retail-hq`, which the publish read needs because of the row filter (research R9), gives the publisher F7's HQ read of F9's row-filtered `gold_forecast_approved`: "no rights on F9's objects" means no explicit grant, and this effect is accepted and recorded.
- **FR-013**: The table, online publishing and endpoint (not the Lakebase project) MUST be declared with the project's bundle where the bundle supports the resource; any step it cannot declare MUST be a script in the repository. The publish job and the deploy step live in a separate bundle `serving/` (as F12's stream pipeline does), because they reference service principals that a default deploy must not require (research R8). The daily run starts the serving job through the task `refresh_serving` and waits for it, so FR-005, the new-champion edge case and SC-006 hold when `serving/` is deployed; when it is not, that task does nothing and `retail_daily` finishes without Lakebase.
- **FR-014**: The README MUST have a section "Scoring the forecast from outside Databricks" with a `curl` recipe, the accepted date range, the errors, the cold-start expectation and the feature-freshness commitment (online features at most one daily run behind).
- **FR-015**: Only token-authenticated callers MUST be accepted. The token for local calls is read from `.env`, which stays out of version control.
- **FR-016**: The scoring service principal MUST have invoke-only rights on the endpoint and read-only rights on the feature table. Publishing MUST use the separate service principal of FR-012.
- **FR-017**: The feature table has per-store rows, so it MUST follow the F7 rule: its own region column and a row filter, and no grant to `account users`.
- **FR-018**: Neither requests nor responses MAY contain personal data.
- **FR-019**: Every workspace step that was not run (smoke test, publishing, endpoint, permissions, latency, freshness in the workspace) MUST be listed in an Unverified section of `gates.md`, and its task ticked `[X] NOT RUN` with a pointer to it. No step, script or example MAY use the `DEFAULT` Databricks profile; the user names one.

### Key Entities

- **Feature row**: store, product, date; the model inputs for that date; the region (for the row filter); the last sales date the build used.
- **Online feature store**: the low-latency copy of the feature rows.
- **Served forecast model**: the three champion models plus the lookup definition.
- **Scoring request and response**: three identifiers in, three numbers out.
- **Freshness record**: online sales date, offline sales date, lag.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The smoke test passes, or `gates.md` states the failure and the chosen fallback, or records it NOT RUN.

SC-002 to SC-006 are measured in a workspace; each one not measured is listed as Unverified (FR-019), not as met.
- **SC-002**: From a laptop, one command with three identifiers returns a valid forecast.
- **SC-003**: For 20 sampled future store, product and date combinations, the served numbers equal the daily forecast table.
- **SC-004**: 100% of out-of-horizon requests return the error and no number, measured while the endpoint's build matches the online copy (`endpoint_matches_online`, research R7). No request returns a number outside the window in any case.
- **SC-005**: A warm call answers in under 2 seconds; a call after scale-to-zero in under 10 seconds.
- **SC-006**: After a successful daily run, the online features are zero runs behind; after one failed publish the view shows it.

## Assumptions

- "Horizon" is anchored on the last day with sales, not on today: the sample data is static.
- Forecasts for the 28 past days are in-sample, because the champion is trained on all history. They exercise the path and are not a measure of accuracy; the README says so. Accuracy stays in `forecast_accuracy`.
- The brief's example `sales_lag_28` as a 28-day sum does not match F4. F4's inputs win (`lag_28` is one day's units; the means are `mean_7_lag28` and `mean_28_lag28`), so the champion is scored unchanged.
- The B2B line (F5) is not part of the response.
- The endpoint is chain-wide: a principal allowed to invoke it can ask about any store, because the online copy does not apply the F7 row filter. Invoke rights are therefore given only to `retail-hq` and the scoring principal.
- "Lag under one pipeline run" means that the online features were built from the same sales data as the latest completed run.
- If the smoke test fails, the brief's fallback "request-side features" breaks User Story 2 (the caller would send the features); choosing it needs the user's approval.
- **Out of scope (F14b)**: Spring Boot adapter integration, the event `retail.sales.forecast.v1`, the client cache, any demo UI.
- **Dependencies**: F4 (champion models and features), F7 (access rules), and an existing Lakebase project shared with F9. F14 does not depend on F9 being deployed.

## Risks

- **Shared Lakebase project**: F9 and F14 are coupled. Deleting, reconfiguring or exhausting the project affects both. F9's deployment contract declares the project as a bundle resource (`postgres_projects.forecast_review`, `prevent_destroy`), so a later F9 deploy must adopt the existing project; creating a second one would fail on Free Edition.
- **Scale-to-zero**: the online feature store documentation lists "Lakebase scale-to-zero is not supported"; Free Edition lists one project "with scale-to-zero compute". The shared project may be unusable as an online store there.
- **Groups on Free Edition**: `specs/008-region-row-filters/gates.md` and `specs/009-forecast-review-app/gates.md` record that account groups such as `retail-hq` cannot be created on Free Edition and that row filters fail closed. FR-016, FR-017 and the `retail-hq` invoke rule are then not satisfiable, and a filtered table may publish no rows. F14 may need a full workspace.
- **Missing keys**: a lookup with no row may hand empty features to the model, which accepts them and returns a number. FR-007 needs an explicit check in the served model.

## Decisions and planning constraints

### Q1. How the endpoint finds the row of a date: exact match

The documentation for online feature stores states that for a time series table only the latest values per key are served online, without point-in-time lookup, and that `lookback_window` applies to training and batch only. As written in the brief, every request would be scored with the newest row (last sales day + 28), whatever `sale_date` says. The documented alternative, chosen here, is an exact-match lookup: the date is stored as a text key, not as a time series column.

This replaces four points of the brief: the time series table, `timestamp_lookup_key`, the 56-day `lookback_window` and the point-in-time online lookup. The 56-date window stays as the content of the table, and a date outside it now has no row, which gives FR-007 directly. Rejected: keeping the time series table and relying on the smoke test.

Sources: `docs.databricks.com/aws/en/machine-learning/feature-store/online-feature-store` and `.../time-series` (read 2026-12-22). Not tried in a workspace. The smoke test as worded in `docs/plan.md` (time series table, two calls, each returning the latest row `<=` its date) is expected to fail for the same reason, so User Story 1 tests the exact-match lookup instead. `docs/plan.md` is amended to match.

### Q2. One Lakebase project, shared with F9

Source: `docs.databricks.com/aws/en/getting-started/free-edition-limitations` (read 2026-12-22): "One Lakebase project per account". The brief's new project `retail-features` therefore cannot exist beside F9's. Planning chooses the shared project's name and which bundle resource owns it. Rejected: a `retail-features` project that F9 would have to move to. The documentation says an existing Lakebase project can serve as the online store (`fe.get_online_store`); not tried. F9's deployment contract names its project `postgres_projects.forecast_review`, with `prevent_destroy`; F9 has not been deployed.

### Notes for planning

- Automatic lookup in serving requires the model to be logged with its lookup definition by the feature engineering client; a standalone Feature Spec is a different object. Planning decides how the brief's "Feature Spec" maps to this.
- The online table's Unity Catalog catalog name must equal its Postgres database name (documented limitation). F9 registers `databricks_postgres` as `retail_review`, so F14 cannot publish through that catalog; planning picks the catalog and database that hold schema `feature_store`.
- Planned files: `src/08_build_feature_table.py`, `src/08b_publish_online_features.py` (holds the request-to-lookup mapping), `databricks.yml`, README.
