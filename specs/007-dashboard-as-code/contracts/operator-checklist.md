# Contract C-O: manual operator checklist

**Requirements**: FR-017 to FR-019, US4, SC-008 | **Uses**: [dashboard-definition.md](./dashboard-definition.md), [bundle-resource.md](./bundle-resource.md)

This checklist is how the workspace and CI acceptance criteria get evidence. Run it in order, and record every step in the results table at the end. **A step that was not run is `pending`, with a reason. It is never `passed`.** Record the environment type only (for example "Free Edition, fresh workspace"). Do not record workspace URLs, user names, e-mail addresses, warehouse ids or tokens.

No step has been run while planning. Every result below is `pending`.

The ordered run sheet, the staged landing files and the cross-feature conflict (uncommitted F4–F6 edits to datasets 5, 6 and a new dataset 11 in `src/03_dashboard_queries.sql`) are in [../operator/README.md](../operator/README.md). The run sheet interleaves the local landing preparation (L1–L4) between E3 and E4; every step there needs only the steps before it.

## Decision gate G1 (before any B or E step)

The coordinator, not the operator, chooses option A (land F8 on the pre-F4–F6 dashboard state) or option B (amend F8 to the F4–F6 state); both options and their costs are in [../operator/README.md](../operator/README.md), "Cross-feature conflict". Under B the spec, contract and staged-test changes listed there are made and reviewed before B1, and the counts in this checklist follow the amended contracts. Stages B and E do not start until the decision is recorded here.

| Decision | Date | Decided by (role only) |
| --- | --- | --- |
| pending | — | — |

## Stage B: UI build (once)

| Step | Action | Expected result |
| --- | --- | --- |
| B1 | In a build workspace, make sure these exist: `00_setup.sql`; sales data; CRM files (Odoo extract or `data/odoo/` upload to `/Volumes/<catalog>/<schema>/raw/odoo/`); pipeline run; `02_metric_view.sql`; forecast run. Run `operator/verify_prerequisites.sql`. | All nine source objects in data-model Part A (supporting the ten datasets) exist. `gold_crm_opportunities` has rows. |
| B2 | Create a draft dashboard "Retail sales and demand". Add ten datasets named exactly as in C-D2. Paste each query from `src/03_dashboard_queries.sql`, from its `SELECT` up to its terminating `;` and without the comment lines around it, with the `workspace.retail_demo.` prefix removed, and set the dataset's catalog/schema selector to the build location. | Ten datasets, and each preview returns rows. |
| B3 | Build the widgets per the C-D widget table, with KPI counters per FR-005: revenue and units with comparison, gross margin and margin % without. | Every widget renders. The step records which form the comparison took (counter comparison field, or a second counter). |
| B4 | Arrange three pages: Retail sales (1–4), Forecast (5–6), B2B (7–10). | Three pages, and every dataset is used. |

## Stage E: export

