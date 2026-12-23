# Feature Specification: Region-Based Access to Sales and B2B Data

**Feature Branch**: `feature/F7-region-row-filters`

**Created**: 2026-12-21

**Status**: Completed (2026-12-23), workspace gates pending

**Input**: User description: "F7. Region-based access with Unity Catalog row filters. Today anyone with access to the schema sees every region's sales and every B2B account; a real rollout needs regional managers to see only their area. As a regional manager, I want to see only my region's stores and B2B accounts, so that sensitive figures stay within each region. Scope: groups per region (for example `retail-region-centro`) plus a `retail-hq` group that sees everything; a SQL function used as a row filter on `gold_daily_sales`, `gold_crm_opportunities` and `gold_store_b2b_monthly`, based on group membership; a column mask on customer email in `dim_crm_customer` for non-HQ users; verify that the dashboard, the metric view and Genie respect the filters. Acceptance: a user in the Centro group gets only Centro rows from all three tables, from SQL, the dashboard and Genie; HQ users see all regions; users in no group see no rows; filters are defined in a versioned SQL file and applied by the setup, not by hand. Touches: new `src/05_access_control.sql`, README, Genie instructions. Security: test with real non-admin users, because admins may bypass filters."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A regional manager sees only their region (Priority: P1)

A regional manager queries sales, B2B opportunities and the store-by-month comparison and gets only the rows of their own region's stores. Another region's per-store and per-region figures are not visible, not even as part of a total. Chain-wide summaries (FR-013), such as promotion lift computed across all stores and the list of planned promotions, remain visible.

**Why this priority**: This is the reason for the feature.

**Independent Test**: Sign in as a real non-admin user who belongs only to the Centro group, query the three tables and the official KPI view, and check that every row and total is Centro.

**Acceptance Scenarios**:

1. **Given** a non-admin user in the Centro group only, **When** they query `gold_daily_sales`, `gold_crm_opportunities` or `gold_store_b2b_monthly`, **Then** every row returned belongs to the Centro region.
2. **Given** the same user, **When** they query the KPI view `sales_metrics` without any filter, **Then** totals equal the Centro totals an HQ user obtains by filtering on Centro.
3. **Given** the same user, **When** they explicitly ask for another region's store, **Then** they get an empty result, not an error that reveals figures.
4. **Given** a user in two region groups, **When** they query, **Then** they see the union of both regions and nothing else.

---

### User Story 2 - HQ sees everything and everyone else sees nothing (Priority: P1)

Head office users keep the full view. A user who can reach the data but belongs to no recognised group sees no rows. The daily refresh and forecast keep producing complete results after the restrictions are in place.

**Why this priority**: Access that fails open gives no protection, and restrictions that empty the pipeline or the HQ view break the demo.

**Independent Test**: Compare row counts and totals as an HQ user before and after the restrictions; query as a user in no group; run the daily job and compare its output tables.

**Acceptance Scenarios**:

1. **Given** a user in `retail-hq`, **When** they query the three tables, **Then** row counts and totals equal those from before the restrictions.
2. **Given** a user in no region group and not in `retail-hq`, **When** they query the three tables, **Then** they get zero rows.
3. **Given** the restrictions are applied, **When** the daily job runs, **Then** all derived tables and the forecast hold the same data as without restrictions.
4. **Given** a B2B opportunity with no store, and therefore no region, **When** a regional manager queries, **Then** it is not shown; an HQ user sees it.

---

### User Story 3 - Dashboard and Genie respect the same rules (Priority: P2)

A regional manager opens the dashboard or asks Genie a question and sees only their region, with no extra setting per tool.

**Why this priority**: Business users use these two surfaces. It depends on stories 1 and 2.

**Independent Test**: As a Centro user, open every dashboard page and ask Genie the sample questions; check that no other region's store or figure appears.

**Acceptance Scenarios**:

1. **Given** a Centro user, **When** they open the published dashboard, **Then** every widget that shows store, region or customer data shows Centro only, including filter value lists; chain-wide summaries (FR-013) are unchanged.
2. **Given** a Centro user, **When** they ask Genie for revenue by region or for the forecast and B2B pipeline of another region's store, **Then** no other region's data is returned.
3. **Given** an HQ user and a Centro user open the dashboard one after the other, **When** results are cached, **Then** neither sees the other's figures.

---

### User Story 4 - Customer email is hidden from non-HQ users (Priority: P2)

Only head office users read business customers' email addresses.

**Why this priority**: It protects contact data, separately from the regional split.

**Independent Test**: Read the customer email as an HQ user and as a regional user.

**Acceptance Scenarios**:

1. **Given** an HQ user, **When** they read `dim_crm_customer`, **Then** emails appear in full.
2. **Given** a non-HQ user, **When** they read `dim_crm_customer`, **Then** emails are masked.

---

### User Story 5 - Access rules are versioned and applied by setup (Priority: P3)

A platform owner reviews the access rules in Git and gets them applied by the project's setup on a fresh workspace, with no hand edits.

**Why this priority**: It keeps the rules reviewable and reproducible; the protection itself is delivered by the stories above.

