# Research: Dashboard as code, deployed with the bundle (F8)

**Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

Sources: only the local branch `nsandrin-clean`. That means `src/03_dashboard_queries.sql` (the ten datasets), `databricks.yml`, `README.md`, and `.github/workflows/ci.yml` to see what F1's check runs. No workspace was opened and no CLI command was run against a workspace while writing this plan. Statements about how the Databricks CLI behaves come from the tool's documented behaviour. They are **unverified on this project** and are listed in the verification column of [contracts/operator-checklist.md](./contracts/operator-checklist.md). Each decision below says what proves it and whether that is still pending.

---

## R1. Format and location of the definition file

- **Decision**: one file, `src/dashboards/retail_sales_and_demand.lvdash.json`. It is produced from the editor with `databricks bundle generate dashboard` (R6), then normalised (R7). Each dataset's `displayName` is the dataset name from `03_dashboard_queries.sql` (`kpis_last_30_days` … `b2b_lost_reasons`), and each `queryLines` holds that query with unqualified table names (R2).
- **Rationale**: `.lvdash.json` is the export format named by the F8 entry and the format the bundle's dashboard resource reads (`file_path`). One file per dashboard keeps the diff in one place.
- **Alternatives considered**: hand-writing the JSON without the editor. Rejected: FR-001 asks for build-once-and-export, and the widget layout schema is not documented well enough to write by hand reliably. Splitting datasets into separate SQL files with a generator script was also rejected: it adds code, and the bundle does not assemble dashboards from parts.

## R2. Catalog and schema without fixed names (FR-004, FR-007)

- **Decision**:
  - Every table reference in the definition is **unqualified**, for example `FROM gold_daily_sales`.
  - The bundle's dashboard resource sets `dataset_catalog: ${var.catalog}` and `dataset_schema: ${var.schema}`, which supply the default catalog and schema for every dataset at deploy time.
  - Per-dataset `catalog`/`schema` keys that the export may write are removed during normalisation (R7).
- **Rationale**: the bundle does not substitute `${var.*}` inside the JSON file, so the location must come from the resource settings. Unqualified names together with a deploy-time default is the only form in which the file names no location.
- **Verification**: `dataset_catalog` and `dataset_schema` are accepted by the CLI version pinned in CI (`databricks/setup-cli` 1.32.0). Proof: `databricks bundle validate` passes with these keys, then checklist step D5 confirms a deployment with a non-default schema reads from that schema. **Pending** (needs a workspace or the CI secrets).
- **Fallback if the pinned CLI rejects the keys**: stop and raise it. Bumping the CLI pin changes the CI workflow, which FR-013 forbids, so that needs a separate decision. Writing fixed `catalog`/`schema` values into the JSON would break FR-004 and is not an acceptable fallback.
- **Alternatives considered**:
  - Keep `workspace.retail_demo.` in the queries. Rejected by FR-004.
  - Templating the JSON with a pre-deploy script. Rejected: it adds a build step outside the bundle, and the committed file would then no longer be what gets deployed.

## R3. Do the pipeline and the forecast task switch to the variables? (FR-007)

- **Decision**: **no**. The pipeline's `catalog: workspace` / `schema: retail_demo` and the forecast task's `base_parameters` stay literal. README states that `var.catalog`/`var.schema` must equal those values, and an offline test asserts that the variable defaults equal the literals (contract C-B4).
- **Rationale**:
  - FR-013 forbids changing the pipeline and the existing job tasks.
  - The pipeline sources hard-code volume paths (`/Volumes/workspace/retail_demo/raw/...` in `retail_pipeline.sql` and `crm_pipeline.sql`).
  - `02_metric_view.sql` hard-codes `workspace.retail_demo`.
  - Because of those last two points, switching only the bundle-level values would not move the project to another location anyway. It would suggest a portability that does not exist.
- **Alternatives considered**: switch both to `${var.*}`, which resolves identically with the defaults. Rejected for the reasons above; it can come with a later feature that makes the volume paths and metric view configurable too.

## R4. Compute per environment (FR-009)

- **Decision**:
  - Add a bundle variable `warehouse_id` whose default is a **lookup by name**: `lookup: { warehouse: "Serverless Starter Warehouse" }`, the warehouse Free Edition creates.
  - The dashboard resource sets `warehouse_id: ${var.warehouse_id}`.
  - Another environment overrides it with `--var warehouse_id=<id>` or `BUNDLE_VAR_warehouse_id`. Nothing in the JSON names a warehouse.
  - F8 creates no warehouse.
