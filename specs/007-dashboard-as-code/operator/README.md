# F8 operator kit: build, export, land, deploy, update, verify

Status: **offline-prepared, workspace export pending.** Nothing in this folder has run against a Databricks workspace. No dashboard definition exists yet, and none may be written by hand: `src/dashboards/retail_sales_and_demand.lvdash.json` must come from `databricks bundle generate dashboard` on a dashboard built in the editor.

The contracts are the authority: [../contracts/dashboard-definition.md](../contracts/dashboard-definition.md) (C-D), [../contracts/bundle-resource.md](../contracts/bundle-resource.md) (C-B) and [../contracts/operator-checklist.md](../contracts/operator-checklist.md) (C-O, results table). This page is the ordered run sheet for them.

## What is in this folder

| File | Purpose | Goes where at landing |
| --- | --- | --- |
| `test_dashboard_definition.py` | Offline tests C-D1–C-D8, C-B1–C-B4 and the splitter self-test. Standard library only. Fails (never skips) without the file or the bundle entry. Failure messages give the rule and a location (dataset number, line number, page/widget position), never the rejected value. | Copied unchanged to `tests/test_dashboard_definition.py` |
| `databricks-dashboard-resource.yml` | The `variables:` block and the `resources.dashboards` entry (contract C-B shape). | Merged into `databricks.yml` with `dashboard_tool.py apply-bundle` |
| `dashboard_tool.py` | `normalise` (E2/E3), `check` (pre-landing check of any file), `split`, `apply-bundle` (landing). Uses the rules from the test module. | Stays here (operator tool) |
| `readme-landing-edits.md` | The dataset 1/9 comment rewordings and the KPI row (T014, T015, T016 first bullet), the README edits that describe the dashboard as deployed by the bundle (T016 second bullet, T017, T018), and the `.gitattributes` line for the definition file. | Applied by hand in the landing change |
| `verify_prerequisites.sql` | Read-only workspace query for B1, D6–D8 and V2: which of the nine source objects (supporting the ten datasets) are visible, CRM and forecast row counts. | Stays here; run in the workspace SQL editor |
| `selftest/test_validators_on_synthetic_fixtures.py` | Proves each rule on **synthetic** fixtures generated in a temp directory (including a synthetic pre-insertion `databricks.yml`). Not a definition. | Stays here; not on the default pytest path |

Run the self-test any time, before or after landing: `python -m pytest -q specs/007-dashboard-as-code/operator/selftest`.

## Cross-feature conflict (decision gate G1, before any B or E step)

The F8 tasks and contracts were written against `HEAD` (`00f619b`). The working tree on `nsandrin-clean` also holds **uncommitted F4, F5 and F6 changes** that touch the same files:

| Item | `HEAD` | Working tree (F4–F6 edits) | F8 rule it meets or breaks |
| --- | --- | --- | --- |
| Dataset 5 `actual_and_forecast_weekly` | actual vs. forecast, reads `gold_daily_sales`, `gold_demand_forecast.forecast_units` | adds `units_p10`/`units_p90` from `forecast_p10`/`forecast_p90`, filters `demand_type`, adds a `b2b_contracts` series | Working tree **breaks C-D4** (planned names `forecast_p10`, `forecast_p90`, `demand_type`) and the "actual objects only" invariant |
| Dataset 6 `forecast_watchlist` | reads `gold_demand_forecast` without filter | adds `WHERE demand_type = 'retail'` | Working tree **breaks C-D4** (`demand_type`) |
| Dataset 11 `stock_cover_watchlist` | absent | new, reads `gold_stock_cover` on a new "Stock" page | Working tree **breaks C-D2/C-D6** (ten datasets, three pages), the splitter self-test (expects exactly ten names) and C-D4 (`gold_stock_cover`) |
| Datasets 1–4, 7–10 | — | query text identical to `HEAD` (checked with the C-D3 normaliser) | OK |
| `databricks.yml` `resources.jobs` | two tasks | third task `refresh_stock_cover` and a new description (F6) | **C-B5** ("jobs block byte-identical to `nsandrin-clean` at plan time") holds against the working tree but not against `HEAD`. The F8 change itself only inserts lines; it does not touch the jobs block either way. |
| `README.md` | ten datasets, three pages | eleven datasets, four pages, new run steps | Landing edits must be applied against whatever README is current |
| F5/F6 tests on the SQL file (uncommitted) | absent | `tests/test_notebook_b2b.py` runs datasets 5/6 and checks their header comments; `tests/pipeline/test_stock_cover_alert.py` checks dataset 11 and pins datasets 1–10 byte for byte (comments included) to the fixture `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql`, which itself carries the **F4/F5** text of datasets 5/6 | See the cost of each option below |
| Dataset 1 and 9 header comments (F8 FR-005, T014/T015) | old wording | old wording | Applying the F8 rewording fails `test_datasets_1_to_10_are_unchanged` (observed: 1 failed, 509 passed) under either option, unless the F6 fixture's two comment lines change in the same change. The rewording was reverted and is staged in `readme-landing-edits.md` §0 |

