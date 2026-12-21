# retailForecast: feature plan

Ten features for the retailForecast demo. Each one is sized to go through a full SDLC cycle on its own: requirements, design, task breakdown, implementation, tests, security review, documentation and pull request review. They build on the current code (see the [README](../README.md)) and are ordered so that early features make later ones easier to build and test.

## Summary

| # | Feature | Area | Size | Depends on |
| --- | --- | --- | --- | --- |
| F1 | CI pipeline: tests, linting and bundle validation | Engineering | M | — |
| F2 | Reliable Odoo extractor: retries, logging and unit tests | Odoo integration | M | F1 |
| F3 | Detect records deleted in Odoo | Odoo integration | M | F2 |
| F4 | Forecast prediction intervals | Forecast | M | F1 |
| F5 | B2B contracts as known future demand in the forecast | Forecast + CRM | L | F4 |
| F6 | Inventory, stock cover and stock-out alerts | Data + pipeline | L | F1, F4 |
| F7 | Region-based access with Unity Catalog row filters | Governance | M | — |
| F8 | Dashboard as code, deployed with the bundle | BI | M | F1 |
| F9 | Forecast review and approval app (Databricks App + Lakebase) | Apps | L | F4 |
| F10 | Customer health score written back to Odoo | Reverse ETL | L | F2 |

Size: S = up to 2 days, M = 3 to 5 days, L = 1 to 2 weeks, for one developer.

**Free Edition check.** The README runs on Databricks Free Edition. Before starting F1 (workspace token), F7 (row filters and column masks), F9 (Databricks Apps and Lakebase) and F6 (SQL alerts), confirm in the PRD that the feature is available there. If not, state that it needs a full workspace.

## How to run each feature through the SDLC

1. **Requirements:** turn the feature below into a short PRD: problem, users, scope, out of scope, acceptance criteria.
2. **Design and scoping:** list the files and tables it touches, data contracts, risks and open questions.
3. **Task breakdown:** split into tasks of one day or less, each with its own tests.
4. **Implementation:** one branch per feature (`feature/F<n>-<short-name>`), small commits.
5. **Testing:** unit tests for Python logic, SQL checks against the pipeline tables, and the acceptance criteria below as the definition of done.
6. **Security review:** secrets, permissions and new dependencies (see the security notes per feature).
7. **Documentation:** update the README sections the feature changes, and `genie/genie_space_setup.md` when tables change.
8. **Pull request and review:** link the PRD, show test results, and get a human review before merging to `main`.

---

## F1. CI pipeline: tests, linting and bundle validation

**Why.** Nothing runs automatically today: the forecast library, the data generator and the Odoo scripts were tested by hand. Every later feature needs a safety net.

**User story.** As a developer, I want every pull request to run tests and checks automatically, so that I know a change didn't break the demo before it is merged.

**Scope**
- `tests/` folder with pytest tests for `src/forecast_lib.py` (features never look back less than 28 days, `wape` and `bias` on known inputs, `build_panel` fills missing days up to the last sale date with 0 and leaves the forecast days empty) and for the generator (row counts, the 335 deliberate bad rows, same output for the same seed). The generator is a Databricks notebook, so move its logic into an importable module, or run it as a script, before testing it.
- Linting with ruff for Python and sqlfluff (Databricks dialect) for the SQL files.
- GitHub Actions workflow on pull requests: lint, tests, and `databricks bundle validate`.
- A small fixture dataset (2 stores, 3 products, 120 days) so tests run in under a minute.

**Acceptance criteria**
- A pull request with a failing test or lint error cannot be merged (branch protection on `main`).
- The workflow finishes in under 5 minutes.
- `databricks bundle validate` runs with credentials stored as GitHub secrets, never in the repository.

**Touches.** New `tests/`, `.github/workflows/ci.yml`, `pyproject.toml`; no change to runtime code.

**Security notes.** Workspace token for bundle validation stored as an encrypted secret, with read-only scope where possible.

---

## F2. Reliable Odoo extractor: retries, logging and unit tests

