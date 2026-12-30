# Feature Specification: Dashboard as code, deployed with the bundle

**Feature Branch**: `nsandrin-clean` (no feature branch; spec directory `specs/007-dashboard-as-code`)

**Created**: 2026-12-28

**Status**: Draft

**Input**: User description: "F8. Dashboard as code, deployed with the bundle. Why: the dashboard is built by hand from `03_dashboard_queries.sql`, so every environment can end up slightly different and changes are not reviewed. User story: as a BI developer, I want the dashboard definition in Git and deployed with the bundle, so that dashboard changes go through review like code. Scope: build the dashboard once, export its definition (`.lvdash.json`) into `src/dashboards/`; add it as a dashboard resource in `databricks.yml`, with catalog and schema as variables; document the edit loop: change in the UI, export, commit, review, deploy. Acceptance: `databricks bundle deploy` to a fresh workspace creates the dashboard with all ten datasets, and it renders after the pipeline and forecast have run; changing a dataset query in the JSON file and redeploying updates the published dashboard; CI from F1 validates the bundle including the dashboard. Touches `databricks.yml`, new `src/dashboards/`, README." Operator constraints: source is `docs/plan.md` (F8, dependency F1; seventh feature by execution order, so the directory is `specs/007-dashboard-as-code`) and the current local code on `nsandrin-clean` (`src/03_dashboard_queries.sql`, `databricks.yml`, `README.md`, `.github/workflows/ci.yml`); accepted designs in `specs/001` to `specs/006` are inputs and are not modified; F4 to F6 (`specs/004` to `specs/006`) are designs, not built code, and their tables and columns are not treated as available; `.specify/memory/constitution.md` is an unfilled template and is not project policy; no workspace access is available while writing this spec, so nothing that needs a workspace is claimed as verified.

## Current State (input for planning)

Observed in the local code on `nsandrin-clean`, not requirements:

- **Dashboard today.** `src/03_dashboard_queries.sql` holds the ten dataset queries for the dashboard "Retail sales and demand", each with a header comment naming the widgets to build. README step 11 tells the operator to build the dashboard by hand from that file and publish it. README describes "ten datasets on three pages". There is no `src/dashboards/` directory and no dashboard definition file in the repository.
- **Hard-coded location.** Every query names its tables as `workspace.retail_demo.<table>`. The bundle's pipeline (`catalog: workspace`, `schema: retail_demo`) and the forecast task parameters (`catalog: workspace`, `schema: retail_demo`) also hard-code the same values. The bundle declares no variables.
- **Bundle today.** `databricks.yml` declares one pipeline (`retail_pipeline`, both pipeline source files) and one job (`retail_daily`: refresh the pipeline, then run the forecast notebook; schedule paused) and a single target `dev` in development mode. It declares no dashboard and no SQL warehouse. README calls the bundle optional (step 13) and lists it as "pipeline with both source files and a daily job".
- **Not created by the bundle.** The schema and volume (`src/00_setup.sql`), the sales data (`src/01_generate_data.py`), the Odoo CRM extract files (`odoo/odoo_extract.py` or the pre-extracted `data/odoo/` folders) and the metric view `sales_metrics` (`src/02_metric_view.sql`) are created by hand-run steps, not by `databricks bundle deploy`. The forecast tables are created only when the forecast notebook runs (as the second job task or by hand).
- **CI today (F1).** `.github/workflows/ci.yml` has three jobs: `lint`, `test` and `bundle-validate`. `bundle-validate` runs `databricks bundle validate --target dev` and needs the repository secrets `DATABRICKS_HOST` and `DATABRICKS_TOKEN`; without them it fails with an explanatory error, and it refuses fork and bot pull requests. Adding a resource to `databricks.yml` puts it under that check automatically. `sqlfluff lint src` lints the SQL files under `src/`.
- **Verification status of the dashboard SQL.** README "Tested so far": the pipeline and dashboard SQL was checked with DuckDB and parsed for Databricks syntax, but has not run in a Databricks workspace. Whether the CI secrets are configured for this repository cannot be seen from the branch.

### The ten datasets and the tables they read

