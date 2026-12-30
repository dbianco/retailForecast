---

description: "Task list for F8: dashboard as code, deployed with the bundle"
---

# Tasks: Dashboard as code, deployed with the bundle

**Input**: Design documents from `specs/007-dashboard-as-code/`: spec.md (FR-001 to FR-020, SC-001 to SC-008), plan.md, research.md (R1–R12), data-model.md (Part A actual objects, Part B planned F4–F6 objects, Part C configuration entities), contracts/ (`dashboard-definition.md` C-D, `bundle-resource.md` C-B, `operator-checklist.md` C-O), quickstart.md, and reviews/plan-review.md (four warnings, resolved below).

**Sources**: only the branch `nsandrin-clean`: the ten datasets in `src/03_dashboard_queries.sql`, the current `databricks.yml` and `README.md`. `.github/workflows/ci.yml` is read only to see what `bundle-validate` runs. It is not changed. Accepted specs `specs/001`–`specs/006` are not changed. `.specify/memory/constitution.md` is an unfilled template and adds no gates.

**Branch**: all work stays on `nsandrin-clean`. No feature branch.

**Tests**: Requested. FR-020 asks for offline checks in the existing test suite, and plan part 5 / research R10 define them as `tests/test_dashboard_definition.py`. It uses the standard library only and adds no new dependency. In each story, write the tests first and confirm they fail before the matching implementation.

**Organization**: tasks are grouped by user story (US1 P1, US2 P2, US3 P3, US4 P3). Operator tasks that need a Databricks workspace or CI secrets are tagged **[workspace]** or **[CI-secrets]**. They stay **pending** until an operator actually runs them (see "Tracked dependencies").

**Field citations**: constrained fields are cited as `data-model.md <Entity>.<field>`. The entities in Part C are `DashboardDefinition` (the definition file), `DeploymentVariables` (`databricks.yml` → `variables`), `DeployedDashboard` and `OperatorChecklistResult`.

## Invariants for every task

- **F8 only.** There is no F7 region work. Nothing reads or adds region-hierarchy objects.
- **Actual objects only.** The definition reads only the objects in data-model.md Part A (`gold_daily_sales`, `sales_metrics`, `gold_promo_lift`, `gold_demand_forecast`, `forecast_accuracy`, `dim_store`, `dim_product`, `gold_crm_opportunities`, `gold_store_b2b_monthly`). It never reads the planned F4–F6 objects in Part B (`forecast_p10`, `forecast_p90`, `model_set_run_id`, `demand_type`, `silver_inventory`, `gold_stock_cover`, `stock_cover_watchlist`, the dataset 5 band, the CRM category). Those designs are not built code.
- **Scope (FR-013).** No change to the pipeline SQL, the notebooks, `02_metric_view.sql`, `odoo/`, `genie/`, `requirements-*.txt` or `.github/workflows/ci.yml`. In `databricks.yml`, the `bundle`, `resources.pipelines`, `resources.jobs` and `targets` blocks stay byte-identical (C-B5). In `src/03_dashboard_queries.sql`, only the header comments of datasets 1 and 9 change, and the query text stays the same.
- **No secrets or environment values** in Git: no tokens, workspace URLs, user names, e-mail addresses or warehouse ids (FR-006, C-D7, C-B3). Operator results record only the environment type.
- **No fabricated verification.** A step that was not run is recorded as `pending` with a reason, never as `passed` (FR-018, FR-019). The definition file is never hand-written or stubbed as a placeholder (plan "Phase notes" step 3). A CI run that fails on missing credentials is recorded as `pending`, not `passed`.
- **Landing order (plan-review warning 1).** The new test module, the `databricks.yml` dashboard entry and the exported definition file land in the **same change**, after E4 passes. Until the definition file exists, the tests and the bundle entry stay uncommitted. This keeps F1's `test` job and `bundle-validate` green. The tests must **not** skip silently when the file is missing.

## Plan-review warnings: how tasks resolve them

1. **CI red before the file exists** → the landing-order invariant above; T013 and T019 note it.
2. **Dataset 9 header mismatch.** The header promises "a table of lost reasons", but dataset 9 has no `lost_reason` column. T015 rewords the dataset 9 header (comment only). The lost-reasons chart stays on dataset 10, as in the C-D widget table. This is recorded next to the KPI mismatch.
3. **C-B test scope** → the test covers C-B1 to C-B4 as listed in contract C-B (T010). Research R10's "C-B4 only" is read as incomplete.
4. **SQL splitter** → T005 takes the dataset name as the first token after `-- Dataset N:`, so trailing "(uses the metric view)" text is ignored. Banner blocks (`-- ====`) and `-- ----` separators are ignored too.

## Recorded mismatch: KPI comparison widgets (FR-005, R9)

- **Promised**: the dataset 1 header and README's "KPI counters" row promise **four** counters (revenue, units, gross margin, margin %), **each** with the change vs. the previous 30 days.
- **Returned**: dataset 1 returns four values (`revenue`, `units_sold`, `gross_margin`, `margin_pct`) but only **two** change columns (`revenue_change_pct`, `units_change_pct`).
- **F8 decision**: build revenue and units with a comparison, and gross margin and margin % as plain counters. Reword only the comment and the README row (T014, T016). The query is unchanged.
- **Later**: adding the two missing comparisons is a later edit-loop change. It first needs a definition for margin % change (percentage points or a ratio).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Record the pre-F8 baseline and confirm the branch facts the design relies on. No file outside this tasks.md changes in this phase.