The tests are correct for their own features and must not be weakened. The F8 tests are correct for the accepted F8 contract and must not be weakened either. **The coordinator decides between A and B; the operator does not.** Record the decision (A or B, date, who decided) in the checklist under "Decision gate G1" before step B1. Nothing in stages B or E starts before that: the decision changes what is built (B2–B4), which SQL file the export is checked against (E3/E4), and what the landing change contains (L1–L4).

### Option A: land F8 on the pre-F4–F6 dashboard state

The definition is built with the ten datasets on three pages, using the **`HEAD` query text for datasets 5 and 6** (`git show 00f619b:src/03_dashboard_queries.sql`, the blocks under `-- Dataset 5:` and `-- Dataset 6:`) and the current text for the other eight (identical to `HEAD`). No dataset 11. The F8 spec, contracts and tests stay as they are.

What A costs (reproduced offline on 2026-12-28 in a temporary copy of the working tree outside Git, with only `src/03_dashboard_queries.sql` replaced by the `HEAD` version: `pytest tests/pipeline/test_stock_cover_alert.py tests/test_notebook_b2b.py` gave **6 failed, 24 passed**):

- **3 F5 tests fail** in `tests/test_notebook_b2b.py`: `test_dashboard_datasets_with_b2b_rows` and `test_dashboard_datasets_after_a_skipped_b2b_step` (they need the `b2b_contracts` series and the `units_p10`/`units_p90` interval columns of dataset 5, and the `demand_type` filter of dataset 6), and `test_dashboard_datasets_5_and_6_state_the_demand_type_dependency` (it needs the `demand_type … src/04_demand_forecast.py` header lines).
- **3 F6 tests fail** in `tests/pipeline/test_stock_cover_alert.py`: `test_dataset_11_orders_by_cover_with_undefined_last` and `test_dataset_11_text` (no dataset 11), and `test_datasets_1_to_10_are_unchanged`. The last one fails on more than the comment rewording: its fixture `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql` carries the F4/F5 text of datasets 5/6 (10 matches for `forecast_p10`/`demand_type`), so the `HEAD` file is not a prefix of it.
- Therefore A cannot land from the current working tree with the F5/F6 tests present: checklist E4 (full suite green) would fail. In practice A means landing F8 from a tree **without** the uncommitted F4–F6 changes to `src/03_dashboard_queries.sql`, the F5/F6 tests and the F6 fixture, the F6 `refresh_stock_cover` job task and the F4–F6 README text. C-B5 is then checked against the two-task `HEAD` jobs block. How that tree is produced (commit order, a separate clone) is the coordinator's decision, not this kit's.
- After F8 has landed, F4–F6 can only be committed after their dashboard changes go through the F8 edit loop: change datasets 5/6 and add dataset 11 in the editor once the F4–F6 tables and columns exist in the workspace, export, update the SQL file, and amend the F8 test constants and contracts (the option B list below) in the same change.
- F8's own README edits exist only in the working-tree `README.md`, mixed with the F4–F6 text: the "Changing the dashboard (edit loop)" block under "Dashboard and Genie" (T027/T028: its lead paragraph, the six numbered steps, the "modified remotely" paragraph and the "Open point before the first export" paragraph) and the last sentence of "Tested so far" ("The dashboard definition for the bundle has not been exported yet: …", T038). They are not in `readme-landing-edits.md`, which assumes the edit-loop block is already present. Under A, step L4 first copies these F8 passages unchanged from the working-tree `README.md` into the A-tree `README.md` (same places: directly after the dashboard's widget tables and before the Genie paragraph, and at the end of "Tested so far"; no F4–F6 sentence or Stock-page table comes with them), then applies `readme-landing-edits.md`: it removes the "Status: …" sentence, replaces the "Open point" paragraph with the decision taken (A, and that F4–F6 dataset changes go through the edit loop later), and replaces the "Tested so far" sentence (§4).
- The staged README landing text assumes the F6 refresh task and alert (`readme-landing-edits.md` §2 step 12 "pipeline again", step 15, §3 `databricks.yml` row). Under A those parts are dropped at landing and come back with F6.
- In the build workspace the forecast should come from the `HEAD` notebook, or the `HEAD` dataset 5 sums F5 B2B rows into its forecast series. This does not change the exported query text, only what V1 shows.

