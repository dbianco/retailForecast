# README edits held for the landing change (T016 second bullet, T017, T018)

These edits describe the dashboard as deployed by the bundle. They land in the **same change** as the exported definition file, `tests/test_dashboard_definition.py` and the `databricks.yml` dashboard entry (tasks-review warning 4). Until then README would describe a file that does not exist. Apply them by hand in the landing change, against the README text at that time; the "before" text below is the README on `nsandrin-clean` working tree as of 2026-12-28 (with the uncommitted F4–F6 edits).

In the same change, remove the sentence that starts with "Status: the dashboard definition is not in the repository yet" from the "Changing the dashboard (edit loop)" paragraph, and replace the "Open point before the first export" paragraph with the decision taken (see `README.md` in this folder, "Cross-feature conflict").

Under option A the landing tree's `README.md` does not yet contain F8's own passages, because they exist only in the working-tree `README.md` next to the F4–F6 text: the "Changing the dashboard (edit loop)" block (T027/T028) and the last "Tested so far" sentence (T038). Copy them unchanged into the A-tree `README.md` first (run sheet step L4), then apply the edits on this page.

## 0. Comment rewordings and the KPI row (T014, T015, T016 first bullet; FR-005, plan-review warning 2)

These were applied and then reverted during the offline implementation, because the uncommitted F6 test `tests/pipeline/test_stock_cover_alert.py::test_datasets_1_to_10_are_unchanged` pins datasets 1–10 of `src/03_dashboard_queries.sql` byte for byte (comments included) against `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql`. With the rewordings in place that test failed (1 failed, 509 passed); after the revert the suite is green again. Landing them is part of the coordinator's A/B decision (`README.md` in this folder, "Cross-feature conflict"). Under B, the fixture's two comment lines change in the same change. Under A the rewording is the smaller problem: landing the `HEAD` datasets 5/6 without dataset 11 fails six F5/F6 tests (three in `tests/test_notebook_b2b.py`, three in `tests/pipeline/test_stock_cover_alert.py`, including this one, whose fixture carries the F4/F5 text of datasets 5/6), so A lands from a tree without the uncommitted F4–F6 dashboard changes and tests. Do not weaken the F5 or F6 tests.

Under A, also leave out the F6-only parts below (§2 step 12 "pipeline again", step 15, and "pipeline again for stock cover" in the §3 `databricks.yml` row); they come back with F6.

In `src/03_dashboard_queries.sql` (comment lines only; query text unchanged):

- dataset 1 header: `-- Widgets: 4 counters (revenue, units, gross margin, margin %), each with the change vs. the previous 30 days` → `-- Widgets: 4 counters (revenue, units, gross margin, margin %); revenue and units also show the change vs. the previous 30 days`
- dataset 9 header: `-- Widgets: bar chart of win_rate by industry, and a table of lost reasons` → `-- Widget: bar chart of win_rate by industry (the lost-reasons chart is on dataset 10)`

In `README.md`, "Dashboard and Genie" widget table, row "KPI counters":

- `Revenue, units, gross margin and margin % for the last 30 days, with change vs. the previous 30` → `Revenue, units, gross margin and margin % for the last 30 days; revenue and units also show the change vs. the previous 30`

## 1. "Dashboard and Genie" (T016, second bullet)

After the paragraph "**Dashboard “Retail sales and demand”** (…)" heading line, add one sentence to that paragraph or directly under it:

> The definition lives in `src/dashboards/retail_sales_and_demand.lvdash.json` and is deployed by the bundle (`databricks bundle deploy`); `src/03_dashboard_queries.sql` is its readable copy.

Also correct the dataset and page count in that heading line to what the exported definition actually contains (ten datasets on three pages if the decision keeps the F8 design; otherwise the decided count).

## 2. "How to run it", steps 9–14 (T017, research R12, FR-016)