- [X] T001 From the repository root on the unchanged tree, run `python -m pytest -q --durations=5`, `ruff check .` and `sqlfluff lint src`. Record the pass count and any failures under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`. Later phases compare against this baseline.
- [X] T002 [P] Confirm the source facts and record them under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`. Stop and report if any fact differs:
  - `src/03_dashboard_queries.sql` has exactly ten `-- Dataset N: <name>` headers, with the names in contract C-D2;
  - every query uses `workspace.retail_demo.`;
  - dataset 1 returns exactly `revenue`, `units_sold`, `gross_margin`, `margin_pct`, `revenue_change_pct`, `units_change_pct`;
  - dataset 9 has no `lost_reason` column.
- [X] T003 [P] Confirm in `databricks.yml` that there is no `variables` block and no `resources.dashboards`. Confirm the pipeline has `catalog: workspace` and `schema: retail_demo`, and task `demand_forecast` has `base_parameters` `catalog: workspace` and `schema: retail_demo`. Save a copy of the `bundle`, `resources.pipelines`, `resources.jobs` and `targets` blocks for the C-B5 comparison in T040. Record this under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Write the shared helpers in the offline test module that every C-D and C-B test uses.

**⚠️ CRITICAL**: The US1 test tasks depend on this phase.

- [X] T004 Create `tests/test_dashboard_definition.py` with module constants and a loader:
  - constants: the repository root, `DEFINITION = src/dashboards/retail_sales_and_demand.lvdash.json`, `SQL_FILE = src/03_dashboard_queries.sql`, `BUNDLE = databricks.yml`, the ten expected dataset names in order (contract C-D2), and the forbidden planned names (data-model.md Part B; contract C-D4);
  - a loader that reads `DEFINITION` as UTF-8 and **fails** with a clear message if the file is missing. It must not skip (landing-order invariant).

  Use only `json`, `re` and `pathlib` (research R10).
- [X] T005 Add the SQL-file splitter to `tests/test_dashboard_definition.py`:
  - it splits `src/03_dashboard_queries.sql` on lines matching `^-- Dataset (\d+): (\S+)`;
  - the dataset name is the first token after the colon, so `(uses the metric view)` is ignored;
  - `-- ====` banner blocks and `-- ----` separators are ignored;
  - it returns `{name: query_text}` for exactly ten names (plan-review warning 4).
- [ ] T006 Add the C-D3 normaliser to `tests/test_dashboard_definition.py`, applied to both sides:
  1. remove `workspace.retail_demo.`;
  2. remove `--` comments;
  3. collapse whitespace runs to one space;
  4. trim and drop a trailing `;`.

  Add a small self-test proving the splitter returns the ten C-D2 names from the current SQL file. This test passes now, without the definition file.

**Checkpoint**: the helpers exist, and the splitter self-test passes against the current `src/03_dashboard_queries.sql`.

---

## Phase 3: User Story 1 - The dashboard is deployed from the repository (Priority: P1) 🎯 MVP

**Goal**: `databricks bundle deploy` to a clean workspace creates exactly one "Retail sales and demand" dashboard with the ten datasets. It reads `var.catalog`/`var.schema`, and every widget renders once the data, pipeline, metric view and forecast are in place.

**Independent Test**:
- *Offline*: `python -m pytest -q tests/test_dashboard_definition.py` passes on the exported file.
- *Workspace*: checklist stages B, E, D and V1–V3 in `contracts/operator-checklist.md` are run and recorded. Until an operator runs them, they are **pending**.

### Tests for User Story 1 (write first; they fail until T019/T021)

- [X] T007 [P] [US1] In `tests/test_dashboard_definition.py`, add C-D1 and C-D2:
  - C-D1: the file parses, with top-level `datasets` and `pages` arrays;
  - C-D2: `datasets` has exactly 10 entries, and their `displayName` values equal the ten names, each once.

  Cite `data-model.md DashboardDefinition.datasets[]`.
- [X] T008 [P] [US1] In `tests/test_dashboard_definition.py`, add C-D3 (drift guard), C-D4 and C-D5:
  - C-D3: `"".join(queryLines)` equals the same-named SQL-file query after normalisation (T005/T006). Cite `data-model.md DashboardDefinition.datasets[].queryLines`.
  - C-D4: no query contains `workspace.retail_demo`, a three-part `a.b.c` table name, or any Part B planned name. Cite `data-model.md DashboardDefinition.datasets[].queryLines`.
  - C-D5: no dataset has a `catalog` or `schema` key. Cite `data-model.md DashboardDefinition.datasets[].catalog` and `.schema`.
- [X] T009 [P] [US1] In `tests/test_dashboard_definition.py`, add C-D6, C-D7 and C-D8:
  - C-D6: `pages` has exactly 3 entries, and every dataset name is referenced by at least one widget query. Cite `data-model.md DashboardDefinition.pages[]`.
  - C-D7: the raw text has no `warehouse_id`/`warehouseId`, no `https://`, no e-mail pattern, no `/Users/` and no `dapi[0-9a-f]` token. Cite `data-model.md DashboardDefinition` forbidden content.
  - C-D8: the bytes equal `json.dumps(json.loads(text), indent=2, ensure_ascii=False) + "\n"`. Cite `data-model.md DashboardDefinition` layout.
