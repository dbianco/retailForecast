# Feature Specification: Dashboard as Code, Deployed with the Bundle

**Feature Branch**: `feature/F8-dashboard-as-code`

**Created**: 2026-12-21

**Status**: Completed (2026-12-21), workspace gates pending

**Input**: User description: "F8. Dashboard as code, deployed with the bundle. The dashboard is built by hand from the dashboard queries file, so every environment can end up slightly different and changes are not reviewed. As a BI developer, I want the dashboard definition in Git and deployed with the bundle, so that dashboard changes go through review like code. Scope: build the dashboard once and export its definition into a dashboards folder; add it as a dashboard resource of the bundle, with catalog and schema as variables; document the edit loop (change in the UI, export, commit, review, deploy). Acceptance: deploying to a fresh workspace creates the dashboard with all its datasets and it renders once the pipeline and forecast have run; changing a dataset query in the file and redeploying updates the published dashboard; the F1 CI validates the bundle including the dashboard."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One deploy creates the whole dashboard (Priority: P1)

A BI developer deploys the project to a fresh workspace and the "Retail sales and demand" dashboard appears, published, with every dataset and widget on all its pages. No manual step in the dashboard editor is needed. Once the pipeline and the forecast have run, every widget shows data.

**Why this priority**: This is the core value. Today every environment needs hand-building from the query file, so environments drift. Without a reproducible deploy nothing else in this feature matters.

**Independent Test**: Deploy to an empty workspace, run the daily job, open the dashboard and check that all datasets exist and every widget renders data.

**Acceptance Scenarios**:

1. **Given** a workspace with no dashboard, **When** the project is deployed, **Then** the dashboard exists and is published with all datasets and all pages.
2. **Given** the deploy happened before the pipeline and forecast ran, **When** the daily job completes, **Then** every widget renders without error and without manual changes.
3. **Given** a different catalog and schema are supplied at deploy time, **When** the project is deployed, **Then** every dataset reads from those, not from the defaults.
4. **Given** the dashboard already exists from a previous deploy, **When** the project is deployed again with no changes, **Then** nothing visible changes and no duplicate dashboard appears.

---

### User Story 2 - Dashboard changes are reviewed like code (Priority: P1)

A BI developer edits a dataset query in the dashboard definition file, opens a pull request, and a reviewer sees the exact change as a readable diff. After merge and redeploy, the published dashboard shows the change.

**Why this priority**: Reviewed change is the stated reason for the feature. The definition must live in Git in a form that diffs well.

**Independent Test**: Change one dataset query in the file, redeploy, and confirm the published dashboard reflects it and nothing else changed.

**Acceptance Scenarios**:

1. **Given** the definition file in Git, **When** a dataset query is changed and the project is redeployed, **Then** the published dashboard uses the new query.
2. **Given** a change to one dataset, **When** a reviewer looks at the diff, **Then** only that dataset's lines are changed, with no unrelated reordering or noise.
3. **Given** someone edited the dashboard in the workspace UI without exporting, **When** the project is redeployed, **Then** the Git version is the one that ends up published, and the documentation says so.

---

### User Story 3 - A documented edit loop (Priority: P2)

A BI developer who prefers the visual editor can follow written steps: change the dashboard in the UI, export the definition, commit it, get it reviewed and deploy it. The steps also explain how to keep catalog and schema as variables so an exported file stays portable.

**Why this priority**: Most dashboard authors will keep using the UI. Without a clear loop, exports will break portability or be forgotten.

**Independent Test**: A person who has not seen the project follows the written steps to make a small UI change and gets it deployed through a pull request.

**Acceptance Scenarios**:

1. **Given** the README, **When** a developer follows the edit loop, **Then** a UI change ends up committed and deployed without hand-editing the file.
2. **Given** an exported file with hard-coded catalog and schema, **When** the developer follows the documented step for variables, **Then** the file is made portable again.

---

### User Story 4 - CI catches a broken dashboard definition (Priority: P2)

When a pull request changes the dashboard definition or the bundle, the existing CI checks fail if the definition is not valid JSON, if the bundle does not validate with the dashboard included, or if a dataset query is no longer valid for the project's data.

**Why this priority**: It stops a broken dashboard reaching a deploy, but the feature delivers value even before this safety net.

**Independent Test**: Open a pull request that corrupts the definition and confirm CI fails; revert it and confirm CI passes.

**Acceptance Scenarios**:

1. **Given** a definition file that is not valid, **When** CI runs, **Then** it fails and names the file.
2. **Given** a valid definition, **When** CI runs, **Then** the bundle validation passes with the dashboard included.
3. **Given** the dashboard definition, **When** CI runs, **Then** it checks that the datasets in the file match the datasets in the project's dashboard query file, so the two cannot drift silently.