Replace steps 9 to 13 so that the run order is: schema and volume (step 3, unchanged), sales data (step 4, unchanged), CRM files (steps 5–8, unchanged), then:

9. Run `databricks auth login` (if not done in step 8) and `databricks bundle deploy`. It creates the pipeline `retail-demo-pipeline`, the daily job and the dashboard "Retail sales and demand" (with the development-mode prefix on target `dev`). Deploy succeeds before any table exists; the dashboard's datasets fail or stay empty until the steps below have run. The bundle variables `catalog` and `schema` (defaults `workspace` and `retail_demo`) must equal the pipeline's catalog and schema and the forecast task's `catalog`/`schema` parameters in `databricks.yml`; change all of them together. On a workspace without a SQL warehouse named "Serverless Starter Warehouse", deploy with `--var warehouse_id=<id>`.
10. Run the pipeline: `databricks bundle run retail_pipeline`, or start it in the UI.
11. Run `src/02_metric_view.sql`.
12. Run the forecast: `databricks bundle run retail_daily` (pipeline, forecast, pipeline again), or run `src/04_demand_forecast.py` and then the pipeline again.
13. Open the dashboard. Readiness: datasets 2–3 need the metric view (step 11); datasets 5–6 need the forecast (step 12); datasets 7, 9 and 10 need the CRM files (steps 5–8). A B2B line at 0 in dataset 8 is **not** evidence of CRM data, because `gold_store_b2b_monthly` fills missing B2B values with 0. Fallback without the bundle: create the pipeline by hand (catalog `workspace`, schema `retail_demo`, serverless, both pipeline SQL files as source) and build the dashboard by hand from `src/03_dashboard_queries.sql`.
14. Create the Genie space following `genie/genie_space_setup.md`.
15. Optional: create the stock-out alert from `src/05_stock_cover_alert.sql` (see "Stock-out alert").

Step 9's sentence "Deploy succeeds before any table exists" depends on the G1 baseline. Under A it is true as written (the A-tree `src/00_setup.sql` creates only the schema and volume). Under B, step 3 runs the working-tree `src/00_setup.sql`, whose last cell creates an empty `gold_demand_forecast` placeholder (F6), so write instead: "Deploy succeeds before the pipeline has created any table (only the empty forecast placeholder from step 3 exists); the dashboard's datasets fail or stay empty until the steps below have run." This matches the checklist, where D2 under B runs only the schema and volume cells and the placeholder cell runs in D6.

Keep the "Upgrading an existing workspace" paragraph; its references to "step 9" become "step 9 (bundle deploy) or the fallback in step 13".

## 3. "Files and next steps" table (T018, FR-015)

- Add a row: `src/dashboards/retail\_sales\_and\_demand.lvdash.json` | Dashboard definition, exported from the editor and deployed by the bundle (source of truth).
- Change the `src/03_dashboard_queries.sql` row to: Readable copy of the dashboard dataset queries; must match the dashboard definition (checked by a test).
- Change the `databricks.yml` row to: Bundle: pipeline, daily job (pipeline, forecast, pipeline again for stock cover) and dashboard.
- Add a row: `tests/test\_dashboard\_definition.py` | Offline checks of the dashboard definition and the bundle entry.

## 4. "Tested so far" (T038 follow-up)

Replace the dashboard sentence with what the checklist results table shows at landing time, for example: "The dashboard definition passes the offline checks; deploying, rendering, updating and CI validation of the dashboard are not yet run in a Databricks workspace" until checklist D, U and V record `passed`.

## 5. `.gitattributes` (contract C-D8 byte form)

C-D8 compares the definition file's bytes with the canonical LF form. So that a Windows checkout with `core.autocrlf=true` also gets LF, the landing change adds this line to `.gitattributes` at the repository root (create the file if it does not exist; the repository has none today):

```
src/dashboards/*.lvdash.json text eol=lf
```

It affects only the dashboard definition. Review it in E6 with the other new files.