- [X] T010 [P] [US1] In `tests/test_dashboard_definition.py`, add the `databricks.yml` text checks C-B1 to C-B4 (plan-review warning 3). Use regex or line reads, with no YAML library:
  - C-B1: `resources.dashboards.retail_sales_and_demand.file_path` is `./src/dashboards/retail_sales_and_demand.lvdash.json`, and that file exists.
  - C-B2: `dataset_catalog: ${var.catalog}` and `dataset_schema: ${var.schema}` are present.
  - C-B3: `warehouse_id: ${var.warehouse_id}` is present, and the variable's default is `lookup: warehouse: "Serverless Starter Warehouse"`. No 16-hex-digit literal id appears in `databricks.yml`.
  - C-B4: the defaults of `catalog` and `schema` equal the pipeline literals `catalog:`/`schema:` and the `demand_forecast` `base_parameters.catalog`/`.schema`.

  Cite `data-model.md DeploymentVariables.catalog`, `DeploymentVariables.schema` and `DeploymentVariables.warehouse_id`.
- [ ] T011 [US1] Run `python -m pytest -q tests/test_dashboard_definition.py`. Confirm that T007–T010 **fail**: the definition file and the bundle entry do not exist yet. Confirm that the T006 splitter self-test passes. Record the result under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`.

### Implementation for User Story 1: branch-side (no workspace)

- [ ] T012 [US1] Add a top-level `variables:` block to `databricks.yml`, per contract C-B "Intended shape":
  - `catalog` (default `workspace`);
  - `schema` (default `retail_demo`);
  - `warehouse_id` (default `lookup: warehouse: "Serverless Starter Warehouse"`).

  Each needs the C-B description, which states that the catalog and schema must equal the pipeline and forecast-task values (research R3). Cite `data-model.md DeploymentVariables.catalog`, `.schema` and `.warehouse_id`. Do not touch any other block.
- [ ] T013 [US1] Add `resources.dashboards.retail_sales_and_demand` to `databricks.yml`:
  - `display_name: Retail sales and demand`;
  - `file_path: ./src/dashboards/retail_sales_and_demand.lvdash.json`;
  - `warehouse_id: ${var.warehouse_id}`;
  - `dataset_catalog: ${var.catalog}`;
  - `dataset_schema: ${var.schema}`.

  Rules: contract C-B1 to C-B3, FR-008 and FR-009. Keep the pipelines/jobs/targets blocks byte-identical (C-B5). Do **not** commit this until T021 passes (landing-order invariant).
- [ ] T014 [P] [US1] In `src/03_dashboard_queries.sql`, reword the dataset 1 header comment to: `-- Widgets: 4 counters (revenue, units, gross margin, margin %); revenue and units also show the change vs. the previous 30 days` (FR-005, contract C-D "KPI mismatch record"). The comment is the only change; the query text stays as it is.
- [ ] T015 [P] [US1] In `src/03_dashboard_queries.sql`, reword the dataset 9 header comment to `-- Widget: bar chart of win_rate by industry (the lost-reasons chart is on dataset 10)` (plan-review warning 2; FR-003). The comment is the only change. Add one line under "Recorded mismatch" in this tasks.md's Execution notes saying that the change was made.
- [ ] T016 [US1] In `README.md`, section "Dashboard and Genie":
  - change the "KPI counters" row to `Revenue, units, gross margin and margin % for the last 30 days; revenue and units also show the change vs. the previous 30` (FR-005);
  - add one sentence that the definition lives in `src/dashboards/retail_sales_and_demand.lvdash.json` and is deployed by the bundle.
- [ ] T017 [US1] In `README.md`, section "How to run it", rewrite steps 9–13 to follow the research R12 run order (FR-016):
  1. schema and volume;
  2. sales data;
  3. CRM extract files (B2B page only);
  4. `databricks bundle deploy` (pipeline, daily job, dashboard);
  5. pipeline run;
  6. `02_metric_view.sql`;
  7. forecast run (`databricks bundle run retail_daily` or the notebook).

  Also:
  - Step 11 keeps the hand-built dashboard as a **fallback** from `src/03_dashboard_queries.sql`. Step 13 no longer calls the bundle "optional only for the pipeline".
  - State that `var.catalog`/`var.schema` must equal the pipeline and forecast-task values (FR-007, R3), and how to override `warehouse_id` (`--var warehouse_id=<id>`, R4).
  - Give the readiness signals: datasets 2–3 need the metric view, 5–6 need the forecast, and 7, 9 and 10 need CRM data. Dataset 8's B2B line at **0** is not evidence of CRM data (`gold_store_b2b_monthly` coalesces to 0). Deploy succeeds before any table exists (FR-010, US1 scenario 4).
- [ ] T018 [US1] In `README.md`, section "Files and next steps", add `src/dashboards/retail_sales_and_demand.lvdash.json` to the files table. Change the `databricks.yml` row to "bundle: pipeline, daily job and dashboard". Change the `src/03_dashboard_queries.sql` row to "readable copy of the ten dataset queries; must match the dashboard definition (checked by a test)" (FR-015, FR-016).

### Implementation for User Story 1: operator stages (need a workspace; pending until run)

- [ ] T019 [US1] **[workspace]** Run checklist stage **B** (B1–B4) in `specs/007-dashboard-as-code/contracts/operator-checklist.md`:
  - prerequisites in place;
  - ten datasets named per C-D2, with the queries from `src/03_dashboard_queries.sql` without the `workspace.retail_demo.` prefix;
  - widgets per the C-D widget table, with the KPI counters per FR-005 and the dataset 9 chart only per T015;
  - three pages.

  Record in the results table which form the revenue/units comparison took (B3). Cite `data-model.md DashboardDefinition.pages[]`. **Blocked until a workspace with sales data, CRM files, a pipeline run, the metric view and a forecast run is available.** If it is not run, record `pending` with the reason.
- [ ] T020 [US1] **[workspace]** Run checklist stage **E** steps E1–E3 to produce `src/dashboards/retail_sales_and_demand.lvdash.json`:
  - export with `databricks bundle generate dashboard --existing-path … --dashboard-dir src/dashboards --resource-dir <scratch>`;
  - rename the output, and delete the scratch YAML;
  - normalise with `python -m json.tool --indent 2 --no-ensure-ascii`;
  - remove per-dataset `catalog`/`schema` keys, qualifiers, warehouse ids, user paths and e-mail addresses, then re-normalise.

  Cite `data-model.md DashboardDefinition.datasets[].catalog`, `.schema` and `DashboardDefinition` forbidden content. Depends on T019. Never substitute a hand-written file.
- [ ] T021 [US1] Run checklist step **E4**: `python -m pytest -q tests/test_dashboard_definition.py`. All C-D and C-B tests must pass. Then run the quickstart §1 deliberate-break checks (rename a dataset, change a query only in the JSON, add `workspace.retail_demo.`, add `"catalog": "x"`, add `https://`, reindent, change `default: retail_demo`). Each must make its test fail; revert after each. Record the result in the results table of `specs/007-dashboard-as-code/contracts/operator-checklist.md`. Depends on T020.
- [ ] T022 [US1] Run checklist step **E6**: review `git diff`. The change set must be:
  - the new definition file;
  - the new test module;
  - the `databricks.yml` additions;
  - the two comment rewordings;
  - the README edits.

  It must contain no environment values. Only after this does the implementer commit the test module, bundle entry and definition file together (landing-order invariant). Record the result in `specs/007-dashboard-as-code/contracts/operator-checklist.md`.
