# retailForecast: feature plan

Seventeen features for the retailForecast demo plus two optional extensions, split into two tracks. Each feature is sized to go through a full SDLC cycle on its own: requirements, design, task breakdown, implementation, tests, security review, documentation and pull request review. They build on the current code (see the [README](../README.md)) and are ordered so that early features make later ones easier to build and test.

How the work is organised (branches, reviews, gates) is in [workflow.md](workflow.md). The intent is a learning lab: a new team member clones `main` on their first day and walks the features as a tutorial. Track A (F1–F10) is the Databricks-native retail demo; it stays as it is after `F10` ships. Track B (F11–F17) overlays the same stack the client uses in production — canonical events on Confluent Cloud, Spring Boot adapters, and a local observability stack that mirrors Datadog + PagerDuty — on top of Track A, so the same engineer sees how Databricks slots into an architecture they already recognise, with each feature carrying a visible local demo in the style of F9. Track B extensions (F13b, F14b) are deliberately scoped as opt-in work for engineers who finish the tutorial and want to see the full-stack observability or close the ML-over-Kafka loop.

## Summary

### Track A — Databricks-native retail demo (shipped)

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

### Platform fallback (added after the F7 gate failed on Free Edition)

| # | Feature | Area | Size | Depends on |
| --- | --- | --- | --- | --- |
| F7b | Open access mode: deploy F7–F10 on a workspace with no account groups | Platform | S | F7 |

### Track B — Client-stack integration (implemented; workspace and cloud steps pending, see each `specs/<nnn>-<slug>/gates.md`)

| # | Feature | Area | Size | Depends on |
| --- | --- | --- | --- | --- |
| F11 | Canonical event SPI + Spring Boot POS adapter publishing to Kafka (core) | Streaming + Adapter | M | F1 |
| F12 | Spark Structured Streaming ingest from Kafka to bronze Delta | Streaming | M | F11 |
| F13 | Observability core: Prometheus + Grafana + Alertmanager + one alert | Observability | M | F11, F12 |
| F14 | Model Serving endpoint + Feature Store online publishing (Lakebase) | ML Serving | L | F4, F9 |
| F15 | Vector Search + "ask the catalog" mini-app | Discovery | M | F1, F7 |
| F16 | AI Functions on CRM notes — sentiment + weekly digest in dashboard | AI | S | F7, F8, F10 |
| F17 | Unity Catalog lineage walkthrough | Governance | S | F11, F12 |

### Track B extensions (optional, after the tutorial)

| # | Feature | Area | Size | Depends on |
| --- | --- | --- | --- | --- |
| F13b | Observability extensions: Loki (logs) + Tempo (traces) + Datadog sink | Observability | M | F13 |
| F14b | Spring Boot forecast-client + enriched event `retail.sales.forecast.v1` + Streamlit demo | ML Serving | M | F11, F14 |
| F21 | Kafka onboarding lab: guide, monitoring, troubleshooting drills, dead-letter queue, runbooks | Streaming + Operations | M | F11, F12, F13 |

Size: S = up to 2 days, M = 3 to 5 days, L = 1 to 2 weeks, for one developer.

**Free Edition check.** The README runs on Databricks Free Edition. Before starting F1 (workspace token), F7 (row filters and column masks), F9 (Databricks Apps and Lakebase), F6 (SQL alerts), F11 (Confluent Cloud, which requires a payment method; SASL outbound; private Kafka is out of reach), F12 (Structured Streaming on serverless + Schema Registry client jars), F14 (Model Serving free-tier quota + online Feature Store publishing into the one Lakebase project Free Edition allows, shared with F9; the documentation says online stores do not support scale-to-zero, which Free Edition Lakebase compute uses), F15 (Vector Search availability), F16 (AI Functions quota) and F17 (UC lineage visibility on Free Edition), confirm in the PRD that the feature is available there. If not, state that it needs a full workspace or name the fallback.

**Entitlement smoke test as T001 of every Track B PRD.** Each Track B feature's `tasks.md` MUST start with a Free Edition entitlement smoke test as its first task, run before any code. Each smoke test has a measurable pass criterion, not a vague "worked":

- **F11**: create a scratch Confluent Cloud topic `retail.smoke`, publish 10 Avro records via the client the adapter will use, consume all 10 back via `kafka-console-consumer`, register and then reject a breaking schema version. Pass: 10 records consumed in order AND the breaking change is rejected by the Registry with an explicit compatibility error.
- **F12** (amended by F12 planning, 2026-12-22): local part, on the F11 Docker stack: decode a record written with the Registry serializer, using the real Registry client, into a local scratch Delta table `_smoke_stream`. Pass: the row has the expected field names and types, the checkpoint directory holds a committed offset and a second run adds no row. Workspace part: (a) a scratch continuous pipeline stays running 2 minutes; (a-network), recorded apart from (a), serverless compute reaches the Confluent hosts (if only this fails there is no fallback and only the local path ships); (b) the triggered and the continuous pipeline can both exist and be started separately. The cloud run and the job-identity write check are deferred (NOT RUN).
- **F13**: purely local. Pass: Prometheus scrapes the adapter's `/actuator/prometheus` at least twice within 30 s with a non-empty counter delta; Alertmanager routes a test alert to the mock receiver and the receiver logs the payload; interval and threshold values are named in `observability/local/README.md`.
- **F14**: create a scratch offline feature table whose primary key is `(k, d)`, both strings, with **no** timeseries designation, insert two rows with different `d`, publish it into the shared Lakebase project, log a pyfunc with `FeatureLookup(lookup_key=['k', 'd'])` that returns the looked-up row, create a serving endpoint and invoke it once per row and once with a `d` that has no row. Pass: the online lookup by each key returns exactly the requested row, the missing key yields an error and no row, and a cold call answers within 10 s. This exercises the full FeatureLookup→endpoint path the real F14 uses. It is a workspace item: without a workspace it is recorded **NOT RUN** in `gates.md`. The same smoke test also checks gates S1, S2, S3, S6 and S7 (`specs/014-model-serving-feature-store/research.md` R11).
- **F15**: provision a scratch Vector Search endpoint and index two documents, then run one ANN query with a known top-k. Pass: top-1 result matches the expected document id AND F7 row-filter propagation is verified by a second query as a non-admin test user.
- **F16**: invoke `ai_classify` on one row and `ai_summarize` on three rows against the workspace's AI Functions quota. Pass: both calls succeed; invocation counts and any quota headers are recorded in `gates.md`.
- **F17**: query `system.access.table_lineage` for `gold_daily_sales` and assert at least one upstream edge and at least one downstream edge exist. Pass: the query returns rows with direction and edge type; if the `system` schema is unavailable, pass is the Catalog Explorer UI screenshot showing the same two edges.

If a smoke test fails, the PRD records the finding in that feature's `gates.md` (same pattern F7 used on 2026-12-22) and the fallback path becomes the committed primary.