### Option B: amend F8 to the F4–F6 state

F8 is re-planned (`/speckit-plan`, `/speckit-tasks`) so that the definition contains the current file's eleven datasets on four pages, built after F4–F6 have actually run in the build workspace. The F4–F6 tests stay unchanged and keep passing. Exact changes, all made before B1 and reviewed like any spec change:

- **spec.md**: Current State table and "the ten datasets" (add dataset 11 `stock_cover_watchlist`); FR-002 (eleven datasets; drop the "MUST NOT reference F4–F6 design objects" clause for the objects now built); FR-003 (four pages: retail sales, forecast, B2B, stock); FR-020, SC-001 (11 datasets), SC-002 (four pages), the "Dashboard definition" entity and the assumption that F4's dataset 5 and F6's dataset 11 are not part of F8.
- **data-model.md**: Part A adds `gold_stock_cover` (dataset 11) and the `gold_demand_forecast` columns `forecast_p10`, `forecast_p90`, `demand_type` (datasets 5, 6); Part B keeps only what no dataset reads (`model_set_run_id`, `silver_inventory`, the CRM category column); Part C counts (11 datasets, 4 pages).
- **contracts/dashboard-definition.md**: C-D2 (11 names, add `stock_cover_watchlist`); C-D4 forbidden list reduced to `model_set_run_id` and `silver_inventory`; C-D6 (4 pages: retail sales 1–4, forecast 5–6, B2B 7–10, stock 11); the widget table (dataset 5 band `units_p10`–`units_p90` and series `actual`/`forecast`/`b2b_contracts`; dataset 11 table and below-threshold counter, as its header comment says).
- **contracts/bundle-resource.md**: C-B5 baseline is the three-task jobs block with `refresh_stock_cover`.
- **contracts/operator-checklist.md**: B1 prerequisites add the F4 interval forecast run, the F5 forecast with `demand_type`, the F6 inventory data and stock-cover pipeline update; B2 eleven datasets; B4 four pages; D2 inventory input and the split setup (below); D4 eleven datasets; D7 (datasets 5 and 6 empty, dataset 11 `forecast_missing`); V1 per page including Stock; the mapping table.
- **Clean-workspace deploy order under B (FR-010).** In the working tree `src/00_setup.sql` also creates an empty placeholder `gold_demand_forecast` (F6, the `CREATE TABLE IF NOT EXISTS … gold_demand_forecast` cell), so running the whole notebook at D2 would make "deploy before any table exists" (D4) untrue. Under B the setup is split: D2 runs only the schema and volume cells (and the `LIST` check) of `src/00_setup.sql`, plus sales data **including the `inventory/` files** (`src/01_generate_data.py` writes them; or upload `data/inventory/`) and the CRM files; the placeholder cell runs after D4/D5 and before the pipeline in D6 (the pipeline's `gold_stock_cover` needs the forecast table to exist). D7 then expects datasets 5–6 to return no rows (empty placeholder) and dataset 11 to show rows with `undefined_reason = 'forecast_missing'` (`src/pipeline/retail_pipeline.sql`, `forecast_rows = 0`), because the inventory is present but no forecast has run. The alternative, re-planning FR-010 to "before any pipeline table exists", is a spec change for the G1 re-plan, not an operator choice.
- **Staged test module constants** (`test_dashboard_definition.py`): `EXPECTED_NAMES` gains `"stock_cover_watchlist"` as the eleventh entry; `EXPECTED_PAGES = 4`; `FORBIDDEN_PLANNED = ("model_set_run_id", "silver_inventory")`; the names and docstrings of `test_sql_file_splits_into_the_ten_datasets`, `test_cd2_ten_datasets_named_per_contract` and `test_cd6_three_pages_and_every_dataset_used` follow the new counts. Rule logic is unchanged. `silver_inventory` stays on the list because no dataset reads it, although the F6 pipeline now builds it (`src/pipeline/retail_pipeline.sql`); it is no longer "planned only".
- **C-D4 trap from the F6 banner (B2).** The splitter gives every line after `-- Dataset 10:` to dataset 10 until the next header, so in the working-tree SQL file the F6 "Stock page" banner ("Requires silver_inventory and gold_stock_cover …") belongs to dataset 10's block. C-D3 strips comments and is not affected, but C-D4 searches the raw query text, comments included, for the forbidden names, and `silver_inventory` stays forbidden under B. So in B2 paste each query only from its `SELECT` up to its terminating `;`, never the comment lines after it.
- **Self-test**: `synthetic_definition()` groups four pages (Retail sales 1–4, Forecast 5–6, B2B 7–10, Stock 11); the counts in the landing simulations stay 13 tests; the parametrised planned-object test follows `FORBIDDEN_PLANNED`. The focused scratch checks in E4 (the deliberate breaks) and U1 (`LIMIT 3`) are not full-suite acceptance: the full suite counts only after each scratch edit has been reverted.
- **verify_prerequisites.sql**: add `gold_stock_cover` (dataset 11) and a column check for `forecast_p10`, `forecast_p90`, `demand_type` on `gold_demand_forecast`.
- **readme-landing-edits.md**: eleven datasets on four pages; keep the F6 refresh and alert text.
- Still needed under B: the dataset 1/9 comment rewording (T014/T015) fails the F6 fixture test unless the fixture's two comment lines change in the same change. That is a change to an F6 test fixture and needs the coordinator's approval as part of the decision.

## Ordered steps

Record every step in the results table of `../contracts/operator-checklist.md`: date, environment type only (for example "Free Edition, fresh workspace"), outcome `passed`/`failed`/`pending`, and a reason for `failed`/`pending`. Never record URLs, user names, e-mail addresses, warehouse ids or tokens. A step that was not run is `pending`. Each step below needs only the steps above it.

### G. Decision gate

1. **G1** The coordinator records A or B (above) in the checklist. Under B, the spec, contract and staged test changes listed for B are made and reviewed first, and the counts below follow the amended contracts. Without G1, stop here.

### B. UI build (once, in a build workspace)

1. **B1** Prerequisites: `src/00_setup.sql`; sales data (`src/01_generate_data.py`); CRM files (Odoo extract, or upload `data/odoo/` to `/Volumes/<catalog>/<schema>/raw/odoo/`); a pipeline run; `src/02_metric_view.sql`; a forecast run (under B also the F4–F6 runs listed for B). Run `verify_prerequisites.sql`: all nine objects visible, `gold_crm_opportunities` has rows. Without CRM rows the B2B page cannot be checked: record `pending: CRM data unavailable`.
2. **B2** New draft dashboard "Retail sales and demand". Add the datasets named exactly as in C-D2 (under A: `kpis_last_30_days`, `monthly_revenue_by_category`, `store_scorecard`, `promo_lift_by_category`, `actual_and_forecast_weekly`, `forecast_watchlist`, `b2b_open_pipeline`, `retail_vs_b2b_by_quarter`, `b2b_win_rate`, `b2b_lost_reasons`, with the `HEAD` text for datasets 5 and 6). Paste each query from its `SELECT` up to its terminating `;`, without the comment lines around it (under B this keeps the F6 "Stock page" banner out of dataset 10, see option B), removing only the `workspace.retail_demo.` prefix; change nothing else in the query text. Set each dataset's catalog/schema selector to the build location. Every preview returns rows.
3. **B3** Widgets per the C-D widget table: KPI counters revenue and units **with** comparison (`revenue_change_pct`, `units_change_pct`), gross margin and margin % **without**; dataset 9 only the win-rate bar chart; the lost-reasons chart on dataset 10. Record which form the comparison took (counter comparison field, or a second small counter).
4. **B4** Canvas pages per C-D6 (under A three: Retail sales 1–4, Forecast 5–6, B2B 7–10). Put filters (category on the forecast page, region on the B2B page) as filter widgets **on the page**, not on a global-filters page: a global-filters page counts as an extra page and fails C-D6. Every dataset is used by at least one widget.

### E. Export and first checks (from a clone of `nsandrin-clean` in the decided state)

1. **E1** `databricks bundle generate dashboard --existing-path "<draft path>" --dashboard-dir src/dashboards --resource-dir <scratch dir outside the repo>`. Rename the output to `src/dashboards/retail_sales_and_demand.lvdash.json`; delete the scratch YAML.
2. **E2** `python specs/007-dashboard-as-code/operator/dashboard_tool.py normalise src/dashboards/retail_sales_and_demand.lvdash.json <tmp> --strip-location-keys`, then move `<tmp>` over the file. Use this tool on every platform: it writes LF line endings, and C-D8 compares bytes, so a CRLF file (for example from `python -m json.tool` on Windows) fails. The tool lists the `catalog`/`schema` keys it removed. **Copy the normalised file to a scratch path outside the repository** as the "first normalised export"; E5 compares against it.
3. **E3** `python specs/007-dashboard-as-code/operator/dashboard_tool.py check src/dashboards/retail_sales_and_demand.lvdash.json --sql <SQL file of the decided landing state>`. Under A, the SQL file is a scratch copy of `src/03_dashboard_queries.sql` with the `HEAD` datasets 5/6 and no dataset 11. Every C-D rule prints `ok`. The tool never edits query text: if `check` reports a qualifier, warehouse id, URL, user path or e-mail (by line number, without the value), fix it in the editor and export again (E1–E2), or remove that value from the file by hand and run E2 again.

### L. Prepare the landing files locally (working tree only, nothing committed)

1. **L1** `src/03_dashboard_queries.sql` is in the decided landing state, with the dataset 1 and dataset 9 comment rewordings from `readme-landing-edits.md` §0 applied (query text unchanged), together with whatever the decision requires for the F6 fixture `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql`.
2. **L2** `python specs/007-dashboard-as-code/operator/dashboard_tool.py apply-bundle databricks.yml <tmp>`, review `<tmp>` (only the `variables:` block after `bundle:` and the `dashboards:` block at the end of `resources:` are new), then move it over `databricks.yml`.
3. **L3** Copy `specs/007-dashboard-as-code/operator/test_dashboard_definition.py` to `tests/test_dashboard_definition.py` unchanged.
4. **L4** Under A, first copy F8's own README passages (edit-loop block and "Tested so far" sentence) from the working-tree `README.md` into the A-tree `README.md`, as described under option A. Then apply `readme-landing-edits.md` to `README.md`, and add the `.gitattributes` line from its §5.

### E (continued). Offline acceptance, repeat export, review

1. **E4** From the repository root: `python -m pytest -q tests/test_dashboard_definition.py` (13 passed, none skipped). Then the quickstart §1 deliberate breaks one at a time, each failing its test and reverted after each: rename a dataset (C-D2); add `workspace.retail_demo.` to a query (C-D4); add `"catalog": "x"` to a dataset (C-D5); add an `https://` string (C-D7); reindent the file or save it with CRLF line endings (C-D8); change `default: retail_demo` (C-B4). Then the drift demonstration (T026): change dataset 10 only in the JSON (for example insert `LIMIT 3` before its last line) and see C-D3 fail; make the same change in `src/03_dashboard_queries.sql` (before the terminating `;`) and see it pass; revert both and see it pass. Then `python -m pytest -q --durations=5 --cov`, `ruff check .`, `sqlfluff lint src`. Record the results (T021/T026).
2. **E5** Export the **unchanged** draft again (E1, E2) into a scratch path and compare it byte for byte with the "first normalised export" saved in E2 (`cmp` or `fc /b`). Record identical, or the fields that differ. Depends on the build workspace (B), not on stage D.
3. **E6** Review the full change set before committing: `git status`, `git diff`, and the complete contents of every new file (`git diff` does not show untracked files): the definition file, `tests/test_dashboard_definition.py`, `.gitattributes`. The change set is the new definition file, the new test module, the two `databricks.yml` insertions, the dataset 1/9 comment rewordings, the README edits and the `.gitattributes` line, plus whatever the decision requires. No environment values.
4. **L5** Commit them together and open the pull request (implementer's step, outside this kit; T022).

### D. Clean-workspace deploy

1. **D1** A workspace with no dashboard, pipeline or job from this project.
2. **D2** Setup, sales data, CRM files. Under A, `src/00_setup.sql` of the A tree (schema and volume only). Under B, run only the schema and volume cells and the `LIST` check of `src/00_setup.sql`, **not** the `gold_demand_forecast` placeholder cell (it runs in D6), and make sure the sales data includes the `inventory/` files (`src/01_generate_data.py`, or upload `data/inventory/`). Then verify no table exists in the schema yet (`SHOW TABLES IN <catalog>.<schema>` returns nothing). Note whether a SQL warehouse named "Serverless Starter Warehouse" exists (record yes/no only, never a name or id).
3. **D3** `databricks bundle validate --target dev`. If the CLI rejects `dataset_catalog`/`dataset_schema`, **stop and escalate** (a CLI pin change is a workflow change).
4. **D4** `databricks bundle deploy --target dev` before any table exists: exactly one dashboard "Retail sales and demand" (with the dev prefix) with exactly the C-D2 datasets.
5. **D5** `databricks bundle deploy --target dev --var schema=f8_probe_missing`; open a dataset: "not found" for `f8_probe_missing`. Redeploy with the defaults; still one dashboard.
6. **D6** Under B, first run the placeholder cell of `src/00_setup.sql` (`CREATE TABLE IF NOT EXISTS … gold_demand_forecast`); the pipeline's `gold_stock_cover` needs it. Then `databricks bundle run retail_pipeline`, then `src/02_metric_view.sql`. Do not run the forecast yet.
7. **D7** Open the dashboard: datasets 1–4 and 7–10 render, 5–6 show an error or no data (under B: no rows, the placeholder is empty). Under B dataset 11 shows rows with `undefined_reason` `forecast_missing` (inventory present, no forecast yet).
8. **D8** `databricks bundle run retail_daily`: `gold_demand_forecast` and `forecast_accuracy` exist. Run the forecast part of `verify_prerequisites.sql` only now.

### U. Update

1. **U1** Add `LIMIT 3` to dataset 10 in the JSON **and** in `src/03_dashboard_queries.sql`. In the SQL file the query ends with `;`, so insert the clause before the semicolon (`… ORDER BY deals DESC LIMIT 3;`), not after it. Offline tests pass.
2. **U2** `git diff` shows only dataset 10 in both files.
3. **U3** `databricks bundle deploy --target dev`: lost-reasons chart shows at most 3 bars; still one dashboard.
4. **U4** Revert both edits and redeploy.
5. **U5** Rename one widget title in the workspace; `databricks bundle deploy` without `--force` stops with "modified remotely".
6. **U6** Remote-edit recovery, in the isolated test workspace, without committing anything: `databricks bundle generate dashboard --resource retail_sales_and_demand --force` (pull), normalise (E2), check (E3, catches qualifiers, warehouse ids or user paths the pull brings back), then `git diff`: it must show only the renamed title. If it shows anything else, **stop**, record what differs (field names only) and escalate; do not deploy. Otherwise rename the title back to the original in the workspace editor, pull, normalise and check again, and confirm `git diff` is empty (the local copy is reconciled with the committed file; if a difference remains, restore the file from Git). Then run `databricks bundle deploy --target dev` **without** `--force`; record whether it succeeds or still reports "modified remotely" (if it does, record `failed` with that reason and escalate). Never commit the U1 or U6 scratch changes, and never use `--force` to deploy over the remote edit.

### V. Verification

1. **V1** After D8, every widget on every page renders with no query error; record per page.
2. **V2** Datasets 7, 9 and 10 return rows. A zero B2B line in dataset 8 is not evidence.
3. **V3** The location used matches `var.catalog`/`var.schema` (D5 plus dataset settings).
4. **V4** Trusted pull request with the landing change: `bundle-validate` passes, and the trusted CI log shows the dashboard resource loaded and the `warehouse_id` lookup resolved (T032). Record only these outcomes (yes/no), never the resolved id or the warehouse name. Missing secrets: `pending: CI secrets not configured`, never `passed`.
5. **V5** Throwaway pull request pointing `file_path` at a missing file: `bundle-validate` fails. Close without merging. A credentials failure does not count.
6. **V6** A developer new to the project makes a one-query change by following README alone.

## Notes

- Line endings: C-D8 compares the file's bytes, so the committed file and the working copy must both be LF. The landing change adds `src/dashboards/*.lvdash.json text eol=lf` to `.gitattributes` (`readme-landing-edits.md` §5), so a Windows checkout with `core.autocrlf=true` also gets LF. `dashboard_tool.py normalise` always writes LF.
- The dashboard key order is kept as exported (research R7); never sort keys.
- The C-D7 16-hex rule (C-B3 "no literal id in the JSON") is checked on the whole definition text. If a genuine export trips it on a value that is not a warehouse id, record the line number in the checklist and escalate; do not edit the rule.
- Nothing here needs or stores credentials; `databricks auth login` is done interactively by the operator.