- [ ] T023 [US1] **[workspace]** Run checklist stage **D**, steps D1–D5, in a workspace with no project resources:
  - D2: load the data and note whether a SQL warehouse named "Serverless Starter Warehouse" exists (yes/no only; operator/README.md D2 also gives the option B setup split);
  - D3: `databricks bundle validate --target dev`. This proves that CLI 1.32.0 accepts `dataset_catalog`/`dataset_schema`. If the keys are rejected, **stop and escalate**, because a CLI pin bump is a workflow change (R2);
  - D4: `databricks bundle deploy --target dev` before any table exists. Expect exactly 1 dashboard with 10 datasets (SC-001, FR-010);
  - D5: the location probe with `--var schema=f8_probe_missing`, then redeploy with the defaults.

  Cite `data-model.md DeployedDashboard`. Record each step in `specs/007-dashboard-as-code/contracts/operator-checklist.md`. If not run, record `pending: no clean workspace`.
- [ ] T024 [US1] **[workspace]** Run checklist steps **D6–D8** in the T023 workspace:
  - D6: pipeline run and `02_metric_view.sql`;
  - D7: forecast-missing check. Datasets 1–4 and 7–10 render, and datasets 5 and 6 show an error or no data (US1 scenario 4);
  - D8: forecast run (`databricks bundle run retail_daily`).

  Record the results in `specs/007-dashboard-as-code/contracts/operator-checklist.md`. If CRM files were not loaded, record the B2B part as `pending: CRM data unavailable`. If the forecast cannot run, record D8 as `pending: forecast tables unavailable`.
- [ ] T025 [US1] **[workspace]** Run checklist steps **V1–V3**:
  - V1: every widget on each page (Retail sales, Forecast, B2B) renders with no query error (SC-002);
  - V2: datasets 7, 9 and 10 return rows. A zero B2B line in dataset 8 does not count;
  - V3: the location used matches `var.catalog`/`var.schema`.

  Record the result per page in `specs/007-dashboard-as-code/contracts/operator-checklist.md`. Any page that could not be checked is `pending` with its dependency.

**Checkpoint**: the branch-side work (T004–T018) is complete and reviewed. The offline suite passes once T020 has produced the file. Workspace steps T019–T025 are either recorded as passed with evidence or recorded as pending with a reason.

---

## Phase 4: User Story 2 - A dashboard change is reviewed and redeployed (Priority: P2)

**Goal**: a developer edits a dataset (in the editor or the JSON), checks a readable diff, gets review, redeploys, and the published dashboard updates in place. Direct workspace edits are never silently overwritten.

**Independent Test**:
- *Branch part*: change one dataset query in both the JSON and the SQL copy. The offline tests pass, and `git diff` shows only that dataset.
- *Workspace part*: checklist stage U (pending until run).

### Tests for User Story 2