- **Rationale**: the id differs per workspace, while the name is stable on Free Edition. A lookup keeps the id out of Git.
- **Risk (tracked)**: lookups are resolved against the workspace during `bundle validate`. CI's `bundle-validate` therefore needs a warehouse with that name in the workspace behind `DATABRICKS_HOST`, or it fails. Whether that workspace has one cannot be seen from the branch, so this is an **unavailable dependency** (plan, "Tracked dependencies"). Checklist step D2 records the warehouse name actually found, and step V4 records the CI result.
- **Alternatives considered**:
  - A fixed id in `databricks.yml`. Rejected: it is environment-specific and FR-006 forbids it in the file.
  - A required variable with no default. Rejected: CI validation would fail without extra CI configuration, which is a workflow change.

## R5. Deploy, update and direct workspace edits (FR-008, FR-010–FR-012)

- **Decision**: rely on the bundle's dashboard resource behaviour.
  - The first deploy creates the dashboard and later deploys update it in place. Identity is tracked in the bundle's deployment state, so no second dashboard appears.
  - The dashboard is published on deploy.
  - Before overwriting, the CLI compares the remote dashboard with the version it last deployed. If someone edited it in the workspace, deploy **stops with a "modified remotely" error** unless `--force` is passed.
- **Operator rule**: never use `--force` to get past that error. Instead run `databricks bundle generate dashboard --resource retail_sales_and_demand --force` to pull the workspace copy into the file, normalise it (R7), review the diff, commit, then deploy. README documents this.
- **Missing source tables**: deploy does not run the dataset queries, so it succeeds whether or not the tables exist (FR-010). Widgets show errors until the data exists.
- **Verification**: create, update-in-place, single instance and the remote-edit error are all **pending**. They are checked in operator steps D4, U1–U4 and U5.
- **Alternatives considered**: a custom pre-deploy diff script. Rejected because the CLI already does this check.

## R6. How to export (FR-001, checklist stage 2)

- **Decision**: after the UI build, run `databricks bundle generate dashboard --existing-path "<workspace path of the draft>" --dashboard-dir src/dashboards --resource-dir <scratch dir>`. Rename the output to `retail_sales_and_demand.lvdash.json` and throw away the generated resource YAML, because the resource is written by hand into `databricks.yml` (contract C-B). The editor's "Export" download gives the same JSON and is the fallback.
- **Rationale**: the same command (with `--resource`) is used later to bring workspace edits back (R5), so the operator learns one tool.
- **Verification**: pending (needs a workspace).

## R7. Stable, readable layout and environment-specific values (FR-006, SC-004)

- **Decision**: the committed file is in a **canonical layout**:
  - JSON with 2-space indentation, keys in the order the export produced, non-ASCII kept, one trailing newline;
  - the output of `python -m json.tool --indent 2 --no-ensure-ascii`;
  - no per-dataset `catalog`/`schema` keys and no `warehouse_id`, user names, e-mail addresses, workspace URLs or tokens.
- **Normalisation**: a short manual step in the edit loop: run `json.tool`, then remove the forbidden keys and qualifiers that the export added.
- **Offline test**: a test asserts the file **equals its own canonical re-serialisation**, and runs the forbidden-value checks (contract C-D5 to C-D8). This makes the branch-side half of SC-004 checkable.
- **SC-004 split** (review warning 2):
  - *Branch part*: the file is canonical and passes the checks. Verifiable once the file exists.
  - *Operator part*: exporting an unchanged dashboard twice and normalising gives a byte-identical file. **Pending**, checklist step E5.
- **Alternatives considered**:
  - Sorting keys. Rejected: it reorders widgets and layout and makes the first diff against the editor's order huge.
  - A dedicated normalise script. Rejected for now: `json.tool` plus the test covers it with no new code path. If step E5 shows repeated exports differ in more than formatting, a script is the follow-up.

## R8. Source of truth and drift with `03_dashboard_queries.sql` (FR-015)

- **Decision**: the `.lvdash.json` file is the **source of truth** for the deployed dashboard. `03_dashboard_queries.sql` is **kept as a readable copy**. It stays fully qualified (`workspace.retail_demo.`) so the hand-built fallback still works by copy and paste.
- **Offline drift test** (contract C-D3): for each of the ten datasets, the query in the JSON must equal the query in the SQL file after these steps:
  1. remove the `workspace.retail_demo.` prefix;
  2. drop SQL comments;
  3. collapse whitespace;
  4. drop a trailing `;`.