| Step | Action | Expected result |
| --- | --- | --- |
| E1 | `databricks bundle generate dashboard --existing-path "<draft path>" --dashboard-dir src/dashboards --resource-dir <scratch>`. Rename the output to `retail_sales_and_demand.lvdash.json` and delete the scratch YAML. | One `.lvdash.json` in `src/dashboards/`. |
| E2 | Normalise and remove per-dataset `catalog`/`schema` keys: `python specs/007-dashboard-as-code/operator/dashboard_tool.py normalise <file> <tmp> --strip-location-keys`, then move `<tmp>` over `<file>` (on Linux/macOS `python -m json.tool --indent 2 --no-ensure-ascii <file> <tmp>` gives the same layout but does not strip keys; on Windows it writes CRLF, which fails C-D8). Copy the result to a scratch path outside the repository as the first normalised export. | File in canonical layout with LF line endings (C-D8); C-D5 holds. |
| E3 | `dashboard_tool.py check <file> --sql <SQL file of the decided landing state>`. Remove any remaining qualifiers, warehouse ids, user paths and e-mail addresses it reports (by line number) in the editor and re-export, or by hand, then re-run E2. | C-D1 to C-D8 print `ok`; C-D4, C-D5 and C-D7 hold. |
| E4 | After the local landing preparation L1–L4 in the run sheet (SQL file in the decided state, `apply-bundle`, test module copied to `tests/`, README and `.gitattributes` edits; nothing committed), run `python -m pytest -q tests/test_dashboard_definition.py`, the quickstart §1 deliberate breaks, the C-D3 drift demonstration (JSON-only change fails, same change in the SQL file passes, revert both), and the full suite, `ruff check .` and `sqlfluff lint src`. | 13 passed, none skipped; each break fails its rule; drift demonstration as described; full suite green. |
| E5 | Export the **unchanged** draft a second time (E1 and E2) into a scratch path and compare it byte for byte with the first normalised export saved in E2. | Identical (SC-004, operator part). If not identical, record which fields differ. |
| E6 | Review `git status`, `git diff` and the complete contents of every new (untracked) file. The landing change set is: the new definition file, the new `tests/test_dashboard_definition.py`, the two `databricks.yml` insertions (variables, dashboard entry), the dataset 1 and dataset 9 comment rewordings, the README edits and the `.gitattributes` line (tasks T022), plus whatever the G1 decision requires. | That change set only, with no environment values. Ready for review. (Committing and opening the PR are the implementer's steps, not part of planning.) |

## Stage D: clean-workspace deploy

| Step | Action | Expected result |
| --- | --- | --- |
| D1 | Use a workspace with **no** dashboard, pipeline or job from this project. | Confirmed empty of project resources. |
| D2 | Run `00_setup.sql` (under option B only its schema and volume cells and the `LIST` check, not the `gold_demand_forecast` placeholder cell, which runs in D6), generate or upload the sales data (under B including the `inventory/` files), and upload the CRM files. Check that the schema has no table yet. Note whether a SQL warehouse named "Serverless Starter Warehouse" exists. | Volume populated; no table in the schema. Recorded: yes/no only, never a warehouse name or id. |
| D3 | `databricks bundle validate --target dev`. | Passes; the dashboard, variables and warehouse lookup resolve. This proves the CLI accepts `dataset_catalog`/`dataset_schema` (research R2). |
| D4 | `databricks bundle deploy --target dev`. | Succeeds before any table exists (FR-010). Exactly **one** dashboard named "Retail sales and demand" (with the dev prefix) is created, and it has exactly **10** datasets with the C-D2 names (SC-001). |
| D5 | Location probe: `databricks bundle deploy --target dev --var schema=f8_probe_missing`, then open any dataset. Afterwards redeploy with the defaults. | The probe dashboard's datasets fail with "not found" for `f8_probe_missing`, which shows they read from the variable (US1 scenario 3). After the default redeploy, still one dashboard. |
| D6 | Under option B first run the placeholder cell of `00_setup.sql` (`CREATE TABLE IF NOT EXISTS … gold_demand_forecast`, needed by the pipeline's `gold_stock_cover`). Run the pipeline only (`databricks bundle run retail_pipeline`, or start it in the UI), then `02_metric_view.sql`. **Do not** run the forecast yet. | Pipeline update succeeds and the metric view exists. |
| D7 | Forecast-missing check (US1 scenario 4): open the dashboard. | Datasets 1–4 and 7–10 render. Datasets 5 and 6 show an error or no data (under B: no rows, the placeholder is empty). Under B, dataset 11 shows rows with `undefined_reason` `forecast_missing`. |
| D8 | Run the forecast: `databricks bundle run retail_daily`, or the notebook. Then run the forecast counts of `operator/verify_prerequisites.sql`. | `gold_demand_forecast` and `forecast_accuracy` exist and have rows. |

## Stage U: update (edit and redeploy)

| Step | Action | Expected result |
| --- | --- | --- |
| U1 | In the JSON **and** in `03_dashboard_queries.sql`, add `LIMIT 3` to the end of dataset 10's query (`b2b_lost_reasons`). In the SQL file insert it before the terminating `;` (`ORDER BY deals DESC LIMIT 3;`). Changing both keeps the C-D3 guard green. | Offline tests pass. |
| U2 | `git diff`. | Only dataset 10's query lines change, in both files (SC-004 diff part). |
| U3 | `databricks bundle deploy --target dev`. | The published dashboard's lost-reasons chart shows at most 3 bars, no other dataset changes, and there is still exactly **one** dashboard (SC-003, FR-011). |
| U4 | Revert both edits and redeploy. | The chart shows all reasons again, with one dashboard. |
| U5 | Remote-edit guard: in the workspace, rename one widget title on the deployed dashboard, then run `databricks bundle deploy` **without** `--force`. | Deploy stops with a "modified remotely" error and the workspace edit is kept (FR-012, C-B7). |
| U6 | In the isolated test workspace, nothing committed: pull with `databricks bundle generate dashboard --resource retail_sales_and_demand --force`, then E2 and E3, then `git diff`. If the diff shows anything besides the title, stop and escalate. Otherwise rename the title back to the original in the workspace, pull, E2 and E3 again, and reconcile the local copy with the committed file (restore it from Git if a difference remains). Then `databricks bundle deploy --target dev` **without** `--force`. | The first diff shows only the renamed title; after the title is restored the diff is empty. The U6 scratch change is never committed and no deploy uses `--force`. Record whether the final deploy succeeded or still reported "modified remotely" (then `failed` and escalate). |

## Stage V: verification

| Step | Action | Expected result |
| --- | --- | --- |
| V1 | After D8, open each page and every widget. | 100% of widgets render with no query error (SC-002). Record the result per page: Retail sales, Forecast, B2B. |
| V2 | B2B evidence: confirm datasets 7, 9 and 10 return rows. | Rows present. **A B2B line at 0 in dataset 8 is not evidence of CRM data**, because `gold_store_b2b_monthly` coalesces to 0. |
| V3 | Confirm the location used: D5's result plus the dataset settings show `var.catalog`/`var.schema`. | Matches the defaults or the configured override. |
| V4 | CI: on a **trusted** pull request that contains the dashboard, check `bundle-validate`. | Passes, and the trusted CI log shows the dashboard resource was loaded and the `warehouse_id` lookup resolved (SC-006, T032). Record only these outcomes (yes/no), never the resolved id or warehouse name. If the secrets are missing, the run fails with the existing credentials message. Record `pending: CI secrets not configured`, **not** passed. |
| V5 | CI negative check: in a throwaway pull request, point `file_path` at a missing file. | `bundle-validate` fails. Close the PR without merging. |
| V6 | README walk-through (SC-007): a developer new to the project follows README alone to make a one-query change. | Change shipped without rebuilding by hand, or the gaps are recorded. |

## Acceptance criteria → steps (SC-008)

| Criterion | Steps |
| --- | --- |
| US1-1 / SC-001 / F8 "deploy to fresh workspace creates dashboard with all ten datasets" | D1, D3, D4 |
| US1-2 / SC-002 / F8 "renders after pipeline and forecast have run" | D6, D8, V1, V2 |
| US1-3 (non-default location) | D5, V3 |
| US1-4 (forecast not run yet) | D7 |
| US2-1 / SC-003 / F8 "changing a dataset query and redeploying updates the dashboard" | U1, U3, U4 |
| US2-2 / SC-004 (diff only own edits, repeatable export) | E2, E3, E5, U2, U6 |
| US2-3 / FR-012 (remote edits warned) | U5, U6 |
| US3-1, US3-2, US3-3 / SC-006 / F8 "CI from F1 validates the bundle including the dashboard" | D3, V4, V5 |
| SC-005 (no fixed location, secrets or planned objects) | E3, E4 |
| SC-007 (README alone) | V6 |
| FR-003 / FR-005 (widgets, KPI comparisons; dataset 9 bar chart only, lost reasons on dataset 10) | B3, B4, V1 |
| US4 / SC-008 (one checklist, every step recorded) | all stages; results table below |

## Results (fill in; all pending at plan time)

One row per step (FR-018; data-model.md `OperatorChecklistResult.outcome` and `.reason`). As of 2026-12-28 no step has been run: the implementation on `nsandrin-clean` was offline only.

| Step | Date | Environment type | Outcome | Reason (required if failed or pending) |
| --- | --- | --- | --- | --- |
| B1 | — | — | pending | decision gate G1 not recorded; no workspace available; forecast tables, CRM data and metric view unavailable |
| B2 | — | — | pending | decision gate G1 (datasets 5, 6 and 11, operator/README.md) not recorded; no workspace available |
| B3 | — | — | pending | no workspace available |
| B4 | — | — | pending | no workspace available |
| E1 | — | — | pending | depends on B; no workspace available |
| E2 | — | — | pending | depends on E1 (normaliser ready: `operator/dashboard_tool.py normalise`, tried only on synthetic fixtures) |
| E3 | — | — | pending | depends on E1 |
| E4 | — | — | pending | depends on E3 and the local landing preparation L1–L4; definition file does not exist yet (test module staged in `operator/`, fails all 13 tests on the current tree as expected) |
| E5 | — | — | pending | depends on B (build workspace) and the first normalised export (E2); no workspace available |
| E6 | — | — | pending | depends on E4 and E5 |
| D1 | — | — | pending | no clean workspace |
| D2 | — | — | pending | no clean workspace |
| D3 | — | — | pending | no clean workspace; CLI key support unproven; warehouse lookup unresolved |
| D4 | — | — | pending | depends on D3 and the landed definition |
| D5 | — | — | pending | depends on D4 |
| D6 | — | — | pending | depends on D4; metric view not created |
| D7 | — | — | pending | depends on D6 |
| D8 | — | — | pending | forecast tables unavailable |
| U1 | — | — | pending | depends on the landed definition (E4) |
| U2 | — | — | pending | depends on U1 |
| U3 | — | — | pending | depends on D |
| U4 | — | — | pending | depends on U3 |
| U5 | — | — | pending | depends on D |
| U6 | — | — | pending | depends on U5 |
| V1 | — | — | pending | depends on D8; forecast tables and CRM data unavailable |
| V2 | — | — | pending | CRM data unavailable; dataset 8 zeros are not evidence |
| V3 | — | — | pending | depends on D5 |
| V4 | — | — | pending | CI secrets not configured or not confirmable from the branch; warehouse lookup in the CI workspace unresolved; landing change not opened |
| V5 | — | — | pending | CI secrets not configured; a credentials failure does not prove the negative check |
| V6 | — | — | pending | edit loop documented in README, but the definition has not landed and no workspace is available |
