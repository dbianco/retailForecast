# Feature Specification: Forecast Review and Approval App

**Feature Branch**: `feature/F9-F10-planner-app-and-health-writeback`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "F9. Forecast review and approval app (Databricks App + Lakebase). Planners often know things the model does not, like a local event or a store renovation; there is no way to adjust the forecast or record who approved what. As a demand planner, I want to review next week's forecast for my stores, adjust it with a reason, and approve it, so that orders are based on an agreed number with an audit trail. Scope: a Databricks App (for example Streamlit or Dash) showing forecast and interval per store and category (from F4); adjustments and approvals stored in Lakebase (Postgres): who, when, original value, new value, reason; Lakebase table synced back to the lakehouse as `gold_forecast_approved`; app permissions through Unity Catalog and the app's own sign-in. Acceptance: a planner can adjust a store-category-week value, add a reason, and approve, and the change appears in `gold_forecast_approved` after sync; every change is recorded with user and timestamp, and approved weeks can no longer be edited; the app loads one store's forecast in under 2 seconds. Touches: new `apps/forecast_review/`, `databricks.yml` (app and database resources), README. Security: validate all input server-side, use parameterized queries to Lakebase, no service credentials in the app code."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A planner reviews next week's forecast (Priority: P1)

A demand planner signs in, picks one of their stores and sees, for each product category, next week's forecast with its low and high estimate, and whether that week is still open, adjusted or approved.

**Why this priority**: Nothing can be adjusted or approved before it can be seen, and on its own it already tells planners what to expect and how uncertain it is.

**Independent Test**: Sign in as a planner, open one store and compare every category value with the latest forecast in the lakehouse.

**Acceptance Scenarios**:

1. **Given** a signed-in planner with access to a store, **When** they open it, **Then** they see one line per category with the forecast, low and high estimate for the first reviewable week, and its status.
2. **Given** the same planner, **When** they choose another reviewable week, **Then** the values and statuses of that week are shown.
3. **Given** a planner whose regions do not include a store, **When** they try to open it, including by altering the request, **Then** no figure of that store is returned.
4. **Given** a signed-in user with no access to any store, **When** they open the app, **Then** they see that they have no stores and no figures.

---

### User Story 2 - A planner adjusts a value and gives a reason (Priority: P1)

The planner changes one store-category-week value because of something the model cannot know, and writes why. The app keeps the model's value, the new value, the reason, the planner and the time.

**Why this priority**: It is the knowledge the feature exists to capture.

**Independent Test**: Adjust one value with a reason, reload, and read the history of that line.

**Acceptance Scenarios**:

1. **Given** an open week, **When** the planner enters a new value and a reason and saves, **Then** the line shows the new value next to the model's value and is marked adjusted.
2. **Given** an open week, **When** the planner saves without a reason, or with a value that is negative, not a whole number or above the allowed maximum, **Then** nothing is saved and the app says why.
3. **Given** an adjusted line, **When** it is adjusted again, **Then** both changes remain in the history, each with its user and time.
4. **Given** two planners have the same line open, **When** the second saves after the first, **Then** the second is told the line changed and must reload before saving.

---

### User Story 3 - A planner approves and the week is locked (Priority: P1)

The planner approves a store-category-week, adjusted or not. From then on the number is the agreed one and cannot be edited.

**Why this priority**: Orders need one agreed number with an audit trail.

**Independent Test**: Approve a line, then try to edit and to approve it again, both through the screen and with a direct request.

**Acceptance Scenarios**:

1. **Given** an open or adjusted line, **When** the planner approves it, **Then** the approved value, user and time are recorded and the line is shown as approved.
2. **Given** an approved line, **When** anyone tries to change or approve it again, **Then** the attempt is refused and the record is unchanged.
3. **Given** an approved line, **When** a new forecast run changes the model's value, **Then** the approved value and the model value it was compared with stay as recorded.

---

### User Story 4 - Approved numbers are available in the lakehouse (Priority: P2)

Analysts and ordering processes read approved numbers from `gold_forecast_approved`, with who approved them and why they differ from the model.

**Why this priority**: It carries the agreed number to where orders are prepared. It depends on story 3.

**Independent Test**: Approve an adjusted line, run the sync and query the table as an HQ user and as a regional user.

**Acceptance Scenarios**:

1. **Given** an approved line, **When** the sync runs, **Then** `gold_forecast_approved` holds one row for that store, category and week with the model value, approved value, reason, users and times.
2. **Given** the sync runs again with nothing new, **Then** the table has no duplicate or changed rows.
3. **Given** a regional user, **When** they query the table, **Then** they see only rows of their regions.

### Edge Cases