**Why.** `odoo/odoo_client.py` raises on the first error (no retries, no distinction between temporary and permanent failures) and `odoo/odoo_extract.py` only prints to the console. A scheduled extract needs to survive temporary failures and leave a trace. Also, `extract_state.json` is saved at the end of every run, even without `--volume`, so a run that only wrote local files still moves the watermark.

**User story.** As a data engineer, I want the Odoo extract to retry temporary errors and log what it did, so that a nightly run doesn't silently lose CRM changes.

**Scope**
- Retry with exponential backoff for timeouts and HTTP 429/5xx in `odoo_client.py`; fail fast on 401/403 (bad API key).
- Structured logging (JSON lines): model, records read, file written, upload result, duration.
- Save the watermark of each model only after that model's file has been uploaded (and never when `--volume` is not given), so a failed run is retried from the same point.
- Unit tests with a mocked JSON-2 API (for example with `responses`): normalization of many2one, many2many and `false`, pagination, watermark handling, retry behaviour.

**Acceptance criteria**
- A run interrupted after extracting but before uploading re-extracts the same records next time; no changes are lost. A run without `--volume` leaves the watermark unchanged.
- Two 503 responses followed by a success complete the run, and the log shows two retries.
- Test coverage of `odoo/` is at least 80%.

**Touches.** `odoo/odoo_client.py`, `odoo/odoo_extract.py`, new `tests/odoo/`.

**Security notes.** The API key must never appear in logs or exception messages; add a test that checks this.

---

## F3. Detect records deleted in Odoo

**Why.** The extract captures changes through `write_date`, so archived records arrive but records deleted in Odoo do not. Deleted opportunities stay in the lakehouse forever.

**User story.** As a sales manager, I want opportunities deleted in Odoo to disappear from the dashboard, so that pipeline figures match what I see in the CRM.

**Scope**
- A lightweight reconciliation mode in the extractor (`--reconcile`): fetch all current ids per model with `search` (ids only, with `active_test` set to false in the context so archived records are included) and write them as an id snapshot file.
- Pipeline: a `bronze_odoo_ids` table and a change in `silver_crm_opportunities` and `dim_crm_customer` to drop ids missing from the latest snapshot, keeping them in a `deleted_crm_records` audit table.
- Run reconciliation weekly; incremental extracts stay daily.

**Acceptance criteria**
- Deleting an opportunity in Odoo and running `--reconcile` plus the pipeline removes it from `gold_crm_opportunities` and records it in the audit table with the detection date.
- Archived (lost) opportunities are not treated as deleted.
- Reconciliation of 700 opportunities and 150 companies takes under 30 seconds.

**Touches.** `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, README pipeline section.

**Status.** Implemented on `feature/F3-detect-odoo-deletes`. The tables are `bronze_odoo_id_snapshots` (snapshot history), `crm_latest_snapshot` and `gold_crm_deleted_records` (audit), not `bronze_odoo_ids` and `deleted_crm_records`.

---

## F4. Forecast prediction intervals

**Why.** The forecast gives one number per day. Planners need to know the likely range, especially for products with a high backtest error.

**User story.** As a demand planner, I want a low and a high estimate with each forecast, so that I can choose safety stock based on the uncertainty.

**Scope**
- Train two extra models with quantile loss (10th and 90th percentile) in `forecast_lib.py`, reusing the same features.
- Add `forecast_p10` and `forecast_p90` to `gold_demand_forecast`. Separately trained quantile models can cross, so sort the three values per row (or clip p10 and p90 to the point forecast) before writing.
- Backtest metric: interval coverage (share of actual values inside the range), logged to MLflow.
- Dashboard dataset 5 shows the range as a band around the forecast line.

**Acceptance criteria**
- In the backtest, the 10–90 interval covers between 75% and 85% of actual daily units.
- p10 ≤ forecast ≤ p90 for every row.
- The three models are registered as one MLflow model or as three versions with clear names and aliases; the choice is documented.

**Status.** Implemented on `feature/F4-forecast-prediction-intervals`. Three Unity Catalog models (`demand_forecast`, `demand_forecast_p10`, `demand_forecast_p90`), each with alias `champion`; bounds are clipped around the point forecast, not sorted. Local backtest coverage is 79%. Not yet run in a workspace.

**Touches.** `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, Genie instructions.