**Response-shape check on the first real run.** Any feature that reads the answer of a platform call (an `ai_query` struct, a Model Serving response, a Vector Search result, a Kafka or Registry client object) must, in its first workspace or live run, print or assert the real shape of that answer before relying on it. A test that replaces the call with a stand-in proves the rules around it, not the field names. F16 shows it: `ai_query(..., failOnError => false)` returns `result` and `errorMessage`, the code read `response`, every call failed on the first run, and no test could have noticed because the stand-in model skipped that read. The fix moved the read into a function with its own test, and the check is the first thing to do in a gate that touches a platform answer.

**Required accounts for the tutorial.** A new engineer running Track B needs a Databricks Free Edition account (already documented). A Confluent Cloud account is optional for F11, which runs on the local Docker stack; Confluent requires a payment method, its trial ends after 30 days (the organization is then suspended unless a payment method is on file) and "first eCKU free" is unconfirmed. The README lists both and links the signup flow. Datadog is optional: F13 uses a committed local Prometheus + Grafana stack as the primary path because the Datadog free tier (5 hosts, 1-day retention, no logs, APM mostly paid) is too narrow to teach observability well; the Datadog path is kept as an opt-in alternative for whoever already has a paid plan.

**Track B pattern.** Every Track B feature keeps a committed local-runnable demo in the F9 style: either a Streamlit app under `apps/`, a `curl` recipe in the README, or a `docker compose up` + console recipe. A new team member finishes each feature by opening a URL or running a command and seeing the thing move. Features that touch external services define both the primary path and a committed fallback (Docker Kafka single-node is the Confluent Cloud fallback; the Prometheus + Grafana stack is the primary for F13), so the tutorial works offline when the account is not yet provisioned.

## How to run each feature through the SDLC

1. **Requirements:** turn the feature below into a short PRD: problem, users, scope, out of scope, acceptance criteria.
2. **Design and scoping:** list the files and tables it touches, data contracts, risks and open questions.
3. **Task breakdown:** split into tasks of one day or less, each with its own tests.
4. **Implementation:** one branch per feature (`feature/F<n>-<short-name>`), small commits.
5. **Testing:** unit tests for Python logic, SQL checks against the pipeline tables, and the acceptance criteria below as the definition of done.
6. **Security review:** secrets, permissions and new dependencies (see the security notes per feature).
7. **Documentation:** update the README sections the feature changes, and `genie/genie_space_setup.md` when tables change.
8. **Pull request and review:** link the PRD, show test results, and get a human review before merging. Features are merged into `dbianco`; `main` only receives changes to the SDLC bot and to the plan and onboarding documents (see [workflow.md](workflow.md)).
9. **Tie hand-kept text to the code.** Text that is pasted by hand into a service, or a field nobody updates, drifts. When a feature adds one, add a test that checks it against the code. Two exist: `tests/test_genie_instructions.py` (the Genie instructions in `genie/instructions.txt` name only tables that exist, state the values the SQL really produces, and the guide keeps no second copy) and `tests/test_spec_status.py` (the `Status` of each spec follows its open tasks and its `NOT RUN` gates). Both were checked by breaking them on purpose.

---

## Lessons from the first workspace deploy (2026-12-24)

The first deploy of the whole bundle on Free Edition (`databricks bundle deploy -t open`, then `bundle run retail_daily`, CLI 1.32) found these. Read them before your first deploy. Each one is checked on that workspace, in open mode.

- **No account groups on Free Edition.** `is_account_group_member` only sees account-level groups, so the F7 functions cannot work there. Deploy with `-t open` (F7b). It is a target and not two `--var` flags because the dashboard readers are a complex variable and this CLI refuses to set one from the command line.
- **A task can run after an excluded branch.** `run_if: AT_LEAST_ONE_SUCCESS` on a task that depends on both branches of a condition works; the excluded one shows as `EXCLUDED`.
- **Row filters and masks are accepted on pipeline tables.** The open functions are permissive, so this proves the syntax and not the filtering.
- **Auto Loader does not read a file again.** If you change a committed sample file that keeps its name, the volume holds the new file and the bronze table keeps the old rows. Run a full refresh of that one streaming table. This CLI has no flag for it; send `{"full_refresh_selection": ["<table>"]}` to `databricks pipelines start-update --json`, then run a normal update so the materialized views downstream recompute. Check the data afterwards, not only that the column exists.
- **`ai_query` answer fields.** With `failOnError => false` the struct has `result` and `errorMessage`. Both `system.ai.meta-llama-3-3-70b-instruct` and the endpoint `databricks-meta-llama-3-3-70b-instruct` answer.
- **Genie warns by tokens.** The warning counts the instructions and the metadata of every table in the space, and the documented 100-instruction cap counts the whole general-instructions block as one. The text is tracked in `genie/instructions.txt`; keep it short.
- **CI `bundle-validate`.** It runs in the environment `databricks-validate`, so every run waits for the owner's approval, and it failed from F1 (2026-12-17) to 2026-12-23 because the token lacked the `sql` scope to resolve the warehouse by name (HTTP 403). Wall time of a run is the approval wait plus about three minutes of work.

Gates that still need a second workspace user or a workspace with account groups stay `NOT RUN` in each spec's `gates.md`.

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

---

## F7b. Open access mode (workspaces without account groups)

**Status.** Merged, and deployed once on Free Edition on 2026-12-24 with `databricks bundle deploy -t open` (CLI 1.32): gates O1 to O4 PASS (deploy, `retail_daily` end to end with one branch of each pair excluded, the pipeline accepts `WITH ROW FILTER` and `MASK`, `gold_customer_health` 148 rows and `gold_demand_forecast` 13 440 rows). O5 (a non-owner reads rows) and O6 (switch back to `enforced`) are still NOT RUN. The open functions are permissive, so G7 shows the syntax is accepted, not that rows are filtered. Details: `specs/016-open-access-mode/gates.md` on `dbianco`.