- [ ] T026 [US2] Confirm that the C-D3 drift guard in `tests/test_dashboard_definition.py` enforces the source-of-truth rule (FR-015, R8). Change dataset 10 only in the JSON and check that the test fails. Make the same change in `src/03_dashboard_queries.sql` too and check that it passes. Revert both. Record the result under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`. Depends on T021.

### Implementation for User Story 2

- [X] T027 [US2] In `README.md`, add a subsection "Changing the dashboard (edit loop)" under "Dashboard and Genie" (FR-014). It covers:
  - editing in the editor, or editing the JSON directly;
  - export with `databricks bundle generate dashboard --resource retail_sales_and_demand --force`;
  - normalisation with `python -m json.tool --indent 2 --no-ensure-ascii` and removing catalog/schema keys, warehouse ids, URLs and user values;
  - updating the same query in `src/03_dashboard_queries.sql`, because the drift test requires it;
  - `python -m pytest -q tests/test_dashboard_definition.py`;
  - checking the diff;
  - commit, pull request, review, merge, `databricks bundle deploy`.
- [X] T028 [US2] In the same `README.md` subsection:
  - document remote-edit recovery (FR-012, R5, C-B7). If deploy stops with a "modified remotely" error, do **not** use `--force`. Pull the workspace copy with `databricks bundle generate dashboard --resource retail_sales_and_demand --force`, normalise it, review the diff, then commit and deploy. Use `deploy --force` only to discard the workspace edits deliberately;
  - name the definition file as the source of truth and `src/03_dashboard_queries.sql` as the readable copy for the hand-built fallback (FR-015);
  - note that later features (F4's dataset 5, F6's eleventh dataset) change both files through this loop. F6 also changes the expected dataset count in the test. Both are designs only today.
- [ ] T029 [US2] **[workspace]** Run checklist stage **U** (U1–U6) in `specs/007-dashboard-as-code/contracts/operator-checklist.md`:
  - U1: add `LIMIT 3` to dataset 10 in both files;
  - U2: the diff shows only dataset 10;
  - U3: redeploy, and expect at most 3 bars and still exactly 1 dashboard (SC-003, FR-011);
  - U4: revert and redeploy;
  - U5: rename a widget title in the workspace, then deploy without `--force`, and expect "modified remotely";
  - U6: pull with `generate --resource … --force`, normalise (E2) and check (E3), and expect a diff that shows only the title; then restore the original title in the isolated workspace and reconcile the local copy, without `--force` deploys (operator/README.md U6). Stop on unrelated remote changes.

  Cite `data-model.md DeployedDashboard`. Do not commit the U1 or U6 scratch changes. Depends on T023. If not run, record `pending: depends on D`.
- [ ] T030 [US2] **[workspace]** Run checklist step **E5**: export the unchanged dashboard a second time into a scratch path, normalise it, and compare it byte for byte with the first normalised export saved outside the repository in E2 (SC-004, operator part). The repeat E1/E2 writes to a second scratch path; the first scratch copy is kept separate and is never overwritten. Record any fields that differ in `specs/007-dashboard-as-code/contracts/operator-checklist.md`. If the exports differ beyond formatting, record it as a follow-up (R7: a normalise script). Do not build that script here.

**Checkpoint**: the README edit loop and recovery are documented, and the drift guard is proven offline. Stage U and E5 are recorded, either with evidence or as pending.

---

## Phase 5: User Story 3 - CI validates the bundle including the dashboard (Priority: P3)

**Goal**: F1's `bundle-validate` job validates the dashboard resource with no workflow change, and a broken reference fails it.

**Independent Test**: checklist steps V4 and V5. Without shared CI secrets, they are recorded as **pending**, not passed.

- [X] T031 [US3] Confirm, without editing it, that `.github/workflows/ci.yml` still runs `databricks bundle validate --target dev`, `sqlfluff lint src` and `python -m pytest -q --durations=5 --cov`. Then:
  - check that the `test` job picks up `tests/test_dashboard_definition.py`;
  - check that `sqlfluff` ignores `.json`;
  - confirm that `git diff -- .github/workflows/ci.yml` is empty (R11, FR-013).

  Record the result under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`.
- [ ] T032 [US3] **[CI-secrets]** Run checklist step **V4**: on a trusted (non-fork, non-bot) pull request that contains the dashboard, check `bundle-validate`. It must pass, and the log must show the dashboard resource and the warehouse lookup resolved (SC-006).
  - If `DATABRICKS_HOST`/`DATABRICKS_TOKEN` are missing, record `pending: CI secrets not configured`.
  - If the lookup fails because the CI workspace has no "Serverless Starter Warehouse", record `pending: warehouse lookup unresolved`, and escalate if the only fix needs a workflow change (plan "Tracked dependencies").

  Record the result in `specs/007-dashboard-as-code/contracts/operator-checklist.md`. Opening the pull request is the implementer's step after T022.
- [ ] T033 [US3] **[CI-secrets]** Run checklist step **V5**: in a throwaway pull request, point `file_path` in `databricks.yml` at a missing file. `bundle-validate` must fail. Close the PR without merging. Record the result in `specs/007-dashboard-as-code/contracts/operator-checklist.md`. Without secrets, record it as pending, because a credentials failure does not prove the negative check.

**Checkpoint**: CI coverage is confirmed by configuration. V4 and V5 are recorded as passed with a run reference, or as pending with the reason.

---

## Phase 6: User Story 4 - The operator follows one checklist end to end (Priority: P3)

**Goal**: one checklist covers the five manual stages: UI build (B), export (E), clean-workspace deploy (D), update (U) and verification (V). Every outcome is recorded honestly.

**Independent Test**: read `contracts/operator-checklist.md`. Confirm that it covers B, E, D, U and V in order, that every F8 acceptance criterion maps to a step (SC-008), and that every row in the results table has an outcome, with a reason when the outcome is pending or failed.