- No forecast exists, or the latest one covers no complete upcoming week: the app says so and offers no editing.
- A new forecast run arrives while a planner is editing: saving or approving against the old value is refused until they reload.
- A new forecast run changes the model value of an adjusted line that is not yet approved: the adjusted value is kept, both model values are visible and the planner is warned.
- A new value outside the low-high range: allowed, with a visible warning.
- The same request is submitted twice (double click, retry): one record results.
- The store of the change service is unavailable or waking up: the planner gets a clear message and nothing is shown as saved unless it was.
- A sync fails: approvals are kept and appear at the next successful sync.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Users MUST sign in with their workspace identity; every record MUST carry that identity, never one typed by the user.
- **FR-002**: Users MUST see and change only stores of regions they are entitled to, following the F7 groups (`retail-region-<region>`, `retail-hq`). This MUST be enforced on the server for every read and write.
- **FR-003**: Every member of a region group MUST be able to adjust and approve the lines of that region, and `retail-hq` members those of all regions; no separate planner permission exists.
- **FR-004**: The app MUST show, per store, category and week, the forecast, low and high estimate, status (open, adjusted, approved) and the change history.
- **FR-005**: A week is Monday to Sunday; only weeks fully covered by the latest forecast and not yet started as of that forecast MUST be reviewable.
- **FR-006**: A value per category and week MUST be the total of the daily values of its products; the low and high values are the totals of the daily bounds and MUST be labelled as an approximate, wider range.
- **FR-007**: Adjustments and approvals MUST apply to the retail forecast only; known B2B units (F5) MUST be shown beside it and never added into the model, adjusted or approved values.
- **FR-008**: Users MUST be able to adjust an open value only with a non-blank reason of at most 500 characters; the new value MUST be a whole number from 0 to 100,000.
- **FR-009**: Users MUST be able to approve a store-category-week with or without an adjustment.
- **FR-010**: An approved store-category-week MUST NOT be editable, re-approvable or removable through the app, by anyone.
- **FR-011**: Every adjustment and approval MUST be kept as a new record with user, time, original value, new value, reason (required for adjustments) and the forecast run it was based on; records MUST NOT be overwritten or deleted by the app.
- **FR-012**: A change based on a line or forecast that has changed since it was shown MUST be refused.
- **FR-013**: All input MUST be validated on the server, and user input MUST never be able to alter the meaning of a data request.
- **FR-014**: The app's code and repository files MUST contain no passwords, tokens or keys.
- **FR-015**: Approved lines MUST be copied to `gold_forecast_approved`, one row per store, category and week, with region, model value, approved value, whether it was adjusted, the latest reason, and the adjusting and approving users and times. Unapproved lines MUST NOT appear.
- **FR-016**: The copy MUST be repeatable without duplicates, MUST run as part of the daily job and MUST also be runnable on demand.
- **FR-017**: `gold_forecast_approved` MUST follow the F7 access rule (row filter by region) and be readable only after that rule is in place.
- **FR-018**: The model's forecast tables MUST NOT be changed by adjustments or approvals.
- **FR-019**: The app, its data store and their permissions MUST be defined in the project bundle, and the README MUST describe setup, who can do what, the sync and how to verify it.

### Key Entities

- **Review line**: one store, category and week; its model value and range, current value and status.
- **Change record**: one adjustment or approval of a line: user, time, original value, new value, reason, forecast run.
- **Approved forecast**: the final state of an approved line as published in the lakehouse.
- **Planner**: a signed-in user with the regions they may review.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: One store's forecast is on screen in under 2 seconds in 95% of loads after the app and its data store are awake.
- **SC-002**: A planner can adjust a value, add a reason and approve it in under 1 minute.
- **SC-003**: 100% of accepted adjustments and approvals have a user, time, original value and new value.
- **SC-004**: 0 attempts to edit an approved line succeed, whether made from the screen or directly.
- **SC-005**: 100% of approved lines appear exactly once in `gold_forecast_approved` after one sync.
- **SC-006**: A regional user receives 0 figures from other regions, in the app and in `gold_forecast_approved`.

## Assumptions

- "Next week" is relative to the forecast, not the calendar: the demo data is synthetic and static, so the default is the first reviewable week of the latest forecast. Later weeks in the 28-day horizon can also be reviewed.
- Approval is per store-category-week, not per whole store-week. The same person may adjust and approve. There is no re-open or correction of an approved line.
- Adjustments are at category level only; they are not split back to products or days.
- Using approved numbers in stock cover, order suggestions, the dashboard, Genie or model training is out of scope, as are notifications and bulk upload.
- F4 (intervals) and F7 (region groups and filters) are in place in the codebase; F7 has not been verified in a workspace.
- Free Edition: the published limits (checked 2026-12-21) allow up to 3 apps, which stop 24 hours after start or redeploy, and 1 Lakebase project that scales to zero. It is not confirmed that an app can act with the signed-in user's permissions and groups there, or how Lakebase data can be copied back to the lakehouse. `docs/plan.md` requires confirming this before implementation; if unavailable, the README must say the feature needs a full workspace.
- FR-003 and FR-007 were decided by the specification author on 2026-12-21, after the coordinator stopped without answering. They are open to revision before planning.
- The app technology and the copy mechanism are planning decisions.
- Confirmed by the coordinator on 2026-12-21 (T001):
  - SC-001: the under-2-seconds target applies to 95% of warm loads only.
  - FR-003: every `retail-region-<region>` member may adjust and approve for their region, `retail-hq` members across all regions.
  - FR-007: B2B units are shown beside the retail forecast and are never merged into the approved value.