**Why.** `is_account_group_member` only sees account-level groups and Free Edition cannot create them, so gate G1 fails there (`specs/008-region-row-filters/gates.md`, 2026-12-22). Deploying the bundle as it is would stop `retail_daily` at the `access_functions` assertion, and even without the assertion every row filter would answer false and the tables would come out empty. As a result F7, F9 and F10 (and anything after `apply_access`, such as F14's feature table) are merged but cannot be deployed on the only workspace we have.

**Behaviour.**
- A bundle variable `access_mode` with the values `enforced` (the default, today's behaviour, unchanged) and `open`.
- In `open` mode `access_functions` creates the same three functions with the same names and signatures (`retail_can_see_region`, `retail_can_see_any_region`, `retail_mask_email`) but permissive bodies: both visibility functions return true and the mask returns the value unchanged. It skips the `retail-hq` membership assertion. The pipeline SQL, the `WITH ROW FILTER` and `MASK` clauses and every table definition stay exactly as they are, so nothing in the pipeline forks.
- In `open` mode `apply_access` (`05c`) grants `SELECT` object by object to `account users` only, skips the grants to the seven `retail-*` groups, and keeps the data completeness checks that do not depend on groups.
- `README` and `CLAUDE.md` say in plain words that `open` mode has **no regional access control** and is for demos and tutorials only; every table is readable by every workspace user.
- A deploy in `open` mode can later be switched to `enforced` on a workspace that has the groups, with no data change.

**Out of scope.** Creating or emulating groups; any change to `enforced` mode; making F9's app enforce regions without groups (it reads with the user's token, so with permissive functions it simply shows every store).

**Open questions for the plan.** How F14's `check_deploy_identity` (the deploying identity must be in `retail-hq`) and F9's `retail-hq` rule behave in `open` mode; whether `WITH ROW FILTER` on pipeline materialized views is accepted on Free Edition at all (gate G7 of F7, never run).

**Gate.** Deploy in `open` mode on the Free Edition workspace, run `retail_daily` to the end, and record in the README: `gold_customer_health` exists and has rows, `gold_demand_forecast` still has its 13 440 rows, and one query as a non-owner returns rows. Anything the workspace refuses (G7) is recorded as a failure with its evidence, not worked around.

## F11. Canonical event SPI + Spring Boot POS adapter publishing to Kafka

**Why.** The client's architecture has one Spring Boot adapter per external system in AKS, publishing canonical events on Confluent Kafka topics (the "SPI"). The Odoo extract and the CSV generator do not teach that pattern. A first adapter — the point-of-sale — closes the gap.

**User story.** As an onboarding engineer, I run one command, see the Spring Boot POS adapter publish synthetic sales line events on a Kafka topic I can read with `kafka-console-consumer`, and later see the same events land in Databricks.

**Scope**
- New `adapters/pos-adapter/` Spring Boot 3.x Gradle project under `src/main/java/com/retailforecast/pos/`.
- Canonical event contracts under `contracts/events/`: `retail.sales.line.v1.avsc` (Avro), plus a JSON Schema copy for non-Java consumers. One source of truth; schema registry owns compatibility. Compatibility policy is `BACKWARD`; CI blocks a breaking change. The registry is project-owned (one Confluent Cloud Schema Registry).
- The adapter does NOT re-implement the pandas/numpy generator in Java. It reads the committed `data/sales/*.csv` and explodes each daily row into basket-line events in a single **backfill mode** (replay a date range as fast as the broker accepts), grouped into synthetic baskets with a deterministic within-day ordering keyed by `(store_id, product_id, sale_date)`. Bytes are reproducible across languages; the seed stays in Python. Event grain is one row per basket line (`store_id, product_id, basket_id, qty, unit_price, event_ts`), keyed on `basket_id` as the partition key. A "live tick" mode that stretches one business day across wall-clock seconds is deliberately **deferred** to a follow-up feature; the backfill alone is enough to drive F12 and F13.
- Destinations: the committed primary path is a local single-node Confluent Platform via `docker-compose.kafka.yml` (coordinator decision, 2026-12-22). **Confluent Cloud** (Basic cluster, SASL/PLAIN over TLS, API key and secret from `.env`) is switched on by configuration. It is not unconditionally free: a payment method is required, the trial ends after 30 days and "first eCKU free" is unconfirmed. The cloud smoke test is still to be run.
- Structured JSON logs; graceful SIGTERM; `ADAPTER_SEED`, `ADAPTER_RATE_EVENTS_PER_SEC`, `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_TOPIC_SALES` env config.
- CI runs the adapter's **JVM unit tests only**. The Avro/Registry/Kafka integration is verified by a committed manual recipe against local `docker-compose.kafka.yml` (console-consumer check), kept deliberately out of CI to avoid the Testcontainers + broker image maintenance surface.

**Acceptance criteria**
- `docker compose -f docker-compose.kafka.yml up -d` + `./gradlew :pos-adapter:bootRun` publishes events; `kafka-console-consumer --topic retail.sales.line.v1` prints them.
- Schema Registry rejects a breaking schema change; a backward-compatible one passes. Both checks are documented as a manual recipe against Confluent Cloud Schema Registry **or** the local Docker Confluent Platform's registry.
- A new engineer with only Docker and a JDK installed reaches events flowing in under 30 minutes following `adapters/pos-adapter/README.md` (first-time Gradle fetch + Docker image pull dominate; subsequent runs are under 2 min).

**Touches.** New `adapters/pos-adapter/` (Gradle project), `contracts/events/`, `docker-compose.kafka.yml`, `.github/workflows/ci.yml` (JVM unit tests only), `README.md` ("Running the stack locally"). No change to existing Databricks code.

**Security notes.** Confluent Cloud API key + secret live in `.env` only (never committed); `.env.example` lists the names. In CI the integration test uses Testcontainers without external credentials. The adapter principal has topic-write only.

---

## F12. Spark Structured Streaming ingest from Kafka to bronze Delta

**Why.** Closes the loop: once F11 publishes events, Databricks consumes them continuously into a bronze table and checks them against the daily batch. Gold tables are not fed from the stream. New engineers see a streaming pipeline running.

**User story.** As an engineer, after F11 is running I see a stream ingest tailing the Kafka topic into `bronze_sales_stream`; its lag and a reconciliation view against the batch `silver_sales` for the same day stay within tolerance.

**Scope**
- Two code paths that share the decoding module (Confluent Schema Registry client) and produce the same columns:
  - **Local (accepted path):** `src/01b_stream_ingest.py`, PySpark Structured Streaming with `processingTime='30 seconds'`, reading the F11 Docker Kafka into `./tmp/stream/bronze_sales_stream/` with its checkpoint under `./tmp/stream/checkpoints/sales_stream/`; started with `make f12-local`. An `availableNow` catch-up variant is a comment only.
  - **Workspace (ships NOT RUN):** a standalone Lakeflow pipeline `retail_stream_pipeline`, continuous, serverless, only ingesting `bronze_sales_stream` from Confluent Cloud over SASL. `processingTime` is not used: serverless notebooks and jobs reject it.
- The workspace resources are in their own bundle, `stream/databricks.yml`. The main bundle, `retail_pipeline` (triggered) and `retail_daily` do not change.
- **Free Edition:** one active pipeline per pipeline type. Before each `retail_daily` run, stop the stream (`databricks pipelines stop`, `make f12-stop-stream`); start it again afterwards (`make f12-start-stream`). Outbound access to Confluent Cloud from Free Edition is not verified.
- Fallback, built only if the continuous-pipeline smoke test fails: a continuous job looping `availableNow`, with a checkpoint under `/Volumes/<catalog>/<schema>/checkpoints/sales_stream/`.
- The topic uses `message.timestamp.type=LogAppendTime`, so the broker receive time and the lag are real.
- Reconciliation view `v_sales_batch_vs_stream` (per day, store and product, region-filtered), created and granted by `src/01c_stream_reconciliation.sql`, run on demand and not by the daily job.
- Records that cannot be decoded are kept in `bronze_sales_stream` with the reason and the raw bytes.
- Lag of both paths is one JSON object (`make f12-lag`): age of the newest processed record and records waiting.
- F4 forecast feature unchanged: the stream is additive, batch stays the system of record.

**Acceptance criteria**
- After a 30-second adapter run, `bronze_sales_stream` has the events, end-to-end lag under 60 seconds (accepted on the local path; the workspace measurement is NOT RUN).
- The reconciliation reports zero bad rows for a replayed day (accepted on local output with the view's SQL; the workspace view is NOT RUN).
- **Avro/Registry boundary** is exercised by a committed local integration test: against the Docker Kafka of F11, publish an Avro record using the Confluent Schema Registry serializer, then read it in a PySpark Structured Streaming job (local Spark session) and assert the Delta row shape. DuckDB-only shape tests do NOT satisfy this acceptance — the real Avro codec must run.

**Touches.** New `src/01b_stream_ingest.py`, `src/pipeline/retail_stream_pipeline.py`, `src/stream_*.py`, `src/01c_stream_reconciliation.sql`, `stream/databricks.yml`, `docker-compose.kafka.yml` (timestamp type), `Makefile`, `tests/test_stream_ingest_sql.py` (DuckDB), `tests/test_stream_ingest_avro.py` (local PySpark + Docker Kafka + Registry integration), README.

**Security notes.** Cloud credentials come from Databricks secrets (locally `.env`), never from source or configuration values. `retail_stream_pipeline` runs as its own service principal: `USE CATALOG`, `USE SCHEMA`, create and append to `bronze_sales_stream`, and read its secret scope. Write access to the checkpoint volume only if the fallback is used.

---

## F13. Observability core: Prometheus + Grafana + Alertmanager + one alert

**Why.** The client's observability pillar is Datadog + PagerDuty, but the Datadog free tier (5 hosts, 1-day retention, no logs, APM mostly paid) is too narrow to teach observability properly, and shipping the full local-stack mirror (logs via Loki, traces via Tempo, custom exporters, opt-in Datadog sink) in one PR is a known scope-sprawl hazard. F13 ships the **core** only — one metric path, one dashboard, one alert — so a tutorial engineer gets observability working on day one. Logs, traces and the Datadog mirror live in **F13b** (optional, after the tutorial).

**User story.** As an on-call engineer, I run `docker compose -f observability/local/compose.yml up -d` and open Grafana on `http://localhost:3000` to see the F11 adapter publish rate and the F12 streaming lag. Stopping the F12 consumer fires the "stream lag over 5 minutes" alert through Alertmanager, received by a committed mock webhook receiver.

**Scope**
- `observability/local/` with `compose.yml` running **Prometheus + Grafana + Alertmanager + a mock webhook receiver only**. Loki, Tempo and Datadog are explicitly out of scope and tracked as F13b.
- Spring Boot adapter exposes `/actuator/prometheus` via Micrometer; a committed `prometheus.yml` scrapes it directly (no Pushgateway).
- One committed Grafana dashboard JSON `observability/local/dashboards/retail-core.json` with two panels: adapter publish rate (counter per minute) and **consumer offset age**, `now()` minus the broker timestamp of the newest record F12 has stored (`newest_record_age_seconds` of F12's lag object). It grows while the consumer is stopped, so a finite F11 backfill is enough to drive it. It also grows when nothing is published; `records_waiting` tells the two apart.
- A small Python sidecar under `observability/local/exporters/` gets offset age and records waiting from F12's lag function (`src/stream_lag_lib.py`; not the consumer group API, because Spark does not commit offsets there) and the reconciliation health signal from `v_stream_reconciliation_health` (a chain-wide aggregate of the F12 comparison, without store, product or region) through the SQL warehouse (secondary signal; locally it is absent without a workspace), and exposes `/metrics` for Prometheus.
- One alert rule `retail_stream_lag_exceeds_5m` in Alertmanager fires when consumer offset age exceeds 300 s, routed to the mock webhook receiver. The reconciliation delta is **not** the alert source, only a cross-check panel.

**Acceptance criteria**
- `docker compose -f observability/local/compose.yml up -d` + a short F11 backfill run shows the two panels in Grafana populated with live data.
- Stopping the F12 consumer for 6 minutes while there are at least some unread events on the topic grows offset age past 300 s and fires the alert within one scrape cycle; the mock webhook receiver logs the incident. The stimulus is the **consumer**, not the producer: locally `pkill -f src/01b_stream_ingest.py`, in the workspace `databricks pipelines stop` on `retail_stream_pipeline`.
- The recipe is a Makefile target `make f13-alert-demo` with two code paths: **local** stops the local PySpark run with `pkill -f src/01b_stream_ingest.py` (or Ctrl+C for a foreground run); **workspace** runs `databricks pipelines stop` (`make f12-stop-stream`). After 6 minutes, each restarts its side.
- The whole F13 stack comes up on a laptop with only Docker and a `.env` containing the Databricks warehouse credentials for the sidecar.

**Touches.** New `observability/local/` (compose, prometheus/alertmanager/grafana configs, dashboard JSON, mock receiver, sidecar exporter), `adapters/pos-adapter/build.gradle` (Micrometer Prometheus registry), `Makefile`, README.

**Security notes.** Mock-webhook credentials live in `.env`; `.env.example` documents them. The local stack binds to `127.0.0.1` by default. The sidecar exporter uses the OAuth credentials of a dedicated service principal, `retail-stream-observer`, in no retail group, with read access to `v_stream_reconciliation_health` and `v_sales_stream_status` only (no personal token).

---

## F14. Model Serving endpoint + Feature Store online publishing (Lakebase)

**Why.** Model Serving + Feature Store is the production shape of serving a demand model: the request carries only an id triplet, the endpoint reads precomputed features from an online store, the pyfunc scores. It teaches two visible Databricks features in one go — Model Serving and Feature Store with Lakebase online publishing — and avoids the "caller must supply 28 lagged columns" anti-pattern. The Spring Boot adapter integration and the `.forecast.v1` enriched event are deliberately split into **F14b** so F14 stays L-sized and focused on the Databricks side.

**User story.** As an engineer, I POST `{store_id, product_id, sale_date}` to the serving endpoint and get back `{forecast_units, p10, p90}`. Behind the endpoint, a pyfunc looks up the features of that store, product and date in a Lakebase-backed online feature table and scores the F4 champion. A `curl` recipe in the README lets me exercise it from my laptop.

**Scope**
- **T001 smoke test (first task)**: on Free Edition with a named CLI profile chosen by the user (never `DEFAULT`), run the F14 entry of the Track B smoke-test list, then drop the scratch objects. It must show that an online lookup by `(store_id, product_id, feature_date)` returns exactly the requested row. If it fails, record in `gates.md` and either (a) restrict F14 to offline-only Feature Spec + request-side features (needs the user's approval, because the caller would send the features), or (b) stop and mark F14 as "needs full workspace", same pattern F7 used. If no workspace is available it is **NOT RUN**, see "Workspace steps" below.
- New feature table `${var.catalog}.${var.schema}.pos_forecast_features` in Unity Catalog: one row per `(store_id, product_id, feature_date)`, where `feature_date` is the date the F4 features were assembled for, stored as a `YYYY-MM-DD` string. Columns include every feature F4 uses, already computed for that date, so the online lookup returns one row and the pyfunc does no further date arithmetic.
- `src/08_build_feature_table.py` rebuilds the table after every `demand_forecast` run with 56 `feature_date` rows per `(store, product)`: the last 28 days with sales (backtest) and the 28 days after them (forecast horizon). A scoring request with `sale_date` outside that window returns a documented "feature date out of horizon" error (not a silent fallback).
- Databricks Feature Store online publishing into **one Lakebase project shared with F9**, because Free Edition allows one per account. F14 does not create a project: the shared one is a documented prerequisite (F9's resources are not in `databricks.yml` yet). F14 publishes into its own schema (`feature_store`) with its own publishing service principal and Postgres role. Daily sync lags the offline table by one pipeline run.
- The feature table has `primary_keys=['store_id', 'product_id', 'feature_date']` and **no timeseries designation**: the lookup is an exact match. Online serving of a timeseries table returns only the latest row per key and ignores `lookback_window`, so a point-in-time lookup cannot select the row of a requested date.
- Register the F4 champion with its feature lookup (Feature Spec): input schema is `{store_id, product_id, sale_date}`, `sale_date` a `YYYY-MM-DD` string, features bound to `pos_forecast_features` via `FeatureLookup(table_name='...pos_forecast_features', lookup_key=['store_id', 'product_id', 'sale_date'])`, where `sale_date` matches the `feature_date` key. A request with no matching row gets the out-of-horizon error; the pyfunc must check this itself and not score empty features.
- **Training/scoring alignment**: the table is built by the same feature code as F4 training (`src/forecast_lib.py`), so the pyfunc that wraps the champion scores the looked-up row without further date arithmetic. The MLflow model signature declares the request and response fields only (the feature client injects the looked-up columns after the signature is evaluated), so the pyfunc fails fast on schema drift through a predict-time check of every feature name, not through the signature.
- MLflow pyfunc wrapper is a thin adapter: parse the request, take the row the feature lookup returns, score the F4 champion, return `{forecast_units, p10, p90}`. The request-to-lookup mapping is explicit in `src/08b_publish_online_features.py` and documented in the README.
- Serving endpoint `retail-demand-forecast` on the pyfunc with feature lookup, autoscaling to zero so Free Edition quota survives.
- **Workspace steps**: every step that needs a workspace and was not run is listed in the Unverified section of `specs/014-model-serving-feature-store/gates.md` and its task is ticked `[X] NOT RUN`. No step uses the `DEFAULT` Databricks profile.
- **Risk, shared project**: deleting or reconfiguring the Lakebase project affects both F9 and F14, and F9's planned bundle declares that project itself, so whichever is deployed second must adopt the existing one.
- A feature-freshness view compares online feature `feature_date` with the latest offline `sale_date` and reports the sync lag.
- README section "Scoring the forecast from outside Databricks" with a `curl` recipe and a note on the feature-freshness SLA.
- Spring Boot adapter integration, the enriched event `retail.sales.forecast.v1`, the `forecast-client` cache and any Streamlit demo UI are **out of scope** — they are F14b.

**Acceptance criteria**
- Smoke test T001 passes, or the `gates.md` fallback is applied, or it is recorded NOT RUN; the criteria below that need a workspace are then NOT RUN too.
- `curl -X POST .../serving-endpoints/retail-demand-forecast/invocations ...` returns a valid prediction given only the id triplet; the server did the feature lookup.
- Warm latency under 2 s; cold scale-from-zero under 10 s.
- The feature-freshness view reports a sync lag under one pipeline run.

**Touches.** New `src/08_build_feature_table.py`, `src/08b_publish_online_features.py`, `databricks.yml` (two tasks; no feature table or endpoint bundle resources and no Lakebase project), a `serving/` bundle with the publish and refresh jobs (`specs/014-model-serving-feature-store/contracts/deployment.md`), README.

**Security notes.** The endpoint accepts only token-authenticated callers; token for local calls lives in `.env`. The scoring service principal has invoke-only on the endpoint and read-only on the feature table. Publishing uses a separate service principal and Postgres role, limited to the `feature_store` schema of the shared Lakebase project, with no rights on F9's objects. No PII in the request or response.

---

## F15. Vector Search + "ask the catalog" mini-app

**Why.** Vector Search is a visible Databricks feature that teaches semantic retrieval — a pattern engineers meet in every current product. A small catalog search lets a new engineer see RAG without a model-training step.

**User story.** As a user in the demo, I type "productos para desayuno con alto margen en Centro" and see the top matching products ranked by semantic similarity to the query.

**Scope**
- Enable a Vector Search endpoint in the workspace; create `dim_product_catalog_index` embedding `product_name || ' ' || category || ' ' || COALESCE(description, '')`.
- New notebook `src/07_catalog_vector_index.py` builds the table `dim_product_catalog` from `workspace.retail_demo.dim_product` and creates and syncs the index from it. It is **run by hand** (widget `mode`): no job task, so `retail_daily` never depends on the service.
- New Streamlit app `apps/catalog_search/` with a search box, a results grid (product, category, score) and a "why?" expander showing the matched fields.
- If the Vector Search free-tier quota or endpoint provisioning fails, F15 ships an **embedding-only exercise** instead of a Vector Search equivalent: `ai_query` plus an embedding model generates vectors into a new table `dim_product_embedding` beside the dimension (`dim_product` is a pipeline materialized view, so it cannot take a column), and the Streamlit app does retrieval **in-memory** on a hundred-row set with cosine similarity. This is clearly labelled "a lesson about embeddings, not a Vector Search replacement" — managed index sync, ANN retrieval, filtering, serving endpoint and ACL propagation are all absent from the fallback, and the README says so. Vector Search semantics are kept for a later retry when a full workspace is available.

**Acceptance criteria**
- Search returns the top 10 products ranked by similarity; sub-second after index warm-up.
- The local Streamlit UI runs with the F9-style env setup against the workspace, and also in an **offline demo mode** (hashing embedder over the sample products, labelled as such, never the answer to a gate).
- DuckDB tests validate the SQL that picks the embedded columns (the embedding itself is tested in a smoke on the workspace).

**Touches.** New `apps/catalog_search/`, `src/07_catalog_vector_index.py`, `src/07_catalog_documents.sql`, `src/catalog_search_lib.py`, `scripts/f15_smoke_test.py`, `src/05c_apply_access.sql` (the two new tables), tests, README. `databricks.yml` is **not** changed: the endpoint and index are created by the notebook, because no principal-free bundle declaration is known to work on Free Edition and a quota failure must not break the deploy of everything else (F15 planning, 2026-12-23).

**Security notes.** The index is assumed to honour F7 row filters for the dimensional read (unverified until gate V4 has run as a non-admin user; the catalog tables themselves are chain-wide); no per-user secret. The Streamlit app runs as the viewer, same pattern as F9. Note: F7 row-filter propagation through a Vector Search ANN query must be verified by an end-to-end test as a non-admin user (not just as the owner), because index-side ACL semantics can silently differ from table-side row filters.

---

## F16. AI Functions on CRM notes — sentiment + weekly digest in dashboard

**As built (differs from the text below).** The entry below is the original intent; the implemented feature (`specs/017-ai-functions-crm-notes/` on `dbianco`) departs from it in three ways:
- It calls **`ai_query`** with a fixed model (`system.ai.meta-llama-3-3-70b-instruct`), `temperature` 0 and its own prompts, not `ai_classify` and `ai_summarize`. Those ready-made functions let the caller set no model, temperature or prompt, so a `model_pin` would only have been a label written by hand. The pin is computed from the settings.
- The caches and the two views are created by **notebooks** (`src/09_crm_ai_*`), not inside the pipeline files; the fill is the job task `crm_ai`.
- CRM opportunities had **no description** in the extract or the sample data. The extract and the committed sample data now carry it (about 85 % of the opportunities have a text), and the pipeline exposes it as `description_text` in silver only.

First run in a workspace (2026-12-24, open mode): 599 opportunities labelled with 30 calls and 0 failures, and six weekly digests. Known limit: the digest names at most five customers per region and the count the model writes in its message can be wrong; for a count use `gold_customer_health`.

**Why.** AI Functions (`ai_classify`, `ai_summarize`, `ai_gen`) teach lightweight AI-on-SQL in the same place engineers already see the dashboard. Cheap, visible, and reuses tables F8 and F10 already produce.

**User story.** As a sales manager, I open the dashboard and see two new widgets: each opportunity row carries a sentiment label (positive / neutral / negative) derived from the opportunity description, and a weekly digest summarises the top five at-risk customer-health rows for the region I can see.

**Scope**
- **Deterministic cache is materialised, not a view.** A new materialised table `gold_opportunity_sentiment_cache` keyed by `(opportunity_id, content_hash, model_pin)` stores the `ai_classify` result per content hash + model pin; a second table `gold_weekly_at_risk_digest_cache` keyed by `(iso_week, region, input_hash, model_pin)` stores the `ai_summarize` result. Views on top of the caches drive the widgets. Ordinary views would recompute AI calls on every refresh, defeating the "zero AI calls on second run" acceptance criterion.
- `model_pin` records the serving endpoint name + model version + a `temperature` pinned to `0` + a hash of the system prompt. Cache behaviour on a pin change is **DELETE + INSERT**, not append: at the start of each scheduled fill task, the cache table is pruned of rows whose `model_pin` does NOT match the current pin (`DELETE FROM ... WHERE model_pin <> :current_pin`); the fill then recomputes missing rows and inserts them with the current pin. The view that drives the widget joins strictly on the current pin, so stale rows cannot leak into the dashboard even if a prune step is missed. The cache holds only the current pin's rows; a pin bump therefore fully invalidates and recomputes. No audit trail of previous pins is kept in-table — the pin history lives in `src/pipeline/crm_pipeline.sql`'s Git history, which is sufficient for a demo and avoids the maintenance surface of a retention policy.
- New view `gold_opportunity_sentiment`: joins `silver_crm_opportunities` to the cache; missing rows are populated by a scheduled pipeline task.
- New view `gold_weekly_at_risk_digest`: joins the weekly digest cache to `gold_customer_health` (F10).
- Two new dashboard widgets wired to the two views; existing F8 widgets untouched.
- DuckDB test harness stubs `ai_classify` and `ai_summarize` with fixture lookups so CI stays offline; stubs reject a call without a `model_pin` so the pinning contract is enforced at test time.

**Acceptance criteria**
- Both widgets render in the workspace dashboard with real AI outputs; deterministic across refreshes with unchanged data because the caches are materialised and the pin is fixed.
- Local tests pass with fixture-stubbed AI functions on CI.
- The caches are **materialised** and the schedule's second run over unchanged data makes zero `ai_classify` or `ai_summarize` calls (verified by counting invocations in a test fixture and by Databricks job telemetry on workspace).
- Changing `model_pin` (version bump, prompt edit, temperature change) invalidates and recomputes; the dashboard updates in the next run.

**Touches.** `src/pipeline/crm_pipeline.sql` (two cache tables + two views), `src/dashboards/retail_sales_demand.lvdash.json` (two widgets), `src/03_dashboard_queries.sql` (two datasets), `databricks.yml` (new scheduled task for the cache fill), `tests/sql_harness.py` (stubs that enforce `model_pin`), README.

**Security notes.** AI Functions are governed by Unity Catalog and the F7 row filters; no new secrets. The views do not expose PII beyond what the F7 mask already allows. The `model_pin` column is non-sensitive metadata.

---

## F17. Unity Catalog lineage walkthrough

**Why.** Once F11 and F12 land, the bronze → silver → gold → dashboard chain has a new upstream (Kafka) and the tutorial walker needs to see the lineage end-to-end to understand change-impact. Unity Catalog's lineage API and system tables already capture most of the chain for free; a documented walkthrough plus one reproducible query turns that into a visible orientation lesson.

**User story.** As an onboarding engineer, I pick the `gold_daily_sales` table and trace it both ways: forward to every dashboard widget, Genie space object, metric view and ML artefact that reads it, and backward to the silver and bronze tables that feed it, plus the pipeline notebook/job that wrote each edge. A separate recipe shows what happens to lineage at the Kafka boundary (where native UC lineage ends) and names the manual link that closes the loop. **UC lineage is table/job level**, not row level; the walker does not try to trace an individual sale through the chain.

**Scope**
- **T001 smoke test**: verify that `system.access.table_lineage` (or the workspace's lineage API, whichever is available on Free Edition) returns edges for `workspace.retail_demo.gold_daily_sales` and its downstream dashboard consumers. If not, record in `gates.md` and fall back to a Catalog Explorer screenshot recipe (manual) instead of the system-table query.
- One SQL notebook `src/10_lineage_walkthrough.sql` with three queries. Each query reads **only the columns `system.access.table_lineage` actually exposes on Free Edition**: `source_table_full_name`, `target_table_full_name`, `entity_type`, `source_type`, `event_time`, plus `entity_id` where present. Queries are: (a) full downstream closure of `bronze_sales_stream` through recursive self-joins on `source_table_full_name = :node AND target_table_full_name = child`, expecting at least 4 downstream tables; (b) full upstream closure of `gold_daily_sales`, expecting at least 3 upstream tables plus the writing job named through `source_type`; (c) change-impact for `dim_product` listing every downstream table and any non-null `entity_type` value (which may include dashboards or ML artefacts, but the plan does NOT promise that Free Edition emits those categories — the walker reads the result and sees what is and isn't visible).
- The plan explicitly names the limits of UC lineage on Free Edition in a short "What lineage covers and doesn't" paragraph in the README: dashboards and Genie-space artefacts may not appear as edges even when they consume the tables; the Kafka upstream is NEVER emitted; MLflow artefact reads may appear under `entity_type = 'MODEL'` but the coverage is best-effort.
- A committed screenshot recipe under `docs/lineage/` covering the same three queries through the Catalog Explorer UI, so engineers who cannot use `system` tables on Free Edition still finish the exercise.
- A README section "Reading lineage" that names the Kafka boundary explicitly: native UC lineage stops at `bronze_sales_stream`, and the manual edge "topic `retail.sales.line.v1` → `bronze_sales_stream`" is documented in `contracts/events/` plus linked from the recipe.
- Contrast with F2/F3 batch lineage: one short paragraph comparing the streaming edge to the batch extract edge.

**Acceptance criteria**
- Smoke test T001 passes (or the UI fallback is applied and recorded in `gates.md`).
- A new engineer with only the workspace open can run the three queries and read the results in under 15 minutes.
- The README names the Kafka boundary and points at the committed contract as the manual link, so no reader concludes lineage covers the broker.
- The change-impact query (c) returns the downstream table closure of `dim_product` (verified against the current pipeline SQL). Dashboards, Genie-space artefacts and MLflow models are reported when UC lineage emits them, but their presence is NOT a hard pass criterion because Free Edition emission coverage for those entity types is not guaranteed; the walker reads the actual output and sees what UC emits.

**Touches.** New `src/10_lineage_walkthrough.sql`, new `docs/lineage/` (screenshots, README), `README.md` ("Reading lineage"), `contracts/events/retail.sales.line.v1.md` (documents the manual upstream edge).

**Security notes.** Lineage queries run with least-privilege metadata access (the walker's own token). No event payloads, customer data or secrets are read; `system` tables are governed by UC and inherit the workspace's access model.

---

## F13b. Observability extensions (optional)

**As implemented** (`specs/019-observability-extensions/`; where this differs from the text below, this wins):

- Grafana Alloy reads a log file instead of a Promtail sidecar (end of life). Services are in an override file,
  `compose.yml` is unchanged, and the panels are a second dashboard that exists only with `local`.
- The agents export two spans that the adapter creates; their automatic instrumentation is off.
- Accepted departure 1: the hosted path also runs a Datadog Agent on the laptop; `dd-java-agent.jar` alone ships neither
  the logs as masked nor the counters.
- Accepted departure 2: a small publisher sends the stream lag from the laptop, so the local demo can drive the monitor.
- `make datadog-apply` is a Python script and also needs `DD_APP_KEY` and `DD_SITE`.
- The export is `src/11_metrics_export.py` in its own paused job, not a task after F12.
- The masking follows the Odoo logger's rule in separate Java code. Pushgateway is dropped.
- Datadog, the workspace export and Confluent Cloud are NOT RUN.

**Why.** F13 shipped the core — Prometheus, Grafana, Alertmanager, one alert — intentionally narrow so the day-one walker does not drown. Real-stack observability also wants logs, traces and (for teams that have the plan) a view in Datadog. F13b splits cleanly into two independent sub-paths so neither depends on the other: **(F13b-local)** adds Loki + Tempo to the local stack so logs and traces are visible on a laptop, and **(F13b-dd)** instruments the adapter and the Databricks jobs with Datadog's own agents, shipping metrics + logs + APM straight to Datadog without going through the local Prometheus bridge. The two paths are chosen by env flag, not stacked.

**User story.** As an on-call engineer who has already done F13 and has a Datadog paid plan, I enable the Datadog sub-path and see the adapter's metrics, structured logs and APM traces in Datadog; the F13 alert is mirrored as a Datadog monitor. Separately, if I want to stay offline, I enable the local sub-path and see logs and traces in Grafana via Loki and Tempo.

**Scope**
- **F13b-local**: Loki (logs) and Tempo (traces) added to `observability/local/compose.yml`. Adapter structured logs go to Loki through a Promtail sidecar; traces go to Tempo via an OpenTelemetry Java agent (OTLP exporter configured to the local Tempo). Grafana gets three new panels (log stream, trace waterfall, trace histogram).
- **F13b-dd** (independent): the adapter runs with **`dd-java-agent.jar`** directly — Datadog's own agent collects metrics, logs and APM in one, shipping to Datadog over HTTPS using `DD_API_KEY` from `.env`. For Databricks, a committed `src/09_metrics_export.py` task runs after the F12 job and posts job state and streaming-lag directly to the Datadog Metrics API via `curl`. No Vector, no Prometheus-bridge, no Promtail on this path: Datadog gets its own instrumentation surface, which matches how the client's AKS adapters run in production. A committed Datadog dashboard JSON `observability/datadog/retail-full.json` and one monitor `retail_stream_lag_exceeds_5m` mirror the local alert; applied via `make datadog-apply` (plain `curl`).
- Choice between the two is explicit: `OBSERVABILITY_EXT=local` turns on F13b-local, `OBSERVABILITY_EXT=datadog` turns on F13b-dd, `OBSERVABILITY_EXT=none` (default) stays on F13 core only. Running both at once is not required and not documented as a tested configuration.

**Acceptance criteria**
- **F13b-local**: adapter logs appear in Grafana via Loki within one scrape cycle; a trace waterfall shows a Kafka publish span in Tempo.
- **F13b-dd**: with `OBSERVABILITY_EXT=datadog` and a valid `DD_API_KEY`, the adapter sends metrics, logs and APM traces to Datadog (verified in the Datadog UI as part of T001), and the `src/09_metrics_export.py` task posts at least one metric point per run visible under `retail.jobs.*`.
- The Datadog mirror of the F13 alert fires on the same 6-minute consumer-stop stimulus that F13 defines.

**Touches.** `observability/local/compose.yml` (Loki, Tempo), `observability/local/dashboards/` (three extra panels), `observability/datadog/` (dashboard JSON, monitor, apply recipe), `adapters/pos-adapter/build.gradle` (OpenTelemetry Java agent for F13b-local; `dd-java-agent` download recipe for F13b-dd), `src/09_metrics_export.py` (Datadog Metrics API `curl`), `databricks.yml` (new metrics export task), `Makefile`, README.

**Security notes.** `DD_API_KEY` in `.env`; `.env.example` documents it. Logs are scrubbed of secrets before ship (shared scrubber with F2's Odoo logger) on both sub-paths. The Datadog path does not need Vector, Pushgateway or the F13 sidecar exporter credentials — the attack surface on each sub-path is kept minimal.

---

## F14b. Spring Boot forecast-client + enriched event + Streamlit demo (optional)

**Why.** F14 shipped the Databricks-side serving endpoint. F14b closes the ML-over-Kafka loop that the client's architecture actually runs: the adapter calls the endpoint and republishes enriched events, and a small Streamlit demo lets a walker see one prediction end-to-end.

**User story.** As a walker who has done F11 and F14, I toggle `ADAPTER_ENRICH_FORECAST=true` on the POS adapter and see events on a new topic `retail.sales.forecast.v1` carrying the model's `{forecast_units, p10, p90}` triplet; a small Streamlit app shows one prediction for a chosen `(store, product, day)` plus the feature row the endpoint looked up.

**Scope**
- Spring Boot `forecast-client` module under `adapters/pos-adapter/forecast-client/`: calls the F14 endpoint with a 24 h in-memory cache keyed by `(store_id, product_id, sale_date)`, propagates the triplet onto a new Avro schema `retail.sales.forecast.v1.avsc` committed in `contracts/events/`.
- New Streamlit app `apps/forecast_demo/` with one form that calls the endpoint and renders the point + interval, plus the feature row for transparency (same local-wrapper pattern as F9's demo, same patching strategy).
- Toggle: `ADAPTER_ENRICH_FORECAST=true|false` in the adapter env; false keeps the F11 behaviour.

**Acceptance criteria**
- With the toggle on, events on `retail.sales.forecast.v1` carry the triplet and keep the F11 `basket_id` key.
- The Streamlit demo shows the prediction plus the feature row the endpoint looked up.
- With the toggle off, the adapter publishes only the F11 topic (no regression).

**Touches.** `adapters/pos-adapter/forecast-client/`, `contracts/events/retail.sales.forecast.v1.avsc`, `apps/forecast_demo/`, README.

**Security notes.** The adapter's service principal has invoke-only on the serving endpoint; endpoint token in `.env`. The enriched topic is treated as an analytical signal, not a financial one.

---

## F21. Kafka onboarding lab: guide, monitoring, troubleshooting drills, dead-letter queue, runbooks (optional)

**Why.** A client onboarding session on Kafka integrations covers six topics: architecture and data flows, core components (topics, partitions, producers, consumers, consumer groups), monitoring and alerting, L2/L3 troubleshooting (logs, stuck consumers, dead-letter queues), runbooks and escalation, and follow-up questions. F11, F12, F13 and F13b already give a walker a running local stack, but nothing ties them to those topics, and three of them are missing: a stuck consumer, a dead-letter queue and runbooks. F21 closes the gap so a new team member can practise every item locally, with no Confluent account.

**Finding that shapes the scope.** F12's Spark stream does **not** use a consumer group: it keeps its own checkpoint and commits no offsets, so `kafka-consumer-groups` shows nothing for it and `stream_lag_lib` computes lag from end offsets and its checkpoint (its `group.id` is only required by the client). A consumer group, a rebalance and a stuck consumer therefore need a small consumer of our own.

**User story.** As a new team member who will join Kafka support, I read one guide that maps each concept to our topics, run each troubleshooting drill on my laptop, and find a runbook for every alert and drill, so I arrive at the client's session with questions instead of vocabulary.

**Scope**
- Guide `docs/kafka/README.md`: architecture and data flow (adapter, `retail.sales.line.v1` with 6 partitions keyed by `basket_id`, Registry, F12 stream, F14b `retail.sales.forecast.v1`), each core component with our real names and a command that shows it (`kafka-topics`, `kafka-consumer-groups`, `kafka-console-consumer` from the F11 stack), and the difference between a consumer group and Spark's checkpoint.
- A small Python consumer `scripts/kafka_group_consumer.py` with a `group.id`, a `--pause-after` option to simulate a stuck consumer, and `--fail-on-decode` to send undecodable records to the dead-letter topic. Used by the drills; not part of the data path.
- Monitoring: panels for publish throughput, lag per partition of that consumer group and broker health (up, partitions offline, under-replicated), a table of every metric with what normal looks like, and the reason for the 300 s threshold. **As delivered:** a second Grafana dashboard "Kafka lab" on the F13 stack (an F13 test pins the panels of `retail-core`), fed by a small lab exporter that a compose override adds (`make f21-monitoring`); publish rate comes from the broker's end offsets; no new alert rule.
- Drills as `make f21-<name>` targets, each with the expected output committed: stuck consumer, poison message (bad Avro payload), Schema Registry down, broker restart.
- Dead-letter topic `retail.sales.line.v1.dlq` (created by the F11 compose), written by the group consumer with the original key, value, error and offset in headers; a replay command; and a section on how this differs from F12's `decode_error` rows in bronze and when each is right. **F12's runner is not changed.**
- Runbooks `docs/kafka/runbooks/`: one per alert and drill (symptom, checks, fix, when to escalate), a table of what L1, L2 and L3 do in this repo, and an escalation message template.
- A glossary and a list of questions to ask the client about their real environment (cluster owner, partition counts, alert thresholds, dead-letter policy, replay rights).

**Acceptance criteria**
- Each of the six agenda topics has a section in the guide or a runbook that a walker can follow end to end.
- Every drill runs on the F11 stack and its output matches the committed expected output; every runbook names the drill that reproduces its symptom.
- A record that cannot be decoded ends up on `retail.sales.line.v1.dlq` with its original bytes and error, and the replay command republishes it to the source topic.
- The new dashboard panels render on the F13 stack; the F13 alert still fires on its existing stimulus.
- Nothing in F11, F12 or F13 changes behaviour (their tests and the F12 reconciliation stay as they are).

**Touches.** `docs/kafka/`, `scripts/kafka_group_consumer.py`, `scripts/kafka_dlq_replay.py`, `scripts/kafka_drill.py`, `scripts/kafka_lab_lib.py`, `requirements-kafka-lab.txt`, `docker-compose.kafka.yml` (the dead-letter topic), `observability/local/` (override `compose.kafka-lab.yml`, exporter, scrape job, dashboard `kafka-lab.json`; no rule), `Makefile`, tests under `tests/kafka_onboarding/`, `docs/plan.md`. `docs/workflow.md` needed no change. Local only: Confluent Cloud, a client cluster and a Linux Docker engine are NOT RUN (`specs/021-kafka-onboarding-lab/gates.md`).

**Security notes.** Local stack only. Dead-letter records keep the original payload, which here is synthetic sales data; the guide says a real dead-letter topic can hold personal data and needs the same access rules as its source. Nothing runs against Confluent Cloud or the client's cluster (NOT RUN); thresholds are this demo's, not the client's.