- [X] T034 [US4] Check `specs/007-dashboard-as-code/contracts/operator-checklist.md` against spec FR-017:
  - the five stages are in order;
  - the prerequisite order in B1/D2/D6/D8 matches README (T017);
  - every expected result is concrete.

  Fix wording only inside this file if README and the checklist disagree, and log each fix under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`.
- [X] T035 [US4] Check the "Acceptance criteria → steps" table in `specs/007-dashboard-as-code/contracts/operator-checklist.md` (SC-008):
  - every US1–US4 scenario, SC-001 to SC-007, FR-003 and FR-005 maps to at least one step;
  - the dataset 9 rewording (T015) is covered by B3/V1.

  Add any missing row.
- [X] T036 [US4] Expand the results table in `specs/007-dashboard-as-code/contracts/operator-checklist.md` from grouped rows (B1–B4, …) to one row per step: B1 to V6. Each row has date, environment type, outcome and reason (FR-018). Cite `data-model.md OperatorChecklistResult.outcome` and `OperatorChecklistResult.reason`. Any step not run stays `pending` and gets the dependency from "Tracked dependencies" below as its reason. Never write `passed` without an operator run.
- [ ] T037 [US4] **[workspace]** Run checklist step **V6** (SC-007): a developer new to the project makes a one-query change by following README alone. Record "shipped without a hand rebuild" or list the gaps in `specs/007-dashboard-as-code/contracts/operator-checklist.md`. If no such developer or workspace is available, record `pending`.

**Checkpoint**: the checklist is complete and mapped, and every step carries an honest outcome.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T038 In `README.md`, update the "Tested so far" paragraph. Say that the dashboard definition passes the offline checks, but that deploy, rendering, update and CI validation are **not yet run in a Databricks workspace**, until checklist D, U and V record `passed`. Do not claim anything beyond what the results table shows (FR-019).
- [X] T039 [P] From the repository root, run `python -m pytest -q --durations=5`, `ruff check .` and `sqlfluff lint src`. Compare the results with the T001 baseline: the only new tests should be those in `tests/test_dashboard_definition.py`, and `03_dashboard_queries.sql` still lints. Record the results under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`.
- [X] T040 [P] Scope review (FR-013, C-B5):
  - compare the `bundle`, `resources.pipelines`, `resources.jobs` and `targets` blocks of `databricks.yml` with the T003 copy. They must be byte-identical;
  - check that `git diff -- src/03_dashboard_queries.sql` touches only the dataset 1 and dataset 9 comment lines;
  - check that `git status` lists no change under `src/pipeline/`, `src/02_metric_view.sql`, `src/04_demand_forecast.py`, `odoo/`, `genie/`, `requirements-*.txt`, `.github/` or `specs/001`–`specs/006`.

  Record the result under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`.
- [X] T041 [P] Secrets and planned-object scan:
  - grep `src/dashboards/`, `databricks.yml` and `README.md` for `dapi`, `https://` workspace hosts, e-mail patterns, `/Users/` and 16-hex warehouse ids;
  - grep `src/dashboards/` for the data-model.md Part B planned names and for any F7 region-hierarchy objects;
  - expect no matches, apart from README's existing generic `https://<your-workspace-url>` placeholder text.

  Record the result under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`.
- [X] T042 Walk through `specs/007-dashboard-as-code/quickstart.md` §1 to §4 and check that every command and expected result matches the final README and checklist. Record any mismatch under "Execution notes" in `specs/007-dashboard-as-code/tasks.md`, and fix it in quickstart.md only.

---

## Tracked dependencies (unavailable while generating tasks)

None of these is available from the branch. Tasks that need them stay `pending`, with the reason shown.

| Dependency | Blocks | Pending reason to record |
| --- | --- | --- |
| Databricks workspace (build workspace and clean workspace) | T019, T020, T023–T025, T029, T030, T037 (and T021–T022, which need the exported file) | `no workspace available` |
| Forecast tables `gold_demand_forecast`, `forecast_accuracy` (only created by a forecast run) | T019 (B1), T024 (D7/D8), T025 (V1 Forecast page) | `forecast tables unavailable` |
| CRM extract files in the volume and CRM gold tables (`gold_crm_opportunities`, B2B values in `gold_store_b2b_monthly`) | T019 (B1), T024 (B2B part), T025 (V1 B2B page, V2) | `CRM data unavailable`; dataset 8 zeros are not evidence |
| Metric view `sales_metrics` (hand-run `02_metric_view.sql`, not in the bundle) | T019, T024 (D6), T025 (datasets 2–3) | `metric view not created` |
| Shared CI secrets `DATABRICKS_HOST`, `DATABRICKS_TOKEN` | T032 (V4), T033 (V5) | `CI secrets not configured` (a credentials failure is not a pass) |
| A "Serverless Starter Warehouse" in the CI workspace (lookup during validate) | T032, T033; T023 (D3) in the clean workspace | `warehouse lookup unresolved`; escalate if the only fix needs a workflow change |
| `dataset_catalog`/`dataset_schema` support in CLI 1.32.0 | T023 (D3), T032 (V4) | `CLI key support unproven`; escalate if rejected (pin bump = workflow change) |
| F4, F5, F6 builds | nothing in F8 | not used; designs only |

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 (Setup)**: no dependencies.
- **Phase 2 (Foundational)**: depends on Phase 1. It blocks the US1 tests.
- **Phase 3 (US1)**:
  - the branch-side tasks T007–T018 depend on Phase 2;
  - the operator tasks depend on the branch-side tasks and on a workspace: T019 → T020 → T021 → T022, then T023 → T024 → T025.
- **Phase 4 (US2)**:
  - the README tasks T027–T028 can start after T017, and T026 after T021;
  - stage U (T029) needs T023;
  - E5 (T030) needs the build workspace (B, T019) and the first normalised export saved in E2 (T020), not T023 or the landing change (operator/README.md runs E5 before L5 and stage D).
- **Phase 5 (US3)**: T031 can run after T013. T032 and T033 need T022 (the change set exists) and the CI secrets.
- **Phase 6 (US4)**: T034–T036 can run any time after T017. T037 needs T027–T028 and a workspace.
- **Phase 7 (Polish)**: after all branch-side tasks. T038 reflects whatever the results table says at that moment.

### Story dependencies

- US1 is the MVP. US2, US3 and US4 build on its definition file and bundle entry, but their documentation and checklist tasks are independent of the workspace.
- Landing order: T007–T013 stay uncommitted until T021 passes, and then land with the file in T022.

### Within each story

- Tests are written first, and their failure is confirmed (T011).
- Bundle entry → definition file → offline suite green → diff review → deploy → verify.

---

## Parallel Opportunities

- Phase 1: T002 and T003.
- US1 tests: T007, T008, T009 and T010. They are the same file but separate test functions; if one person edits the file, write them in sequence.
- US1 branch-side: T014 and T015 (`src/03_dashboard_queries.sql` comments) in parallel with T012/T013 (`databricks.yml`) and T016–T018 (`README.md`).
- US2 README tasks T027/T028, alongside US4 checklist tasks T034–T036 (different files).
- Polish: T039, T040 and T041.

### Parallel example: User Story 1

```text
Together: T012+T013 (databricks.yml) | T014+T015 (03_dashboard_queries.sql comments) | T016–T018 (README.md)
Then, when a workspace is available: T019 → T020 → T021 → T022 → T023 → T024 → T025
```

---

## Implementation Strategy

### MVP first (User Story 1)

1. Phase 1 and Phase 2.
2. US1 branch-side T007–T018, with the tests confirmed failing (T011).
3. **Stop if there is no workspace.** Record T019–T025 as `pending` with reasons, and do not commit the tests or the bundle entry.
4. With a workspace: T019–T022 produce and land the definition file, then T023–T025 deploy and verify.

### Incremental delivery

1. US1 → the dashboard deploys from the repository.
2. US2 → the edit loop is documented and proven (stage U).
3. US3 → CI evidence (V4/V5), as soon as the secrets are confirmed.
4. US4 → the checklist is complete with per-step outcomes.
5. Polish → README "Tested so far", baseline comparison, scope and secrets review.

### Explicitly out of scope

- `/speckit-implement` is not run as part of generating these tasks.
- No F7 region work.
- No change to `.github/workflows/ci.yml`, the CLI pin, the pipeline, the forecast, the metric view or Odoo.
- No new SQL warehouse.
- Adding `gross_margin`/`margin_pct` change columns is a later edit-loop change.

---

## Execution notes

(At task generation time, no task had been run. Every workspace and CI result is `pending`.)

Implementation run of 2026-12-28 on `nsandrin-clean` (HEAD `00f619b` plus uncommitted F2–F6 work), offline only, Python 3.11.18 in an isolated env under `../work`. Status: **offline-prepared, workspace export pending**. Full report: [implementation-report.md](./implementation-report.md).

- **Staging instead of `tests/`.** Per the landing-order invariant and the coordinator's instruction, the test module, the bundle snippet and the README landing edits are prepared under `operator/` and are not on the default pytest path or in `databricks.yml`. T004–T005 and T007–T010 are ticked for the staged module `operator/test_dashboard_definition.py` (13 tests), which is copied unchanged to `tests/` at landing (operator/README.md step L3). Their task text names `tests/test_dashboard_definition.py`; that path does not exist until L3, so the ticks are true for the staged copy only until then.
- **T001 baseline** (before any F8 edit): `ruff check .` all checks passed; `sqlfluff lint src` all finished, no violations; `python -m pytest -q --durations=5 --cov` 510 passed, coverage 100% (`odoo_client.py`, `odoo_extract.py`).
- **T002 facts.** Differs from the task's expectation: `src/03_dashboard_queries.sql` in the working tree has **eleven** `-- Dataset N:` headers (F6 added `stock_cover_watchlist`), and datasets 5 and 6 read `forecast_p10`, `forecast_p90` and `demand_type` (F4/F5, uncommitted). At HEAD it has exactly the ten C-D2 names. Every query uses `workspace.retail_demo.` (18 occurrences). Dataset 1 returns exactly `revenue`, `units_sold`, `gross_margin`, `margin_pct`, `revenue_change_pct`, `units_change_pct`. Dataset 9 has no `lost_reason` column. Reported as the cross-feature conflict (operator/README.md).
- **T003.** `databricks.yml` has no `variables` block and no `resources.dashboards`. Pipeline `catalog: workspace`, `schema: retail_demo`; task `demand_forecast` `base_parameters` `catalog: workspace`, `schema: retail_demo`. Copies of the HEAD and working-tree `databricks.yml` saved outside the repo for T040. The working-tree jobs block differs from HEAD (F6 third task `refresh_stock_cover` and new description).
- **T006 / T011 not ticked.** The normaliser and the splitter self-test are written. The self-test fails on the current working-tree SQL file (eleven names, dataset 11 is F6); it passes on a copy of the HEAD SQL file. Staged module run against the current tree: 13 failed (splitter self-test on dataset 11; C-D1–C-D8 on the missing definition file, with the "must come from a workspace export" message, no skips; C-B1–C-B4 on the missing bundle entry). Run against a simulated landing state (HEAD SQL, current `databricks.yml`, no definition): 12 failed, 1 passed (the splitter self-test).
- **Validators proven on synthetic fixtures** (`operator/selftest`, 47 passed; superseded by repair round 1, 92 passed, and repair round 2, 114 passed): every quickstart §1 deliberate break fails its rule; widget references are mapped through `datasets[].name` (tasks-review warning 2); a missing file fails, never skips; a simulated landing (synthetic repo with the module copied to `tests/`) gives 13 passed, without the file 12 failed/1 passed, with the bundle entry but no file 9 failed/4 passed; `apply-bundle` only inserts lines and C-B2–C-B4 hold on the merged bundle.
- **T014 / T015 not ticked (Recorded mismatch).** Both comment rewordings were applied (query text unchanged, checked with the C-D3 normaliser) and then **reverted**: the uncommitted F6 test `tests/pipeline/test_stock_cover_alert.py::test_datasets_1_to_10_are_unchanged` pins datasets 1–10 byte for byte, comments included, so the suite went to 1 failed, 509 passed. The rewordings, and the README KPI row (T016 first bullet), are staged in `operator/readme-landing-edits.md` §0 for the landing change, which must also settle the F6 fixture.
- **T012, T013, T016–T018 not ticked.** Staged, not applied: `operator/databricks-dashboard-resource.yml` (merged by `dashboard_tool.py apply-bundle`) and `operator/readme-landing-edits.md`. Applying them now would break `bundle validate` or describe a file that does not exist.
- **T027/T028.** README "Changing the dashboard (edit loop)" paragraph added under "Dashboard and Genie", with a status line that the definition has not landed, remote-edit recovery, source of truth, and an "open point" on the F4–F6 datasets instead of the "designs only" wording, because F4–F6 dataset changes are already in the working tree.
- **T031.** `.github/workflows/ci.yml` unchanged versus HEAD and not dirty; it runs `ruff check .`, `sqlfluff lint src`, `python -m pytest -q --durations=5 --cov` and `databricks bundle validate --target dev`. `testpaths = ["tests"]` picks up `tests/test_dashboard_definition.py` once it lands; sqlfluff `sql_file_exts` is `.sql,.sql.j2,.dml,.ddl,.pkb`, so `.json` is ignored. Coverage `include` lists only the two Odoo modules, so the new test module does not change the coverage gate.
- **T034–T036.** Checklist: E6 wording aligned with the T022 change set (tasks-review warning 4); pointer to the operator run sheet and the conflict; mapping row for dataset 9 and US4/SC-008 added; results table expanded to one row per step B1–V6, all `pending` with reasons. Prerequisite order B1/D2/D6/D8 matches the staged README run order (`readme-landing-edits.md` §2).
- **T038.** README "Tested so far" now says the dashboard definition has not been exported, its checks were tried only on synthetic files, and deploy, rendering, update and CI validation have not run in a workspace.
- **T039 final** (after all F8 edits of the first run; superseded by the repair-round reruns below and in implementation-report.md): `ruff check .` all checks passed; `sqlfluff lint src` no violations; `python -m pytest -q --durations=5 --cov` 510 passed, coverage 100% (same count as the baseline: no new test is on the default path, by design). `operator/verify_prerequisites.sql` also passes `sqlfluff lint` and parses.
- **T040 scope.** F8 changed no line of `databricks.yml` or `src/03_dashboard_queries.sql` (byte-identical to the T003 working-tree copies). Against HEAD, the jobs block differs because of F6, not F8: C-B5 holds against the working tree, not against HEAD. `git status` shows changes under `src/pipeline/`, `src/04_demand_forecast.py`, `odoo/`, `genie/`, `requirements-test.txt` and others; all predate this run (F2–F6) and none comes from F8. No change under `.github/` or `specs/001`–`specs/006`.
- **T041 scan.** `src/dashboards/` does not exist yet. `databricks.yml`: only the existing `https://<your-workspace-url>` placeholder in the header comment. `README.md`: only the existing shared-doc link (line 5) and the Free Edition docs link (tasks-review warning 1). Operator files: only the deliberate synthetic break values (`example.invalid`, `dapi0123abcd`, `/Users/someone/draft`) in the self-test, and the rule patterns themselves. No planned names or F7 objects in any definition (none exists).
- **T042 quickstart.** Mismatch found and fixed in quickstart.md only: `python -m json.tool … <file> <out>` writes CRLF on Windows (observed), which fails C-D8; quickstart now points Windows operators to `dashboard_tool.py normalise` (superseded by repair round 1: it applies on every platform, because C-D8 compares bytes), and §1 explains where the staged module and self-test live before landing.
- **Pending (no workspace available):** T019, T020, T021, T022, T023, T024, T025, T026, T029, T030, T032, T033, T037.
- **Repair round 1 (2026-12-28, offline preliminary reviews in `reviews/history/offline-round-1/`).** Validators: C-D6 resolves widget `datasetName` only to a unique dataset `name` (a displayName, unknown id, missing or shared internal name fails); C-D8 compares bytes (CRLF and BOM fail; the earlier "CRLF checkout reads as canonical" self-test was replaced by tests that CRLF fails); C-D4 catches three-part names with whitespace around the dots and back-quoted identifiers; C-D3 accepts only `queryLines` as an array of strings; C-D7 is case-insensitive and also rejects a bare 16-hex id in the JSON (C-B3); diagnostics give rule and location, never the rejected value. Each fix had a failing synthetic self-test first (37 failed before the fix). The run sheet now starts with decision gate G1, prepares the landing files (L1–L4) before E4, compares E5 with the first normalised export and reviews new file contents in E6. Option A's cost is corrected (six F5/F6 tests and the F6 fixture), option B's spec, contract and test-constant changes are listed. No task tick changed. Details: [implementation-report.md](./implementation-report.md).
- **Repair round 2 (2026-12-28, final; reviews in `reviews/history/offline-round-2/`).** Validators: C-D6 counts only widget-query `datasetName` references; `--` inside quoted SQL text is no longer treated as a comment (C-D3 and C-D4); `normalise` output, C-B4 and C-D6 messages use positions and contract names only; the YAML helpers accept immediate children only (C-B4 reads `notebook_task.base_parameters`). Before the fixes the new self-tests gave 21 failed, 93 passed; after them, 114 passed. Run sheet and checklist: option B setup split (placeholder cell in D6, inventory at D2, dataset 11 `forecast_missing` at D7), U6 without commits or `--force`, warehouse evidence as yes/no outcomes, B2 pastes `SELECT` to `;` only, and option A carries F8's own README passages at L4. T030 now depends on E2, not T023. G1 is still open. No task tick changed (20 of 42). Details: [implementation-report.md](./implementation-report.md).