---

## F5. B2B contracts as known future demand in the forecast

**Why.** Odoo knows about contracts that start next month, but the forecast only learns from past retail sales. A won hotel contract for household products is future demand the model ignores.

**User story.** As a store manager, I want won B2B contracts included in my store's forecast, so that I order enough for new business customers.

**Scope**
- Define how a won contract turns into daily units: monthly value ÷ average price of the contract's category ÷ days in the month, starting on the close date. Document the assumption.
- Opportunity names already carry the category ("…: Dairy monthly supply"), but only as text. Make it structured (for example a category tag) and add a contract start date in the seed script, and bring both in through the extractor.
- New feature `b2b_known_units` per store, category and day in `forecast_lib.py`, and a separate B2B line in `gold_demand_forecast`.
- Backtest comparing the forecast with and without the B2B feature.

**Acceptance criteria**
- The forecast for a store with a contract won in the forecast period is higher than the same forecast without it, by roughly the contract's daily units.
- The backtest error does not get worse for stores without B2B contracts.
- The design decision on how to represent the category in Odoo (tag, product line, or custom field) is recorded, including why a custom module was or wasn't used.

**Touches.** `odoo/seed_odoo_crm.py`, `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, `src/forecast_lib.py`, `src/04_demand_forecast.py`.

**Status.** Implemented on `feature/F5-b2b-known-demand`. Done as an additive data product, not a regressor feature: `gold_b2b_known_units`, and `b2b_units` and `forecast_total` on `gold_demand_forecast`; the retail forecast and its interval are unchanged. Category is a `Cat: <name>` tag, start date the custom field `x_contract_start` (decision record in `docs/decisions/005-crm-category-representation.md`). Not yet run in a workspace.

---

## F6. Inventory, stock cover and stock-out alerts

**Why.** The generator simulates about 1% stock-out days, but there is no inventory data, so the demo can forecast demand but not say what to order.

**User story.** As a replenishment analyst, I want to see each store's stock cover in days against the forecast, so that I can act before products run out.

**Scope**
- Extend the generator with daily closing stock per store and product, consistent with sales: deliveries every few days. Today the roughly 1% stock-out days are only a random zeroing of units (`rng.random(...) < 0.01` in `01_generate_data.py`) and are not recorded, so the generator must keep that mask and derive stock from it. Zero-sales days that come from ordinary Poisson noise are not stock-outs.
- Pipeline: `silver_inventory` and `gold_stock_cover` (stock ÷ forecast daily units over the next 7 days).
- Suggested order quantity: forecast for the lead time plus safety stock from F4's p90, minus stock on hand.
- A Databricks SQL alert when any store–product pair has less than 3 days of cover.

**Acceptance criteria**
- Every day flagged as a stock-out by the generator has zero closing stock and zero units sold, and no day shows negative stock.
- `gold_stock_cover` has one row per store and product for the latest date.
- The alert fires in a test where stock for one product is set low.

**Touches.** `src/01_generate_data.py`, `src/pipeline/retail_pipeline.sql`, new dashboard dataset, README data model.

**Status.** Implemented on `feature/F6-inventory-stock-cover`: `inventory/` CSVs, `silver_inventory`, views `replenishment_params` and `gold_stock_cover` built by the job task `stock_cover`, alert query `src/05b_low_cover_alert.sql`, dashboard dataset 11. Not yet run in a workspace; whether a scheduled SQL alert works on Free Edition is unconfirmed.

---

## F7. Region-based access with Unity Catalog row filters

**Why.** Today anyone with access to the schema sees every region's sales and every B2B account. A real rollout needs regional managers to see only their area.

**User story.** As a regional manager, I want to see only my region's stores and B2B accounts, so that sensitive figures stay within each region.

**Scope**
- Groups per region (for example `retail-region-centro`) plus a `retail-hq` group that sees everything.
- A SQL function used as a row filter on `gold_daily_sales`, `gold_crm_opportunities` and `gold_store_b2b_monthly`, based on group membership.
- Column mask on customer email in `dim_crm_customer` for non-HQ users.
- Verify that the dashboard, the metric view and Genie respect the filters.

**Acceptance criteria**
- A user in the Centro group gets only Centro rows from all three tables, from SQL, the dashboard and Genie.
- HQ users see all regions; users in no group see no rows.
- Filters are defined in a versioned SQL file and applied by the setup, not by hand.

**Touches.** New `src/05_access_control.sql`, README, Genie instructions.

**Security notes.** Test with real non-admin users; admins may bypass filters, so admin access alone does not prove they work.

---

## F8. Dashboard as code, deployed with the bundle

**Why.** The dashboard is built by hand from `03_dashboard_queries.sql`, so every environment can end up slightly different and changes are not reviewed.

**User story.** As a BI developer, I want the dashboard definition in Git and deployed with the bundle, so that dashboard changes go through review like code.

**Scope**
- Build the dashboard once, export its definition (`.lvdash.json`) into `src/dashboards/`.
- Add it as a dashboard resource in `databricks.yml`, with catalog and schema as variables.
- Document the edit loop: change in the UI, export, commit, review, deploy.

**Acceptance criteria**
- `databricks bundle deploy` to a fresh workspace creates the dashboard with all eleven datasets, and it renders after the pipeline and forecast have run.
- Changing a dataset query in the JSON file and redeploying updates the published dashboard.
- CI from F1 validates the bundle including the dashboard.

**Touches.** `databricks.yml`, new `src/dashboards/`, README.

**Status.** Implemented on `feature/F8-dashboard-as-code`: `src/dashboards/retail_sales_demand.lvdash.json` (eleven datasets, three pages), bundle resource `retail_dashboard` with variable `warehouse_id`, `tests/test_dashboard_definition.py`. `databricks bundle validate` passes. The dashboard was not deployed to a workspace yet. The forecast band (`units_low`, `units_high`) is not drawn: the standard line widget has no band.

---

## F9. Forecast review and approval app (Databricks App + Lakebase)

**Why.** Planners often know things the model doesn't, like a local event or a store renovation. There is no way to adjust the forecast or record who approved what.

**User story.** As a demand planner, I want to review next week's forecast for my stores, adjust it with a reason, and approve it, so that orders are based on an agreed number with an audit trail.

**Scope**
- Databricks App (for example Streamlit or Dash) showing forecast and interval per store and category (from F4).
- Adjustments and approvals stored in Lakebase (Postgres): who, when, original value, new value, reason.
- Lakebase table synced back to the lakehouse as `gold_forecast_approved`.
- App permissions through Unity Catalog and the app's own sign-in.

**Acceptance criteria**
- A planner can adjust a store–category–week value, add a reason, and approve; the change appears in `gold_forecast_approved` after sync.
- Every change is recorded with user and timestamp, and approved weeks can no longer be edited.
- The app loads one store's forecast in under 2 seconds.

**Touches.** New `apps/forecast_review/`, `databricks.yml` (app and database resources), README.

**Security notes.** Validate all input server-side; use parameterized queries to Lakebase; no service credentials in the app code.

---

## F10. Customer health score written back to Odoo

**Why.** Insight flows only one way: from Odoo into Databricks. Sales teams work in Odoo and would benefit from seeing a lakehouse-computed signal there.

**User story.** As a B2B salesperson, I want each customer's health score visible in Odoo, so that I can prioritize accounts at risk without opening another tool.

**Scope**
- Score per business customer in a new gold table: won value in the last 90 days, open pipeline, win rate trend and days since the last won deal. Start with a transparent rule-based score; a model is out of scope.
- Write-back job using the JSON-2 API: update a contact tag (`Health: high`, `medium`, `low`) on each company. Stick to standard Odoo fields so no custom module is needed.
- Only changed scores are written; each run logs updated, unchanged and failed records.

**Acceptance criteria**
- After the job runs, every company with opportunities has exactly one health tag in Odoo, matching the gold table.
- A second run with no data changes makes no write calls.
- The write-back uses a dedicated Odoo user and API key with only the rights it needs.

**Touches.** New `odoo/odoo_writeback.py`, `src/pipeline/crm_pipeline.sql` (score table), `databricks.yml` (job task), README.

**Security notes.** Writes go to a production-like system: add a `--dry-run` flag, and test against a separate Odoo database first.