"Defined in code" means the table or view is created by a file on this branch; none of them has been observed in a workspace.

| # | Dataset | Reads | Created by (on this branch) | Needs before it returns rows |
| --- | --- | --- | --- | --- |
| 1 | `kpis_last_30_days` | `gold_daily_sales` | pipeline, `retail_pipeline.sql` | sales data + pipeline run |
| 2 | `monthly_revenue_by_category` | `sales_metrics` (metric view) | hand-run `02_metric_view.sql` (not in the bundle) | pipeline run + metric view created |
| 3 | `store_scorecard` | `sales_metrics` (metric view), rows from 2026-01-01 | hand-run `02_metric_view.sql` (not in the bundle) | pipeline run + metric view created |
| 4 | `promo_lift_by_category` | `gold_promo_lift` | pipeline, `retail_pipeline.sql` | sales data + pipeline run |
| 5 | `actual_and_forecast_weekly` | `gold_daily_sales`, `gold_demand_forecast` | pipeline; forecast notebook | pipeline run + forecast run |
| 6 | `forecast_watchlist` | `forecast_accuracy`, `dim_store`, `dim_product`, `gold_demand_forecast` | forecast notebook; pipeline | pipeline run + forecast run |
| 7 | `b2b_open_pipeline` | `gold_crm_opportunities` | pipeline, `crm_pipeline.sql` | CRM extract files + pipeline run |
| 8 | `retail_vs_b2b_by_quarter` | `gold_store_b2b_monthly` | pipeline, `crm_pipeline.sql` | sales data + CRM extract files + pipeline run |
| 9 | `b2b_win_rate` | `gold_crm_opportunities` | pipeline, `crm_pipeline.sql` | CRM extract files + pipeline run |
| 10 | `b2b_lost_reasons` | `gold_crm_opportunities` | pipeline, `crm_pipeline.sql` | CRM extract files + pipeline run |

### Planned only (F4 to F6 designs), not available

These appear in accepted designs but are not built on this branch. The F8 dashboard MUST NOT depend on them:

- F4 (`specs/004-forecast-prediction-intervals`): columns `forecast_p10`, `forecast_p90` and a run identifier on `gold_demand_forecast`, and a changed dataset 5 that draws the range as a band.
- F5 (`specs/005-b2b-known-demand`): B2B rows and a marker column in `gold_demand_forecast`, and a category on the CRM tables.
- F6 (`specs/006-inventory-stock-cover`): tables `silver_inventory` and `gold_stock_cover` and a new dashboard dataset (it would be the eleventh).

When those features are built, their dashboard changes go through the edit loop defined here.

### Recorded mismatch: KPI comparison widgets

The header of dataset 1 and the README widget table promise **four** counters (revenue, units, gross margin, margin %), **each** with the change against the previous 30 days. Dataset 1 returns four values (`revenue`, `units_sold`, `gross_margin`, `margin_pct`) but only **two** change columns (`revenue_change_pct`, `units_change_pct`). There is no change column for gross margin or for margin %, so two of the four promised comparisons cannot be built from the datasets as they stand. (A change in margin % would also need a definition, for example percentage points rather than a ratio of ratios.) FR-005 sets how F8 handles this.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The dashboard is deployed from the repository (Priority: P1)

A BI developer deploys the bundle to a workspace that has never had the dashboard. The deployment creates the dashboard "Retail sales and demand" with all ten datasets and its pages and widgets, reading the catalog and schema configured for that environment. Once the data is loaded and the pipeline, metric view and forecast have run, every widget shows data. No one has to rebuild anything by hand from the SQL file.

**Why this priority**: This is the core of the feature. Without a definition in the repository that deploys, there is nothing to review and environments keep drifting.

**Independent Test**: In a clean workspace, follow the operator checklist: load data, deploy, run the pipeline, create the metric view, run the forecast, then open the deployed dashboard and confirm ten datasets and that every widget renders without errors. Requires a workspace; until an operator runs it, the result is recorded as pending.

**Acceptance Scenarios**:

1. **Given** a workspace with no dashboard from this project, **When** the operator deploys the bundle, **Then** exactly one dashboard named "Retail sales and demand" (with the environment's usual name prefix, if the target adds one) is created, and it contains exactly the ten datasets listed in Current State with the same names.
2. **Given** the dashboard was deployed and the sales data, CRM extract, pipeline, metric view and forecast are all in place, **When** a user opens the dashboard, **Then** every widget on every page renders data and none shows a query error.
3. **Given** the bundle is deployed with a non-default catalog or schema, **When** the dashboard's datasets run, **Then** they read only from that catalog and schema, and no dataset refers to `workspace.retail_demo` unless that is the configured location.
4. **Given** the dashboard was deployed but the forecast has not run yet, **When** a user opens it, **Then** the sales and B2B widgets that do not need the forecast still render and only the forecast widgets (datasets 5 and 6) show an error or no data, and README says so.

---

### User Story 2 - A dashboard change is reviewed and redeployed (Priority: P2)

A BI developer changes a dataset or a widget, either in the dashboard editor or directly in the definition file, commits the updated definition, gets it reviewed in a pull request, and redeploys. The published dashboard then shows the change. Reviewers see a readable diff of only what changed.

**Why this priority**: Review of dashboard changes is the reason the feature exists, but it builds on Story 1.

**Independent Test**: Change one dataset query in the definition file (for example, a column alias or a filter), check that the diff shows only that change, redeploy, and confirm the published dashboard uses the new query. Revert the same way. Requires a workspace for the redeploy part; the diff part can be checked on the branch.

**Acceptance Scenarios**:

1. **Given** the dashboard is deployed, **When** a developer edits one dataset query in the definition file and redeploys, **Then** the published dashboard runs the edited query and no other dataset or widget changes.
2. **Given** a developer edits the dashboard in the editor and exports it into the repository, **When** they look at the diff, **Then** it contains only their edits, not reformatting, reordering or environment-specific values.
3. **Given** someone edited the deployed dashboard directly in the workspace since the last deployment, **When** the bundle is deployed again, **Then** the operator is told that the workspace copy differs before those edits are replaced, and README says how to bring such edits back into the repository.

---

### User Story 3 - CI validates the bundle including the dashboard (Priority: P3)

A pull request that changes the dashboard definition or its bundle entry gets the same `bundle-validate` check as any other bundle change, so a broken reference (missing file, undeclared variable) is caught before merge.

**Why this priority**: F1 already provides the check; F8 only has to stay inside it. It matters less than the deploy and the edit loop, but it protects them.

**Independent Test**: With CI secrets configured, open a pull request that adds the dashboard and confirm `bundle-validate` passes; then point the dashboard entry at a missing file in a throwaway branch and confirm the check fails. Without secrets, the check fails with its existing credentials message, and the result is recorded as pending, not as passed.

**Acceptance Scenarios**:

1. **Given** the dashboard resource is in the bundle and CI secrets are configured, **When** CI runs on a trusted pull request, **Then** `bundle-validate` passes and its log shows the dashboard was part of the validated configuration.
2. **Given** the dashboard entry references a file that does not exist or a variable that is not declared, **When** CI runs, **Then** `bundle-validate` fails.
3. **Given** the CI secrets are not configured, **When** CI runs, **Then** `bundle-validate` fails with the existing missing-credentials message, and the F8 evidence records bundle validation as pending rather than passed.

---

### User Story 4 - The operator follows one checklist end to end (Priority: P3)

An operator (the BI developer or a maintainer) uses a written checklist for the five manual stages: building the dashboard in the UI once, exporting it, deploying to a clean workspace, updating it (edit and redeploy), and verifying it. They record the outcome of each step, and anything they could not run is marked pending.

**Why this priority**: Most acceptance criteria need a workspace, which the code alone cannot prove. The checklist is how those results are produced and recorded honestly.

**Independent Test**: Read the checklist and confirm it covers the five stages, lists the prerequisites in the right order, and has a place to record each outcome, including "pending".

**Acceptance Scenarios**:

1. **Given** the checklist, **When** an operator follows it in a clean workspace, **Then** every acceptance criterion of F8 maps to at least one checklist step with an expected result.
2. **Given** a step could not be run (no workspace, no CI secrets, no CRM data, forecast not run), **When** the operator records results, **Then** that step is marked pending with the reason, never as passed.

---

### Edge Cases

- **Forecast or CRM data missing.** On a clean workspace the forecast tables exist only after the forecast runs, and the CRM tables have rows only after the extract files are in the volume. Deployment must succeed anyway; datasets 5 and 6 (forecast) and 7 to 10 (CRM) may show errors or no data until then. Dataset 8 returns rows from retail sales even without CRM data, with empty B2B values.
- **Metric view missing.** Datasets 2 and 3 read `sales_metrics`, which the bundle does not create. Until `02_metric_view.sql` runs, those widgets fail. The checklist and README must put that step before verification.
- **Stale year filter.** Dataset 3 keeps only rows from 2026-01-01. Exported as is, the scorecard depends on the generated data covering 2026; F8 does not change this filter (it is recorded, not fixed).
- **Different catalog or schema.** The metric view and the forecast notebook are created in the location their own parameters name. If the bundle variables point the dashboard somewhere else, the dashboard reads empty or missing objects; README must say the values have to match.
- **Export noise.** An export from the editor may carry environment-specific values (warehouse identifiers, user names, workspace paths), reformat the whole file or reorder entries. These must not reach the repository or make the diff unreadable.
- **Workspace copy edited directly.** A redeploy could replace edits made in the workspace. The operator must be warned first (Story 2, scenario 3).
- **Development target prefix.** The `dev` target runs in development mode, which may prefix deployed resource names; the dashboard's displayed name can then differ from "Retail sales and demand" by that prefix only.
- **Two copies of the queries.** After export, the queries exist in both `03_dashboard_queries.sql` and the definition file, and later features (F4 changes dataset 5, F6 adds a dataset) are written against the SQL file. The copies can drift unless one is declared authoritative.
- **Fork and bot pull requests.** `bundle-validate` refuses them by design; a dashboard change from a fork is validated only after a maintainer pushes it to the repository.

## Requirements *(mandatory)*

### Functional Requirements

**Definition in the repository**

- **FR-001**: The repository MUST contain one dashboard definition file for "Retail sales and demand" in a new `src/dashboards/` directory, produced by building the dashboard once in the editor from the ten datasets in `src/03_dashboard_queries.sql` and exporting it.
- **FR-002**: The definition MUST contain exactly the ten datasets listed in Current State, with the same names, and each dataset's query MUST return the same columns as the matching query in `src/03_dashboard_queries.sql` at the time of export. It MUST NOT reference any table or column that exists only in the F4, F5 or F6 designs.
- **FR-003**: The definition MUST contain the widgets named in each dataset's header comment, arranged on three pages (retail sales, forecast, B2B), matching the README widget tables, except where FR-005 says otherwise.
- **FR-004**: The definition MUST NOT name a fixed catalog or schema. Every table reference MUST resolve to the catalog and schema configured for the deployment (FR-007).
- **FR-005**: The four KPI counters MUST match what dataset 1 actually provides: revenue and units each show their change against the previous 30 days; gross margin and margin % show their current value without a comparison. The README widget table and the dataset 1 header comment MUST be corrected to say this. Adding change columns for gross margin and margin % is not part of F8; it can be made later as an ordinary dataset change through the edit loop.
- **FR-006**: The definition file MUST NOT contain secrets, access tokens, workspace URLs, user names or e-mail addresses, or fixed compute identifiers. It MUST be stored in a stable, human-readable layout so that an unchanged dashboard exported twice gives the same file, and a one-query change shows as a small diff.

**Deployment with the bundle**

- **FR-007**: The bundle MUST declare the catalog and the schema as variables, with defaults equal to today's values (`workspace` and `retail_demo`), and the dashboard resource MUST use them. The plan MUST decide and record whether the existing pipeline and forecast task also switch to these variables; if they do not, README MUST state that the variables and the hard-coded pipeline and task values must stay equal.
- **FR-008**: The bundle MUST declare the dashboard as a resource that points at the definition file in `src/dashboards/`, so that deploying the bundle creates the dashboard in a workspace where it does not exist and updates it where it does.
- **FR-009**: The compute the dashboard runs on MUST be chosen per environment (a bundle setting or lookup), not fixed in the definition file. The plan decides how, within Databricks Free Edition limits (one small SQL warehouse).
- **FR-010**: Deploying the bundle MUST succeed whether or not the source tables, metric view or forecast tables already exist; the dashboard then shows data once they do.
- **FR-011**: Redeploying after a change to the definition file MUST update the published dashboard so that it runs the changed definition, without creating a second dashboard.
- **FR-012**: A redeploy over a dashboard that was edited directly in the workspace since the last deployment MUST NOT replace those edits without the operator being warned first. The plan records how the deploy tool behaves and what the operator does about it.
- **FR-013**: F8 MUST NOT add new data objects or change the pipeline, the forecast, the metric view, the Odoo scripts, the CI workflow or the existing job tasks. Changes to `databricks.yml` are limited to the variables, the dashboard resource and what FR-007 and FR-009 need.

**Edit loop and documentation**

- **FR-014**: README MUST document the edit loop: change the dashboard in the editor (or the definition file), export it into `src/dashboards/`, check the diff for environment-specific values and noise, commit, open a pull request for review, merge, deploy. It MUST say how to bring direct workspace edits back into the repository.
- **FR-015**: README MUST name the definition file as the source of truth for the deployed dashboard and say what `src/03_dashboard_queries.sql` becomes (kept as a readable copy that must match the definition, or reduced to a pointer). The plan decides which and records how the two are kept from drifting, given that F4 and F6 designs edit `03_dashboard_queries.sql`.
- **FR-016**: README steps 11 and 13 and the files table MUST be updated: the dashboard comes from the bundle, the bundle creates the pipeline, the daily job and the dashboard, and the hand-built path stays available as a fallback. The run order MUST list what must exist before the dashboard renders: schema and volume, sales data, CRM extract files (for the B2B page), pipeline run, metric view, forecast run.

**Operator checklist and evidence**

- **FR-017**: The feature MUST include a manual operator checklist with ordered steps and an expected result for each, covering:
  1. **UI build**: create the dashboard once from the ten datasets in the editor on a workspace where the data, pipeline, metric view and forecast are in place; build the widgets per FR-003 and FR-005.
  2. **Export**: export the definition into `src/dashboards/`, remove environment-specific values (FR-004, FR-006), and confirm ten datasets and three pages in the file.
  3. **Clean-workspace deploy**: in a workspace with no dashboard from this project, load the data, deploy the bundle, run the pipeline, create the metric view, run the forecast; confirm one dashboard with ten datasets is created.
  4. **Update**: change one dataset query in the definition file, redeploy, confirm the published dashboard uses the change and that no second dashboard appears; revert and redeploy.
  5. **Verification**: open every page and confirm every widget renders; confirm the catalog and schema used; confirm the CI `bundle-validate` result on a pull request that includes the dashboard.
- **FR-018**: The checklist results MUST record for each step: date, environment type (for example Free Edition; no URLs or personal details), outcome (passed, failed, pending) and, for pending or failed, the reason. A step that was not run MUST be recorded as pending, never as passed.
- **FR-019**: Anything that cannot be verified from the branch MUST be marked pending until an operator verifies it. This includes, at minimum: the clean-workspace deploy, rendering of each page, the redeploy update, the warning on a workspace-edited dashboard, and the CI `bundle-validate` pass.
- **FR-020**: The checks that need no workspace SHOULD be runnable offline in the existing test suite: the definition file parses, has exactly the ten dataset names, contains no fixed catalog or schema, no secrets or personal values, and no reference to F4 to F6 planned objects. The plan MUST justify any file this touches outside the F8 "Touches" list.

### Unavailable dependencies (tracked)

| Dependency | Needed for | Status on this branch | Effect on F8 evidence |
| --- | --- | --- | --- |
| A Databricks workspace (clean, for the deploy test) | UI build, export, deploy, update, rendering | Not available while specifying | Those checklist steps are pending until an operator runs them |
| Forecast tables (`gold_demand_forecast`, `forecast_accuracy`) | Rendering datasets 5 and 6 | Created only by running the forecast notebook in a workspace | Forecast page rendering is pending |
| CRM data (Odoo extract files in the volume) and CRM gold tables | Rendering datasets 7 to 10 (and B2B values in 8) | Needs a live extract or the pre-extracted `data/odoo/` upload, then a pipeline run | B2B page rendering is pending |
| Metric view `sales_metrics` | Rendering datasets 2 and 3 | Hand-run notebook, not part of the bundle | Those widgets are pending until it runs |
| Shared CI secrets `DATABRICKS_HOST`, `DATABRICKS_TOKEN` | `bundle-validate` in CI | Cannot be confirmed from the branch | CI validation is pending until a trusted run passes |
| F4, F5, F6 builds | Nothing in F8 | Designs only | Not used; their dashboard changes come later through the edit loop |

### Key Entities

- **Dashboard definition**: the exported description of "Retail sales and demand": ten datasets (name and query), three pages, widgets bound to dataset columns. Stored once in the repository; deployed to each environment.
- **Dataset**: a named query in the definition. Its name and columns match the query of the same name in `03_dashboard_queries.sql` (Current State table).
- **Deployment variables**: catalog and schema for an environment, with defaults `workspace` and `retail_demo`; the dashboard's table references resolve through them.
- **Deployed dashboard**: the dashboard a deployment creates or updates in a workspace; exactly one per environment.
- **Operator checklist result**: per step, date, environment type, outcome (passed, failed, pending) and reason.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A deployment to a clean workspace creates exactly 1 dashboard containing exactly 10 datasets whose names match the 10 in the Current State table (operator-verified; pending until run).
- **SC-002**: After the data load, pipeline, metric view and forecast have run, 100% of widgets on all three pages render data with no query errors (operator-verified; pending until run).
- **SC-003**: After a one-query change to the definition file and a redeploy, the published dashboard runs the changed query, 0 other datasets change, and the environment still has exactly 1 dashboard (operator-verified; pending until run).
- **SC-004**: Exporting an unchanged dashboard twice yields an identical file, and a one-query change produces a diff limited to that dataset (verifiable on the branch once the file exists).
- **SC-005**: The committed definition contains 0 fixed catalog or schema names, 0 secrets, URLs, user names or fixed compute identifiers, and 0 references to F4 to F6 planned objects (verifiable on the branch).
- **SC-006**: A trusted CI run on a pull request containing the dashboard passes `bundle-validate`, and a run with a deliberately broken dashboard reference fails it (pending until CI secrets are confirmed).
- **SC-007**: A BI developer new to the project can make and ship a one-query dashboard change by following README alone, from editor change to redeploy, without rebuilding the dashboard by hand.
- **SC-008**: Every F8 acceptance criterion maps to at least one operator checklist step, and 100% of steps not run carry the status pending with a reason.

## Assumptions

- Spec directory `specs/007-dashboard-as-code` is fixed by the operator; work stays on `nsandrin-clean` with no feature branch.
- "All ten datasets" means the ten in `src/03_dashboard_queries.sql` today. F4's changed dataset 5 and F6's eleventh dataset are not part of F8; when built, they change the definition through the edit loop.
- The KPI mismatch is resolved by exporting what the data supports (FR-005), not by adding columns; this keeps F8 a packaging change. Adding the two missing change columns is a reasonable later edit and a natural first use of the edit loop.
- The metric view stays a hand-run step; adding it to the bundle or job is out of scope. The operator checklist and README carry the ordering instead.
- The dashboard is published within the same workspace for the deploying user's audience; sharing and permission design beyond what the deploy creates by default is out of scope.
- The dashboard runs on the workspace's existing SQL warehouse (Free Edition has one); no compute is created by F8.
- The existing `dev` target remains the only target; more targets can reuse the variables later.
- `docs/plan.md` and accepted specs `specs/001` to `specs/006` are not modified. The constitution file is an unfilled template and adds no constraints.
- No verification beyond reading the branch was done while writing this spec; every workspace and CI outcome above is pending.