**Independent Test**: Deploy to a fresh workspace where the groups exist, run the setup, and repeat stories 1 and 2; run the setup a second time.

**Acceptance Scenarios**:

1. **Given** a fresh workspace with the groups, **When** the setup runs, **Then** all restrictions are active without manual steps on any table.
2. **Given** the restrictions are already applied, **When** the setup or the daily job runs again, **Then** it succeeds and the restrictions remain.

### Edge Cases

- A row whose region is empty or not one of the known regions: visible to HQ only.
- A new region with no group yet: visible to HQ only until its group is added.
- Workspace administrators and table owners may see data differently from ordinary users, so their results are not evidence that the rules work.
- A table is rebuilt by a refresh: its restriction must not be lost, and there must be no window in which it is readable without it.
- A group does not exist when the setup runs: the result must never be wider access.
- The identity that refreshes the data is not in `retail-hq`: derived tables must not silently become partial or empty.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: There MUST be one access group per region in the store list (AMBA, Centro, Cuyo, NOA, Patagonia, Costa), named `retail-region-<region in lowercase>`, plus `retail-hq`.
- **FR-002**: Users MUST see, in `gold_daily_sales`, `gold_crm_opportunities` and `gold_store_b2b_monthly`, only rows of regions whose group they belong to; `retail-hq` members see all rows.
- **FR-003**: Users in none of these groups MUST see no rows. Rows without a known region MUST be visible to `retail-hq` only.
- **FR-004**: The rule MUST depend on the person asking, and MUST hold for direct queries, the KPI view `sales_metrics`, the published dashboard and Genie.
- **FR-005**: Customer email in `dim_crm_customer` MUST be readable by `retail-hq` members only; others see a masked value.
- **FR-006**: The access rules MUST be defined in a versioned SQL file (`src/05_access_control.sql`) and applied by the project setup, repeatably, with no manual per-table step.
- **FR-007**: The pipeline, the forecast and the stock cover step MUST keep processing all regions after the restrictions are applied.
- **FR-008**: Every other table or view that the dashboard or Genie reads and that holds figures or records of a store (stores, forecast and its history, forecast accuracy, stock cover, B2B contracts, known B2B units) MUST follow the same rule as FR-002 and FR-003.
- **FR-009**: The business customer's email MUST be added to the data the extract delivers and to `dim_crm_customer`, so that FR-005 applies to it. No other personal data is added.
- **FR-010**: Regional users MUST see in `dim_crm_customer` only customers with at least one opportunity in one of their regions; customers with none are visible to `retail-hq` only.
- **FR-011**: The README MUST describe the groups, who sees what, how to apply the rules and how to verify them with non-admin users; the Genie instructions MUST state that results are limited to the asker's regions and that an empty result can mean no access.
- **FR-012**: Users outside `retail-hq` MUST NOT be able to read the raw files, the raw and intermediate tables, or any other table holding regional records that FR-002, FR-008 and FR-010 do not restrict (for example the audit of deleted records).
- **FR-013**: Chain-wide reference data and summaries with no store or region figures (products, promotions, promotion lift, B2B data-quality counts) MUST stay visible to all users of the demo who belong to a recognised group.

### Key Entities

- **Region**: the area a store belongs to; the unit of access.
- **Access group**: a set of users; one per region plus head office.
- **Protected table**: a table or view whose rows are limited by the asker's groups.
- **Customer contact data**: the email of a business customer, readable by head office only.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A regional user receives 0 rows from other regions across every object named in FR-002, FR-008 and FR-010, the KPI view, the dashboard and the Genie sample questions. Chain-wide objects (FR-013) are returned unchanged and are not counted here.
- **SC-002**: A head office user's row counts and totals are identical before and after the change.
- **SC-003**: A user in no group receives 0 rows from the three tables.
- **SC-004**: The six regional results add up to the head office total, apart from rows without a region.
- **SC-005**: A fresh environment with the groups in place is protected after one setup run, with 0 manual table changes.
- **SC-006**: Verification is recorded with at least three real non-admin users: one regional, one head office, one in no group.

## Assumptions

- The groups and their members are created by a workspace administrator; the setup does not create users or assign membership.
- Real non-admin test users are available. Admin results alone do not count.
- Not yet confirmed: that Databricks Free Edition supports groups that the access rules can read, row filters, column masks and extra non-admin users. Free Edition has no account console. `docs/plan.md` requires confirming this before implementation; if it is not available, the README must state that the feature needs a full workspace.
- Planning must settle how restrictions attach to pipeline-managed tables; it may require declaring them in the pipeline definitions in addition to `src/05_access_control.sql`.
- The dashboard already runs each query as the viewer (no embedded credentials, from F8); this stays.
- The three clarifications (protection scope, missing email column, customer list) were decided by the specification author on 2026-12-21, after the coordinator stopped without answering. They are open to revision before planning.
- A customer with opportunities in several regions is visible to each of those regions.
- The low cover alert runs as its owner; who receives it is out of scope.
- The data is synthetic; the feature demonstrates the control pattern.
- Restricting who can write data or manage the groups is out of scope.