- **Effect on later features**: F4 (changed dataset 5) and F6 (eleventh dataset) are written against the SQL file. When they are built, the test fails until the JSON is changed too, through the edit loop. That is the intended guard. F6's eleventh dataset will need the test's expected dataset count changed with it.
- **Alternatives considered**: reducing the SQL file to a pointer. Rejected because F4 and F6 designs edit it, the hand-built fallback (FR-016) needs it, and `sqlfluff lint src` keeps linting it.

## R9. KPI comparison mismatch (FR-005)

- **Observed** on `nsandrin-clean`:
  - Dataset 1's header comment says "4 counters (revenue, units, gross margin, margin %), each with the change vs. the previous 30 days".
  - README's widget table says "Revenue, units, gross margin and margin % for the last 30 days, with change vs. the previous 30".
  - The query returns `revenue`, `units_sold`, `gross_margin`, `margin_pct` and **only** `revenue_change_pct` and `units_change_pct`.
- **Decision**:
  - The revenue counter shows `revenue` with `revenue_change_pct`, and the units counter shows `units_sold` with `units_change_pct`.
  - The gross margin and margin % counters show their value with **no comparison**.
  - The dataset 1 header comment and the README row are reworded to say this.
  - The query itself is **unchanged** (no new columns), so the C-D3 drift test still compares against the same SQL.
- **Rationale**: F8 is packaging. Adding a margin change, and deciding whether margin % change is a ratio or percentage points, is a data change for a later edit-loop pass.
- **Touches expansion**: `src/03_dashboard_queries.sql` (comment lines only) is outside the F8 "Touches" list and is recorded as an intended expansion (review warning 3).
- **Alternatives considered**: adding `gross_margin_change_pct` and `margin_pct_change_pp`. Rejected by FR-005 and the spec's assumptions.

## R10. Offline tests and the extra files they touch (FR-020)

- **Decision**: one new test module, `tests/test_dashboard_definition.py`. It uses only the standard library (`json`, `re`, `pathlib`); there is no YAML dependency. The `databricks.yml` checks use small regex or line reads against the known file. The module covers contracts C-D1 to C-D8 and C-B4.
- **Rationale**: `requirements-test.txt` has no YAML parser. Adding one would change a file outside F8 and the CI install, and that is not needed for a handful of fixed keys. The existing `test` job runs `pytest` over `tests/`, so no workflow change is needed.
- **Touches expansion**:
  - `tests/test_dashboard_definition.py` (new) is justified by FR-020.
  - `src/03_dashboard_queries.sql` (comment only) is justified by FR-005.
- **Alternatives considered**: adding `pyyaml` to the requirements. Rejected as above.

## R11. CI coverage (US3)

- **Decision**: no change to `.github/workflows/ci.yml`. `bundle-validate` runs `databricks bundle validate --target dev`, which loads `databricks.yml`. That includes the new variables, the dashboard resource, the `file_path` check and the warehouse lookup (R4). `sqlfluff lint src` ignores `.json`, and the `test` job picks up R10.
- **Tracked**: whether `DATABRICKS_HOST`/`DATABRICKS_TOKEN` are set for this repository, and whether that workspace has the looked-up warehouse, **cannot be seen from the branch**. Until a trusted run passes, the F8 evidence records US3 as **pending**, never as passed (FR-019).

## R12. Prerequisites and run order shown in README (FR-016)

- **Decision**: README's run order before the dashboard renders is:
  1. schema and volume (`00_setup.sql`);
  2. sales data (`01_generate_data.py`);
  3. CRM extract files (Odoo extract or `data/odoo/` upload; B2B page only);
  4. `bundle deploy` (pipeline, job, dashboard);
  5. pipeline run;
  6. `02_metric_view.sql`;
  7. forecast run (`bundle run retail_daily` or the notebook).

  The hand-built dashboard (old step 11) stays as a fallback.
- **Readiness signals per widget**:
  - Datasets 2 and 3 need the metric view.
  - Datasets 5 and 6 need the forecast.
  - Datasets 7, 9 and 10 need CRM data.
  - Dataset 8 shows retail bars **and a B2B line at 0** without CRM data, because `gold_store_b2b_monthly` coalesces B2B values to 0. A zero line therefore does **not** show the CRM data is present (review warning 1).
- **Stale year filter**: dataset 3's `sale_date >= DATE '2026-01-01'` is recorded and not changed (spec Edge Cases).