---

### Edge Cases

- A dataset reads a table that does not exist yet (deploy before the first pipeline run): the dashboard is created and widgets show an error or empty state until the data exists, and this is documented as expected.
- The dashboard was renamed or deleted in the workspace by hand: a redeploy restores it from Git.
- The target workspace has no SQL warehouse chosen for the dashboard: the deploy must use a defined warehouse setting, and fail with a clear message if none is available.
- Several people deploy to the same workspace with different catalogs: each deployment keeps its own dashboard and does not overwrite the others.
- The export from the UI embeds environment-specific values (catalog, schema, warehouse id): the edit loop tells the developer to replace them with variables before committing.
- A widget exists in the UI that has no dataset in the file, or the reverse: the consistency check fails.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST contain the full definition of the "Retail sales and demand" dashboard (all datasets, pages and widgets) in a single text file in the dashboards folder, suitable for line-by-line review.
- **FR-002**: The project bundle MUST declare the dashboard as a deployable resource, so that a normal deploy creates or updates it, published.
- **FR-003**: Catalog and schema MUST be variables of the bundle, with the current values as defaults, and every dataset query MUST use them instead of hard-coded names.
- **FR-004**: The dashboard MUST include every dataset in the project's dashboard query file (eleven at the time of writing; the original request said ten), with the same query logic as that file.
- **FR-005**: Deploying to a fresh workspace MUST need no manual step in the dashboard editor.
- **FR-006**: After the pipeline and the forecast have run, every widget MUST render data in a freshly deployed dashboard.
- **FR-007**: Changing a dataset query in the definition file and redeploying MUST update the published dashboard.
- **FR-008**: A redeploy with no changes MUST NOT create a second dashboard or change its published content.
- **FR-009**: The README MUST document the edit loop: change in the UI, export, replace environment-specific values with variables, commit, review, deploy. It MUST also state that the Git version wins on the next deploy.
- **FR-010**: The existing CI MUST validate the bundle including the dashboard, and MUST fail on an invalid definition file.
- **FR-011**: CI MUST check that the dataset names in the definition file match those in the dashboard query file, so the two sources stay consistent. (Which of the two is the source of truth is an assumption below.)
- **FR-012**: Project documents that describe how to build the dashboard by hand (README steps, query file header) MUST be updated to point to the deployed definition.
- **FR-013**: Documents and code written for this feature MUST follow the project conventions (English source, no change to the sample data).

### Key Entities *(include if feature involves data)*

- **Dashboard definition**: The reviewed, versioned description of the dashboard: its datasets (name and query), pages and widgets.
- **Deployment variables**: Catalog and schema (and the warehouse the dashboard runs on) chosen per deployment, with project defaults.
- **Dataset**: A named query feeding one or more widgets. Each corresponds to one entry in the dashboard query file.
- **Edit loop**: The documented path from a UI change to a reviewed, deployed change.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A fresh-workspace deploy followed by one run of the daily job produces a published dashboard with 100% of datasets present and 100% of widgets rendering data, with zero manual dashboard-editor steps.
- **SC-002**: A one-query change in the definition file shows up in the published dashboard after one redeploy, and the pull request diff for it touches only the affected lines.
- **SC-003**: Two deployments of the same commit to two workspaces (or two catalogs) show identical dashboard content apart from the data.
- **SC-004**: A pull request that breaks the definition (invalid file, missing dataset, or failed bundle validation) is blocked by CI in 100% of tried cases.
- **SC-005**: A developer new to the project completes the documented edit loop for a small UI change in under 30 minutes.

## Assumptions

- The dashboard is built once in a workspace that already has the pipeline and forecast tables, then exported to seed the definition file.
- The request says "ten datasets", but the query file has eleven (the stock cover dataset was added by F6). The feature covers all datasets in the query file, eleven today.
- After this feature the definition file is the source of truth for the dashboard; the query file stays as readable documentation and its datasets are kept consistent by the CI check (FR-011). Retiring the query file is out of scope.
- A published dashboard on a SQL warehouse available in Free Edition (one small warehouse) is sufficient; embedding credentials are not changed from the workspace default.
- The Genie space, metric view and forecast notebook are unchanged by this feature.
- The pipeline, forecast and stock cover tables and views keep their names; this feature does not alter them.
- Forecast band settings that the README says are configured by hand in the UI are captured in the exported definition, so that hand step goes away.
- The CI cannot deploy to a real workspace, so it validates structure and consistency only; the real deploy is verified manually once.
