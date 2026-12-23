# retailForecast

**Retail sales use case on Databricks: pipeline, dashboard and demand forecast, with Odoo CRM.**

This README is the project's design document, also kept as a [shared doc](https://claude.ai/artifact/L9JYRVJQ7TsiWuRmA3JGy7).

## Goal

This example combines two years of daily store sales from a fictional retail chain with its B2B sales pipeline, which regional teams run in **Odoo 19 Community CRM**. Both sources become governed tables in one lakehouse. Business users see them through a dashboard and Genie, and a model forecasts store demand for the next 28 days. It runs in Databricks Free Edition plus Odoo on a laptop, with synthetic data only, so anyone in the organization can reproduce it. The code lives in this repository.

It answers six business questions:

- How are revenue, units and margin trending, by region, store and category?
- Which promotions actually lift sales, and by how much?
- How much of each product will each store sell over the next four weeks?
- Where is the forecast least reliable, so planners know where to double-check?
- How big is the open B2B pipeline per region and stage, and which industries do we win most often?
- How do B2B contracts won compare with retail revenue, store by store?

It exercises the platform areas from the Databricks platform overview: Unity Catalog, Lakeflow pipelines, Databricks SQL, AI/BI Dashboards, Genie, MLflow and Lakeflow Jobs. It also shows a common integration pattern: an operational system (Odoo) extracted incrementally into the lakehouse and joined with other data.

## Architecture

![Architecture: store sales and Odoo CRM meet in one Lakeflow pipeline that feeds the dashboard, Genie and the forecast](docs/architecture.png)

Store sales arrive as CSV files, and Odoo CRM records arrive as JSON Lines files written by an incremental extract. Both land in the same Unity Catalog volume. One Lakeflow pipeline refines them into bronze, silver and gold tables, where CRM opportunities are joined with stores and their sales. The gold tables and the metric view feed the dashboard and Genie. The forecast notebook trains on silver sales and writes its forecast back as a gold table. A daily job runs the pipeline and then the forecast, and Unity Catalog governs every step.

## Data model

The synthetic chain has 12 stores in 6 regions of Argentina and 40 products in 5 categories, with daily sales from 1 January 2025 to 30 November 2026: 335,520 rows, about 41 million USD of revenue. Prices are in USD to keep the example free of inflation effects.

| Source file | Rows | Key columns |
| --- | --- | --- |
| stores.csv | 12 | store\_id, store\_name, city, region, store\_format (Street, Mall, Outlet), size\_sqm, open\_date |
| products.csv | 40 | product\_id, product\_name, category, brand, unit\_price, unit\_cost |
| promotions.csv | 192 | promo\_id, product\_id, region (empty = chain-wide), start\_date, end\_date, discount\_pct |
| sales\_YYYY\_MM.csv (23 files) | 335,520 | sale\_date, store\_id, product\_id, units\_sold, unit\_price, discount\_pct, net\_revenue |
| inventory\_YYYY\_MM.csv (23 files) | 335,520 | inventory\_date, store\_id, product\_id, closing\_stock, units\_delivered, is\_stockout |

The generator builds in realistic patterns so the dashboard and the model have something to find:

- **Weekly cycle**: Saturday sells about 50% more than Monday.
- **Southern Hemisphere summer**: beverages peak in January, sunscreen swings strongly, and the coastal store (Mar del Plata) gains up to 45% in summer.
- **Calendar**: national holidays lower traffic, and 15–24 December is a pre-Christmas peak.
- **Growth**: 4% to 13% a year, depending on the region.
- **Promotions**: lift depends on the discount and the category. Promotions are planned through 28 December 2026, so the forecast can use them.
- **Inventory**: one row per day, store and product. Each pair is restocked every 3, 4 or 5 days (random phase) with a small random buffer, on day 1 and on the day after a stock-out. Stock never goes negative, and on every day that is not a stock-out `closing_stock = previous closing_stock + units_delivered - units sold`. The roughly 1% stock-out days of the sales simulation are flagged with `is_stockout`: closing stock and deliveries are 0 and units sold are 0. Inventory uses its own random stream, so the sales files for seed 42 are byte-identical to before.
- **Bad rows on purpose**: 167 rows without a store and 168 with negative units, for the pipeline's quality rules to catch.

**B2B sales in Odoo CRM.** The chain also sells monthly supply contracts to restaurants, hotels, cafes, offices, schools, gyms and caterers through six regional teams. They use the standard CRM app of Odoo 19 Community, with no custom modules. Standard features carry the link to the retail model:

- **Store:** a CRM tag on each opportunity names the store that serves the account, for example “S04 Nueva Cordoba”.
- **Industry:** a contact tag on each company gives its industry.
- **Category:** a second CRM tag on each opportunity, `Cat: Dairy`, `Cat: Snacks` and so on, gives the product category of the contract. The decision and the alternatives are in [docs/decisions/005-crm-category-representation.md](docs/decisions/005-crm-category-representation.md).
- **Contract start:** an optional date field `x_contract_start`, created by the seed script (no module), gives the first day of a won contract. When it is empty, the pipeline uses the close date.

`odoo/seed_odoo_crm.py` loads 150 companies and 700 opportunities opened between January 2025 and November 2026. Of those, 329 were won, 330 were lost and 41 are still open. `expected_revenue` is the expected monthly contract value in USD. The seed also adds three won contracts for acceptance checks: one starting on 10 December 2026 and one on 15 December 2026 (both inside the forecast window) and one that started on 20 November.

| Odoo model | Records | Fields extracted |
| --- | --- | --- |
| crm.lead (opportunities, including lost ones, which Odoo archives) | 700 | name, customer, team, salesperson, stage, tags, expected\_revenue, probability, won\_status, lost reason, date\_open, date\_deadline, date\_closed, x\_contract\_start and description (when the field exists), write\_date |
| res.partner (companies) | 151 | name, email, city, country, industry tag, write\_date |
| crm.tag, res.partner.category | 12, 7 | store tags, industry tags |

Win rates differ by design so the analysis has something to find. Cafes win 69% of the time and schools 28%. By region, Patagonia wins 59% and Costa 35%. Price and competitors explain two thirds of lost deals.

## Pipeline

One Lakeflow Spark Declarative Pipeline (sales part: `src/pipeline/retail_pipeline.sql`, about 120 lines of SQL) turns the CSV files into governed tables in `workspace.retail_demo`, following the bronze, silver and gold layers. It runs on serverless compute, and Lakeflow works out the order from the table dependencies.

| Layer | Table | Type | What it holds |
| --- | --- | --- | --- |
| Bronze | bronze\_sales | Streaming table | Sales rows as they arrived, plus source file and load time. Auto Loader reads only new files |
| Silver | silver\_sales | Streaming table | Validated sales. Three expectations drop rows without a store, with negative units or without a date |
| Silver | dim\_store, dim\_product, dim\_promotion | Materialized views | Typed reference data from the CSV files |
| Gold | gold\_daily\_sales | Materialized view | One row per day, store and product with revenue, cost and gross margin, joined with names and attributes |
| Gold | gold\_promo\_lift | Materialized view | Average units on promotion vs. without, per product and discount level |

The expectations drop the 335 bad rows on the first run. The pipeline UI shows how many rows each rule rejected, so data quality is visible without extra code. Because Unity Catalog records lineage automatically, the Catalog page shows each gold table traced back to the original CSV files.

To see incremental loading, the generator can hold back the last month. A second run then reads only that month's file.

**Getting data out of Odoo.** `odoo/odoo_extract.py` reads Odoo through its JSON-2 API: an API key, one HTTPS call per model, and no direct database access.

- **Incremental:** each run asks only for records changed since the previous run, using a `write_date` watermark. Archived records are included, so lost deals arrive too.
- **Flattened:** each link to another record becomes an id column plus a name column, and Odoo's `false` for empty fields becomes null.
- **Output:** one JSON Lines file per model and run, uploaded to `/Volumes/workspace/retail_demo/raw/odoo/` with the Databricks SDK.
- **No lost changes:** a model's watermark moves only after its file was uploaded, and the state file is replaced atomically. Without `--volume` nothing moves. A failure on one model does not stop the others.
- **Retries:** timeouts, connection errors, HTTP 429 and 5xx are retried with exponential backoff (5 attempts, up to 30 s; override with `--max-attempts` and `--max-wait`). Rejected credentials fail at once.
- **Logs and exit codes:** one JSON line per event on stderr, with the API key redacted. Exit code 0 means every model finished, 1 that a model failed, 2 that credentials are missing or rejected.

The extract runs where it can reach Odoo, such as a laptop or a server on the same network. Free Edition cannot open connections to a private Odoo server, so the files are pushed to it, not pulled.

The JSON-2 API was introduced in Odoo 19. Odoo 19 still accepts the older XML-RPC and JSON-RPC APIs, but has deprecated them, and Odoo plans to remove them in Odoo 22. Hard deletes are found by the weekly reconcile run described next.

**Detecting deleted records.** The `write_date` watermark never sees a record that was deleted in Odoo. A separate weekly mode, `python odoo/odoo_extract.py --reconcile [--out DIR] [--volume PATH]`, lists every existing id of `crm.lead` and `res.partner` (archived ones included, through the domain `active in [True, False]`) with the ids-only `search` call. It writes one snapshot file per model, `odoo/ids_crm_lead/` and `odoo/ids_res_partner/` in the volume, named `<model>_ids_<UTC stamp>.jsonl`. A model whose read or upload fails publishes nothing and the other model still runs (exit code 1). Reconcile never touches the watermark state file and cannot be combined with `--full` or `--state`. Schedule it weekly with cron or any scheduler outside Databricks; the daily extract stays as it is, and the next pipeline run picks the files up.

In the pipeline, `bronze_odoo_id_snapshots` keeps every snapshot, `crm_latest_snapshot` holds the newest capture time per model, and `silver_crm_opportunities` and `dim_crm_customer` keep a row only if its model has no snapshot yet, it was created after the latest snapshot, or its id is in that snapshot. Archived records are in the snapshot, so they stay. `gold_crm_deleted_records` lists each deleted id once with `first_detected_at` (the capture time of the first snapshot that lacked it), its date, and a `status` of `deleted` or `restored` (the id came back later).

**CRM tables** (`src/pipeline/crm_pipeline.sql`, a second source file in the same pipeline):

| Layer | Table | Type | What it holds |
| --- | --- | --- | --- |
| Bronze | bronze\_odoo\_crm\_lead, bronze\_odoo\_res\_partner | Streaming tables | Every extracted record version, read incrementally from the JSON Lines files |
| Silver | silver\_crm\_opportunities | Materialized view | Latest version of each opportunity (highest write\_date wins); rejects negative amounts; the HTML description as plain text in `description_text` |
| Silver | dim\_crm\_customer, dim\_crm\_tag, dim\_crm\_industry | Materialized views | Companies with industry; tags with the store code parsed from the name |
| Gold | gold\_crm\_opportunities | Materialized view | Each opportunity with industry, serving store, region, category (from the `Cat:` tag), start date, status (won, lost, open), weighted value and days to close |
| Gold | gold\_b2b\_contracts | Materialized view | One row per won, active contract: store, category, monthly value, start date (the close date when the field is empty) and whether it is usable, with the reason when not |
| Gold | gold\_store\_b2b\_monthly | Materialized view | Per store and month: retail revenue from gold\_daily\_sales next to B2B deals won, lost and their contract value |
| Gold | gold\_customer\_health | Materialized view | One row per company with opportunities: the four health figures, points, level and the regions that may see it (see "Customer health score in Odoo") |

F16 adds `gold_opportunity_sentiment` and `gold_weekly_at_risk_digest` (views over these tables and two result caches, see "AI on CRM notes").

The table `gold_store_b2b_monthly` is where the two sources meet: it puts the point-of-sale view and the CRM view of each store on one row.

## Access control

Regional managers see only their own region's stores and B2B accounts, through Unity Catalog row filters, a column mask and object-by-object grants. The design is in [specs/008-region-row-filters](specs/008-region-row-filters/plan.md).

**Status: not verified in a workspace.** The SQL was checked in DuckDB, which has no row filters, masks, groups or grants. None of the platform checks in [research.md](specs/008-region-row-filters/research.md) (gates G1 to G7) has been run, including whether Databricks Free Edition supports these groups, row filters, column masks and extra non-admin users. Do not rely on the restriction until the acceptance run in [quickstart.md](specs/008-region-row-filters/quickstart.md) has passed with real non-admin users.

**Groups.** A workspace admin creates seven account groups, from the workspace settings, and fills them: `retail-hq` and `retail-region-<region>` (`amba`, `centro`, `cuyo`, `noa`, `patagonia`, `costa`). The setup creates no users or groups.

| Who | Sees |
| --- | --- |
| Member of `retail-hq` | Everything in the granted objects, customer email included |
| Member of one or more region groups | Rows of those regions; customer email as `***` |
| Any other account user | The filtered objects with zero rows; no access to the chain-wide objects |

- **Filtered objects:** `dim_store`, `gold_daily_sales` (and so `sales_metrics`), `gold_crm_opportunities`, `gold_store_b2b_monthly`, `gold_b2b_contracts`, `dim_crm_customer`, `gold_customer_health`, `gold_demand_forecast`, `gold_demand_forecast_history`, `forecast_accuracy`, `gold_b2b_known_units`, `gold_stock_cover`, `gold_opportunity_sentiment` and `gold_weekly_at_risk_digest` (F16). A row without a known region is visible to HQ only. A customer is visible to every region where it has an opportunity; one with none, to HQ only.
- **Chain-wide objects:** `dim_product`, `dim_promotion`, `gold_promo_lift`, `gold_b2b_quality`, `replenishment_params` and `crm_ai_run_log` (F16, counts only). This is an accepted exposure: a regional user sees promotion lift averaged over all stores, including rows whose promotion ran in one region only (so those figures are that region's), and other regions' planned promotions.
- **Not granted:** the raw volume, the bronze and silver tables, `crm_latest_snapshot`, `dim_crm_tag`, `dim_crm_industry`, `gold_crm_deleted_records` and, for F16, the two result caches, the input views and `crm_ai_settings`. The setup does not revoke anything: check that the test users have no inherited `SELECT` or `READ VOLUME` with `SHOW GRANTS ON CATALOG workspace`, `SHOW GRANTS ON SCHEMA workspace.retail_demo` and `SHOW GRANTS ON VOLUME workspace.retail_demo.raw`, and revoke it if they do.

**How it is applied.** `src/05_access_control.sql` creates the functions before the pipeline. The pipeline tables declare their filter and the email mask in their definitions, `src/05_stock_cover.sql` filters its view, and `src/05c_apply_access.sql`, at the end of the job, filters the tables written by the forecast notebook, checks that the refresh was complete and grants `SELECT`. F16 filters its caches in `src/09_crm_ai_setup.sql` and grants its three readable objects in `src/09c_crm_ai_grants.sql`. `databricks bundle run retail_daily` does all of it.

**Requirements.** In `enforced` mode (the default) the seven groups must exist before `databricks bundle deploy` (the dashboard permissions name them) and before the job runs (the grants name them). The identity that deploys, owns the pipeline and runs the job must be in `retail-hq`: a refresh reads filtered tables with the owner's groups. The job stops at its first access task if the job identity is not, and at the last one if the tables came out partial. A workspace that cannot have account groups uses "Open access mode" below, which restricts nothing.

**How to verify.** Record HQ row counts and totals before deploying, then follow the acceptance table in [quickstart.md](specs/008-region-row-filters/quickstart.md) signed in as three non-admin users: one region only, `retail-hq` only and no group. Results obtained as a workspace admin or table owner do not count. Run the job twice and check that the filters survive the second run.

**Open platform questions** (and what to do if the check fails):

- Whether querying a filtered table needs `EXECUTE` on the functions (G2). None is granted.
- Whether `is_account_group_member` works inside the `exists` lambda of `retail_can_see_any_region` (G3). If not, list the six regions with `array_contains`.
- Whether overwriting a table from the forecast notebook keeps its filter and grants (G5). If not, a regional user could read every region between the write and `apply_access`: revoke `SELECT` before each write.
- Whether `sales_metrics` and `gold_stock_cover` give a regional user filtered results (G6). If not, the design must change.
- Whether an already deployed pipeline accepts the new clauses on its existing materialized views (G7). If not, run one full refresh.

### Open access mode

For workspaces that cannot have account groups, such as Databricks Free Edition. The bundle variable `access_mode` is `enforced` by default (everything described above) or `open`.

> **Warning.** `open` mode has **no regional access control**. It is for demos and tutorials only: every table is readable by every workspace user. Precisely, that is every object the job grants, customer emails unmasked; the raw volume and the bronze and silver tables still get no grant.

Deploy and run it, with a named CLI profile (never `DEFAULT`):

```bash
databricks bundle deploy --profile <name> -t open
databricks bundle run retail_daily --profile <name> -t open
```

The target `open` sets two values at once, `access_mode=open` and `dashboard_readers` (the dashboard names the seven groups by default and the deploy fails where they do not exist). It cannot be done with `--var` or `BUNDLE_VAR_*`: this CLI refuses to set a complex variable that way. The target shares its state with `dev` (same root path), so it updates the same pipeline, job and dashboard instead of creating copies; deploy with `-t dev` and the mode goes back to `enforced`. Any other value of `access_mode` stops the job at `access_mode_check`. The mode is never inferred from the workspace.

In `open` mode the job runs `05_access_control_open.sql` (same function names and signatures, everything visible, no `retail-hq` check) and `05c_apply_access_open.sql` (grants object by object to `account users` only; the completeness checks that depend on groups are dropped). The pipeline SQL, the row filters and the tables are the same in both modes.

In F16, `open` mode means that **every workspace user sees every opportunity label and every region's digest**: there is no regional access control. The job runs `09c_crm_ai_grants_open.sql` instead of `09c_crm_ai_grants.sql`; the two differ only in who reads the run log (and in their header), and neither grants the caches.

Elsewhere:

- The F9 review app has no group rule of its own, so it shows every store, and every user can adjust and approve any of them. To copy approved lines, set the widget `access_mode` of `06_sync_approvals.py` to `open`.
- The F10 write-back needs `--access-mode open`, and so does the F9 sync widget `access_mode`. Use them **only** on a workspace deployed with `-t open`: the program trusts the flag, so on an `enforced` deployment a region identity would see part of `gold_customer_health` and the write-back would remove the health tags of the companies it cannot see, and the sync would insert hidden rows again.
- Not covered by this mode: the on-demand stream views of `01c` and `01d`, which grant to the `retail-*` groups; sharing the Genie space with the seven groups; and the F14 `serving/` bundle, which still needs its group and principals (without it `refresh_serving` does nothing).

**Switching modes.** Neither direction recreates or reloads a table by itself.

- `open` to `enforced`, on a workspace that has the seven groups: redeploy without the two variables, then run `retail_daily` (or only `05_access_control.sql` and `05c_apply_access.sql`) with an identity in `retail-hq`. The functions get their enforcing bodies back and the group grants are added. The `account users` grants made in `open` mode **stay**: the filtered tables then show users in no group no rows, but the chain-wide objects remain readable by every user until revoked by hand:

```sql
REVOKE SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_product FROM `account users`;
REVOKE SELECT ON MATERIALIZED VIEW workspace.retail_demo.dim_promotion FROM `account users`;
REVOKE SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_promo_lift FROM `account users`;
REVOKE SELECT ON TABLE workspace.retail_demo.gold_b2b_quality FROM `account users`;
REVOKE SELECT ON VIEW workspace.retail_demo.replenishment_params FROM `account users`;
REVOKE SELECT ON TABLE workspace.retail_demo.pos_forecast_features FROM `account users`;
REVOKE SELECT ON TABLE workspace.retail_demo.feature_build_log FROM `account users`;
REVOKE SELECT ON TABLE workspace.retail_demo.feature_publish_log FROM `account users`;
REVOKE SELECT ON TABLE workspace.retail_demo.feature_deploy_log FROM `account users`;
REVOKE SELECT ON VIEW workspace.retail_demo.v_feature_freshness FROM `account users`;
REVOKE SELECT ON TABLE workspace.retail_demo.dim_product_catalog FROM `account users`;
REVOKE SELECT ON TABLE workspace.retail_demo.dim_product_embedding FROM `account users`;
REVOKE SELECT ON TABLE workspace.retail_demo.crm_ai_run_log FROM `account users`;
```

- `enforced` to `open`: the group grants stay and `account users` grants are added, which **widens access** to everyone in the workspace.

**Gate result: NOT RUN.** Nothing in `open` mode has been run in a workspace ([gates O1 to O6](specs/016-open-access-mode/gates.md)), including whether Free Edition accepts the row filter and mask clauses on the pipeline tables at all.

| Check | Result |
| --- | --- |
| `gold_customer_health` exists and has rows | NOT RUN |
| `gold_demand_forecast` has 13 440 rows | NOT RUN |
| A query by a user who does not own the tables returns rows | NOT RUN |

## Forecast review and approval

Planners adjust the weekly forecast per store and category with a reason, and approve it; the approved numbers reach `gold_forecast_approved`. Design: [specs/009-forecast-review-app](specs/009-forecast-review-app/plan.md).

**Status: not deployable from the bundle and not verified in a workspace.** The code is tested locally (Postgres 17, DuckDB, fake repositories). `databricks.yml` defines **no** app, Lakebase project, registered catalog or sync job yet: they are added once gates G1 to G5 pass. None has been run, so it is also unknown whether Free Edition supports the app acting as the signed-in user; see [gates.md](specs/009-forecast-review-app/gates.md).

**How it works**

- `apps/forecast_review/` is a Streamlit app. It reads the lakehouse with the signed-in user's token, so the F7 row filters decide which stores a planner sees. A value per store, category and week (Monday to Sunday, fully covered by the latest forecast) is the sum of the daily forecast. The low and high values are the sums of the daily bounds, so the range is approximate and wider than a weekly interval. Known B2B units are shown beside it and never added.
- Each adjustment and approval is a new row in one append-only Lakebase table, written by the app's service principal. Database constraints keep the order, reject updates and deletes, and lock a line once it is approved.
- `src/06_sync_approvals.py` inserts approved lines that are not yet in `gold_forecast_approved`, which `src/05c_apply_access.sql` creates with its row filter. Planned as the job `retail_sync_approvals`: daily after `apply_access`, and on demand.

**Who can do what.** Members of `retail-region-<region>` see, adjust and approve the stores of their regions; `retail-hq` members all of them. There is no separate planner permission, and no way to reopen an approved line. A user in no group sees no stores.

**Two exceptions to the F7 rule.** The Lakebase records are filtered by the app, not by Unity Catalog, because they are reached over Postgres. The registered catalog shows those records unfiltered: it must stay with no grants.

**Setup, once the gates pass.** In `enforced` mode, groups as in "Access control", with the deploying and job identity in `retail-hq`; in `open` mode no groups, and the widget `access_mode=open` on `06_sync_approvals.py` (see "Open access mode"). Add the resources of [contracts/deployment-and-sync.md](specs/009-forecast-review-app/contracts/deployment-and-sync.md) to `databricks.yml`, then `databricks bundle deploy`, `databricks bundle run retail_daily` and `databricks bundle run forecast_review`. On Free Edition an app stops 24 hours after it starts: run the last command again.

**How to verify.** Follow the "Workspace" checks of [quickstart.md](specs/009-forecast-review-app/quickstart.md) with non-admin users.

## Customer health score in Odoo

Each company with opportunities gets a health level in the lakehouse, and a script writes it back to Odoo as one contact tag (`Health: high`, `Health: medium` or `Health: low`), so a salesperson can filter the at-risk accounts where they already work. `low` means at risk. Design: [specs/010-customer-health-score](specs/010-customer-health-score/plan.md).

**Status: not verified against a live Odoo or a Databricks workspace.** The SQL was checked in DuckDB and the scripts against fakes. Gates G1 to G6 of [research.md](specs/010-customer-health-score/research.md) have not been run: see [gates.md](specs/010-customer-health-score/gates.md). Do not write to a real database before they pass on a duplicate of it.

**The rule** (`gold_customer_health`, materialized view in `src/pipeline/crm_pipeline.sql`; every window and limit is in its `params` block). One point for each of:

| Point | Condition |
| --- | --- |
| Recent business | Won value in the last 90 days is above zero |
| Open pipeline | The value of open, active opportunities is above zero |
| Win rate holds | The win rate of the last 180 days is equal to or above that of the 180 days before, both are known and the recent one is above 0%. So 0% against 0% earns nothing: a company that has only ever lost is not rewarded for staying there |
| Won recently | The last won deal is 180 days old or less |

3 or 4 points are `high`, 2 `medium`, 0 or 1 `low`. All periods are counted back from the latest opening or closing date of any opportunity, not from today, so unchanged data gives unchanged scores. Records deleted in Odoo do not count; lost (archived) opportunities do. Amounts are expected monthly contract values and are never added to retail revenue. Health tags are never read as a company's industry.

**Who sees what.** A region user sees a company when it has an opportunity in one of their regions, and then sees the company's **totals over all regions**, the same figures and level `retail-hq` sees. This is wider than the other regional tables, on purpose: the score is a company-wide signal. A company whose opportunities have no store is visible to HQ only. In Odoo the tags are visible to everyone who can see the contact.

**The dedicated account.** The write-back uses its own user and key, never the extract's.

1. Run `python odoo/setup_writeback.py` once with the administrator's `ODOO_API_KEY`. It creates, when absent, the three tags, the group `Health write-back` and its access rights (contacts: read and write; contact tags: read). No custom module.
2. In Odoo, create an internal user and give it only the group `Health write-back` (Settings > Users & Companies > Groups > Health write-back > Users).
3. Signed in as that user, create an API key and put it in `odoo/.env` as `ODOO_WRITEBACK_API_KEY`. Check how long a non-administrator's key lasts: it must cover your schedule.

**What the account can still do** beyond changing health tags: edit any field of any contact, and read or do whatever every internal user can by default. It cannot create or delete contacts, create tags, change opportunities or manage users. Keep the key as you would any credential with write access to your customer data.

**Test on a duplicate database first.** The score table holds the partner ids of the database the extract reads, so the test database must be a copy of it, not a freshly seeded one. The database manager page is disabled (`--no-database-list`), so copy the database and its filestore from `odoo/`:

```bash
docker compose stop odoo          # PostgreSQL cannot copy a database that is in use
docker compose exec db createdb -U odoo -T retail_crm retail_crm_test
docker compose run --rm --no-deps odoo cp -a /var/lib/odoo/filestore/retail_crm /var/lib/odoo/filestore/retail_crm_test
docker compose start odoo
```

The copy keeps the users and API keys of the source. These commands have not been run as part of this feature.

**Run it.** It needs `databricks auth login` with an identity in `retail-hq` (anything less is refused, because it would see only part of the table and remove the other companies' tags), a SQL warehouse id and `odoo/requirements.txt`. On a workspace deployed with `access_mode=open` no group is needed: add `--access-mode open` to the commands below.

```bash
python odoo/odoo_writeback.py --warehouse-id <id> --db retail_crm_test --dry-run   # lists the changes, writes nothing
python odoo/odoo_writeback.py --warehouse-id <id> --db retail_crm_test
```

`DATABRICKS_WAREHOUSE_ID` replaces `--warehouse-id`; `--catalog` and `--schema` default to `workspace` and `retail_demo`. It writes only companies whose health tags differ, touches no other tag, and removes health tags from companies that no longer have a score. Events are JSON lines on stderr (`would_update`, `updated`, `skipped`, `failed`, `run_finished`); exit code 0 ok, 1 a company failed or a precondition stopped the run (empty or partial table, not `retail-hq`, missing tag), 2 credentials missing or rejected.

**Schedule.** There is no job task in `databricks.yml`: Databricks Free Edition cannot reach a private Odoo, so the script runs where the extract runs, after the extract and the pipeline refresh. For example, with the extract at 05:30 and the refresh at 06:00:

```cron
30 7 * * * cd /path/to/retailForecast && .venv/bin/python odoo/odoo_writeback.py >> writeback.log 2>&1
```

**With a real Odoo, refresh the pipeline only, not the whole `retail_daily` job, then run `src/05c_apply_access.sql`.** The job's `seed_odoo` task copies the sample files of `data/odoo/` into the volume on every run, and sample ids mixed with real ones would tag the wrong companies. Make sure the volume holds only the extracts of the database you write to. The grant on `gold_customer_health` lives in `05c_apply_access.sql` and the pipeline alone does not re-apply it, so a pipeline-only refresh must be followed by a run of that script before the write-back reads the table.

## Stock cover and low-cover alert

The pipeline lands the inventory files in `bronze_inventory` and `silver_inventory` (rows without store, product or date, or with negative stock, are dropped). The job task `stock_cover` (`src/05_stock_cover.sql`) runs after `demand_forecast`, because the forecast table is written by the notebook, and creates two views:

- `replenishment_params`: the only place with the cover horizon (7 days), the supplier lead time (7 days) and the low-cover threshold (3 days).
- `gold_stock_cover`: one row per store and product at the latest inventory date. `cover_days` is the stock divided by the average daily retail forecast over the horizon (NULL when the forecast is 0, and then the pair is not at risk). `suggested_order_units` is the lead-time demand plus a safety stock (p90 minus point forecast over the lead time), minus the stock on hand, never below 0. `at_risk` is true when the cover is below the threshold. B2B units are not included: cover uses retail `forecast_units` only.

**Low-cover alert.** The query is `src/05b_low_cover_alert.sql` (rows of `gold_stock_cover` where `at_risk`, lowest cover first). To get notified, create a SQL alert on it in the SQL editor with the condition "row count greater than 0", scheduled after the daily 06:00 job. The condition itself is tested in DuckDB. Whether a scheduled alert runs on Free Edition has not been confirmed in a workspace yet; if it is not available, run the query by hand from the SQL editor (a scheduled alert needs a full workspace). The bundle does not define an alert resource.

## Dashboard and Genie

Business users get two ways in: a published AI/BI dashboard for the regular view, and a Genie space for their own questions. Both read the same KPI definitions.

**One definition per KPI.** The metric view `sales_metrics` defines revenue, units sold, gross margin, margin %, average selling price and the share of revenue sold on promotion. These are defined once, on top of `gold_daily_sales`. Dashboards, Genie and ad hoc SQL query it with `MEASURE(revenue)`, so they cannot disagree.

**Dashboard “Retail sales and demand”** (thirteen datasets on three pages: Overview, Demand and stock, B2B). It is deployed from Git: the definition is `src/dashboards/retail_sales_demand.lvdash.json`, declared as the bundle resource `retail_dashboard`. `src/03_dashboard_queries.sql` documents the same thirteen queries, and a test fails when the two differ. Dataset queries use unqualified table names; the resource sets the default catalog and schema from the bundle variables `catalog` and `schema`, and the SQL warehouse comes from the variable `warehouse_id` (looked up by the name "Serverless Starter Warehouse"; override with `--var warehouse_id=<id>`). `databricks bundle deploy` creates and publishes it. The widgets are empty or show errors until `retail_daily` has run once.

**Edit loop.** Change the dashboard in the workspace UI, then export it with `databricks bundle generate dashboard --resource retail_dashboard --force` (or the UI export). Put the file back to the repository format: pretty-printed with 2-space indent, unqualified table names (no `workspace.retail_demo.`), bundle variables instead of ids. Mirror any query change into `src/03_dashboard_queries.sql`, run `pytest tests/test_dashboard_definition.py`, commit, open a pull request and deploy after review. The Git version wins: the next `bundle deploy` overwrites edits made in the UI.

| Widget | Shows |
| --- | --- |
| KPI counters | Revenue, units, gross margin and margin % for the last 30 days, with change vs. the previous 30 |
| Monthly revenue by category | Line chart, January 2025 onward: summer and December peaks per category |
| Store scorecard | Revenue, units, margin % and promotion share per store, plus revenue by region |
| Promotion lift | Extra units per discount level and category. In this data, a 30% discount lifts Snacks by about 130% but Dairy by about 55% |
| Actual vs. forecast | Last 12 weeks of actual units and the next 4 weeks of forecast, totalled across categories. The forecast line has a band between `units_low` and `units_high` (weekly sums of the daily 10th and 90th percentiles, so conservative). The standard line widget cannot draw the band, so the dashboard shows the actual, forecast and B2B lines and the dataset keeps `units_low` and `units_high` for a custom chart |
| Forecast watchlist | The 20 store–product pairs with the largest backtest error |
| Stock cover | Dataset 11: every store–product pair with stock, days of cover and suggested order, lowest cover first |

The B2B page uses the Odoo CRM tables:

| Widget | Shows |
| --- | --- |
| Open pipeline | Open opportunities, total and weighted value, by region and stage |
| Retail vs. B2B by quarter | Retail revenue as bars and new B2B monthly contract value as a line, filterable by region |
| B2B win rate | Win rate and average days to win, by industry and region |
| Lost reasons | Deals lost and their monthly value, by reason |
| Opportunity sentiment | Dataset 12: one row per opportunity the viewer may see, newest opened first, with its AI label or "no label" (F16) |
| Weekly at-risk customers (company-wide figures) | Dataset 13: one row per region with this week's digest, "Nothing at risk." or "No digest for this week yet." (F16) |

**Genie space “Retail sales assistant”** (`genie/genie_space_setup.md`). It covers the metric view, the gold tables (including the two CRM tables), the forecast and its accuracy table. Its instructions tell Genie that expected\_revenue is a monthly contract value and that retail revenue and B2B contract value must never be added together. It has instructions on business rules (USD, net revenue, summer months, how to read the error metrics), nine sample questions and one trusted SQL query. Typical questions: “Which 5 products grew the most in the last 3 months?” or “What is the forecast for Cola 2.25L at Cordoba Shopping over the next two weeks?”. Once published, the dashboard and the Genie space both show up for business users in Genie One.

## AI on CRM notes (F16)

Each opportunity description gets a sentiment label (positive, neutral or negative), and each region gets a weekly text about its five most at-risk customers (health level `low`, F10). **Nothing in this section has run in a workspace**: the widgets have not shown real AI output, and [gates](specs/017-ai-functions-crm-notes/gates.md) lists what is unverified, including whether Free Edition serves the model at all. It works only in `workspace.retail_demo`.

**Descriptions are sent to a hosted model.** The sample texts hold no personal data, but the notes of a real CRM may. The first 4,000 characters of each are sent; the description itself is never shown in the dashboard or copied to a gold table.

**How it works.** `ai_query` on `system.ai.meta-llama-3-3-70b-instruct` with temperature 0, `max_tokens` 300 and the project's own prompts. Results are stored in two Delta tables keyed by a fingerprint of the input and of the settings, so only new or changed items are paid for. A second run over unchanged data in the same week makes no call. Views show only results that match the current text, settings, week and region, and no view or dashboard query calls AI. The digest amounts are company-wide monthly contract values, also for a company with customers in several regions.

**Run order.** `retail_daily` does it after the access tasks: `crm_ai_setup` (`src/09_crm_ai_setup.sql`) → `crm_ai_grants` or `crm_ai_grants_open` (`src/09c_*.sql`), and `crm_ai` (`src/09b_crm_ai_fill.py`). No other task depends on them, and `crm_ai` fails only when every attempted call failed. A text whose answer is never accepted is retried on every run; if it is the only item left to do, that run fails until the description or the settings change. The schedule stays paused.

```bash
databricks bundle deploy --profile <name> [-t open]
databricks bundle run retail_daily --profile <name> [-t open]
```

**Running the fill alone.** After the job has run once, open `src/09b_crm_ai_fill.py` in the workspace and run it. It stops before changing anything when your identity does not see all regions (`retail-hq` in `enforced` mode). The fill also replaces the settings view and writes to the caches, and the grant notebooks give only `SELECT`, so run it as the owner of those objects or with equivalent privileges.

**Cost in calls.** One per distinct description text without a label, plus at most one per region and week. On the sample that is about 30 sentiment calls and at most 6 digest calls. Each run appends its counts (`sentiment_calls`, `digest_calls`, `reused`, `removed`, `failed`) to `crm_ai_run_log`.

**Changing the settings.** Edit the model, a parameter or a prompt between `-- settings begin` and `-- settings end` in `src/09_crm_ai_setup.sql` and deploy. The identifier `model_pin` is computed from those values. Once the setup task or the fill has run, results made with other settings are no longer shown, and the fill removes them **before** it makes any call, so do not change settings while calls are failing.

**A workspace that already ran the pipeline** does not read the edited sample file again (it keeps its name). After a run of `retail_daily` has copied it to the volume, fully refresh the raw opportunity table and run the job again:

```bash
databricks bundle run retail_pipeline --full-refresh table:bronze_odoo_crm_lead --profile <name> [-t open]
databricks bundle run retail_daily --profile <name> [-t open]
```

The refresh reloads only the files still in the volume. A fresh workspace needs none of this. For a live CRM, run `python odoo/odoo_extract.py --full --volume /Volumes/workspace/retail_demo/raw` once so that existing opportunities carry their description. A demo CRM seeded before F16 has none: recreate it.

**Offline demo.** No network or account; the answers are canned stand-ins, **not AI output**:

```bash
pip install -r requirements-dev.txt
python scripts/f16_local_demo.py
```

## Demand forecast

A single gradient-boosting model forecasts daily units for all 480 store–product pairs, 28 days ahead. Two companion models give a low and a high estimate (see Prediction intervals below). In the backtest it cuts the error by 13% against a seasonal-naive baseline, and by 29% on promotion days.

**Features.** Every sales-based feature looks back at least 28 days, so the same model scores any day in the next four weeks without feeding its own forecasts back in.

- **Past sales:** sales on the same weekday 4 to 7 weeks earlier and one year earlier, plus the average of the last 7 and 28 days, shifted back 28 days.
- **Calendar:** day of week, month, day of year, holiday flag and the pre-Christmas peak.
- **Planned promotions:** the discount for that day, known in advance from `dim_promotion`.
- **Store and product:** store, product, category, region and store format.

**Model.** A scikit-learn HistGradientBoostingRegressor with Poisson loss, wrapped in a Pipeline with its encoder (`src/forecast_lib.py`). It uses only standard scikit-learn classes, so Unity Catalog can register it and Model Serving can serve it without custom code.

**Backtest.** The model trains on data through 2 November 2026 and is tested on the last 28 days, 3–30 November 2026. The baseline averages the same weekday 4 to 7 weeks earlier.

| Metric | Model | Seasonal naive |
| --- | --- | --- |
| Daily WAPE (sum of absolute errors / sum of actual units) | 0.339 | 0.389 |
| Daily bias (positive = over-forecast) | −2.1% | −10.2% |
| WAPE on promotion days | 0.345 | 0.488 |
| Weekly WAPE per store and product | 0.144 | — |

Daily error stays high because the synthetic sales carry deliberate day-to-day noise. Weekly totals, the level at which replenishment is usually planned, are accurate to about 14%. Error per store–product ranges from 0.21 to 0.63 and is saved to `forecast_accuracy`, which feeds the dashboard's watchlist.

**MLflow and Unity Catalog.** The notebook `src/04_demand_forecast.py` logs the backtest parameters, metrics and per-pair error table to the MLflow experiment `retail-demand-forecast`. It then retrains on all history and registers the model as `workspace.retail_demo.demand_forecast` with the alias `champion`. Finally it writes the next 28 days (1–28 December 2026) to `gold_demand_forecast`, with the columns `forecast_p10` and `forecast_p90`. The forecast shows the pre-Christmas week as the peak, about 47% above the first week of December.

**Prediction intervals.** `forecast_p10` and `forecast_p90` are the 10th and 90th percentile of daily units, an 80% range: about 1 day in 10 should come in below the low estimate and 1 in 10 above the high one. They come from two more `HistGradientBoostingRegressor` models with quantile loss, trained on the same features. The bounds are rounded to one decimal and clipped around the point forecast, so `0 <= forecast_p10 <= forecast_units <= forecast_p90` always holds and the point forecast never changes. In the backtest the notebook logs `interval_coverage` (share of actual days inside the range, target 75% to 85%) and `interval_width_mean`; `forecast_accuracy` has `interval_coverage` and `mean_interval_width` per store and product. Weekly sums of daily bounds are wider than the true weekly range, so the dashboard band is conservative.

**Model registry.** Three Unity Catalog models, each with the alias `champion`: `demand_forecast` (expected value, unchanged), `demand_forecast_p10` and `demand_forecast_p90`. The three aliases move together, after the tables are written, gated by the point model's backtest WAPE. Each quantile version has the tags `quantile` and `paired_point_version` (the point model version it was trained with); look up the current models with `models:/<name>@champion`. Three plain scikit-learn models were chosen over one custom `pyfunc` returning three columns, so `demand_forecast@champion` stays exactly as consumers know it and every model serves with standard code. Training now fits six models per run (three in the backtest, three on all history); locally the backtest trio takes about 15 seconds. The run time in a workspace has not been measured yet.

**B2B contracts as known demand.** The retail models only learn from past point-of-sale sales, so they cannot know that a hotel contract starts next week. Won contracts from Odoo are added as a separate line, not as a model feature: the sales history holds no contract purchases, so a feature would always be zero in training and learn nothing. This is an additive data product. `forecast_units`, `forecast_p10` and `forecast_p90` stay exactly as the models produce them.

*Conversion rule.* For every won, active contract and every day from its start date onward:

`daily units = monthly value / average category price / days in that day's month`

- *Monthly value* is `expected_revenue` (USD a month). *Average category price* is the chain-wide units-weighted net price (`SUM(net_revenue) / SUM(units_sold)`) of the category over the last 90 days of sales, or the mean list price of the category when it had no recent sales.
- *Start date* is `x_contract_start`, or the close date when the field is empty (counted as `start_date_fallback` in `gold_b2b_quality`, the contract still contributes). Each day uses the length of its own month, so a span across a month boundary changes the daily figure.
- Contracts of one store and category on the same day add up. A contract has no end date: it counts until it is lost, archived or deleted in Odoo, from the next run. Open opportunities are not weighted in. USD only.
- *Worked example (check by hand):* a contract of USD 3,100 a month in a category averaging USD 2.50 a unit gives 3,100 / 2.50 / 31 = 40 units a day in December, and 3,100 / 2.50 / 30 = 41.3 units a day in November.
- *Contracts that cannot be used* give zero units and are counted per reason in `gold_b2b_quality`: `no_store`, `no_category`, `no_price`, `non_positive_value`, `no_start_date_and_no_close_date`, `multiple_store_tags`, `multiple_category_tags`.

*Tables.* `gold_b2b_contracts` (pipeline) holds the contracts. The notebook writes `gold_b2b_known_units` (store, category, day, `b2b_units`, `contract_count`, for the next 28 days and the 28 backtest days) and `gold_b2b_quality` (contracts per reason). `gold_demand_forecast` and its history gain `b2b_units` (the category units split over the store's products by their share of the last 90 days, one decimal) and `forecast_total = forecast_units + b2b_units`; old history rows keep NULL. The dashboard shows the B2B line as a separate series, and no query adds contract value to retail revenue.

*Backtest.* The notebook logs `wape_retail_only` and `wape_with_b2b` overall and for `no_contract_stores` and `contract_stores` (contracts known at the backtest cutoff). For stores without contracts the two are identical by construction, and the notebook asserts that no such row changes. For stores with contracts, WAPE gets worse in the sample, because the synthetic actuals contain no contract purchases while the forecast now includes them. The champion gate still uses the point model's retail WAPE only.

## Scoring the forecast from outside Databricks

F14 serves the demand forecast behind the endpoint `retail-demand-forecast`: you send a store, a product and a date, the server looks up the model inputs in an online feature store and answers with the forecast and its range. **Nothing in this section has run in a workspace**; `specs/014-model-serving-feature-store/gates.md` lists what is unverified, and whether Free Edition can do it at all is open.

### Calling it

Put the URL and a token in the root `.env` (never committed): `FORECAST_ENDPOINT_URL=https://<workspace>/serving-endpoints/retail-demand-forecast/invocations` and `FORECAST_ENDPOINT_TOKEN`. Only `retail-hq` and the scoring service principal may call the endpoint, and it is chain-wide: a caller can ask about any store.

```bash
FORECAST_ENDPOINT_URL=$(grep '^FORECAST_ENDPOINT_URL=' .env | cut -d= -f2-)
FORECAST_ENDPOINT_TOKEN=$(grep '^FORECAST_ENDPOINT_TOKEN=' .env | cut -d= -f2-)
curl -sS -X POST "$FORECAST_ENDPOINT_URL" \
  -H "Authorization: Bearer $FORECAST_ENDPOINT_TOKEN" -H 'Content-Type: application/json' \
  -d '{"dataframe_records": [{"store_id": "S04", "product_id": "P001", "sale_date": "2026-12-05"}]}'
# {"predictions": [{"forecast_units": ..., "p10": ..., "p90": ...}]}
```

A request has three string fields and nothing else. (Model Serving lets a caller override looked-up features; doing so changes only that caller's answer.) The server maps them to the table key by exact match:

| Request field | Table key |
| --- | --- |
| `store_id` | `store_id` |
| `product_id` | `product_id` |
| `sale_date` (`YYYY-MM-DD`) | `feature_date` |

**Dates accepted:** 56 days anchored on the last day with sales, not on today: the last 28 days with sales and the 28 days after them (with the committed sample data, 2026-11-03 to 2026-12-28). A future date answers the same numbers as `gold_demand_forecast`. A past date is **in-sample** (the champion was trained on it): it exercises the path and says nothing about accuracy, which stays in `forecast_accuracy`. The B2B line is not part of the answer.

**Errors** (never with a number; a request with several records fails as a whole):

| Case | Message starts with |
| --- | --- |
| missing field | the platform's schema error naming the field, or `missing field` |
| bad date | `sale_date must be YYYY-MM-DD` |
| outside the window | `feature date out of horizon` |
| unknown store or product, or no row | `no features for store_id, product_id, sale_date` |
| features differ from training | `feature schema differs from training` |
| no or invalid token | HTTP 401 or 403 |

**Cold start:** the endpoint scales to zero when idle. The first call after that is slow (target: under 10 s; a warm call under 2 s) and still succeeds; neither time is measured yet.

**Freshness commitment:** the online features are at most one daily run behind. Each `retail_daily` run rebuilds the table, publishes it and moves the endpoint. Between the publish and the endpoint update, and for as long as a failed deploy is not repeated, the endpoint answers with the **previous window**: a date that has just left it answers `no features ...`, and one that has just entered it is rejected as out of horizon.

### Is it current?

```sql
SELECT * FROM workspace.retail_demo.v_feature_freshness;
```

| Column | Meaning |
| --- | --- |
| `online_sales_date` | last sales day behind the published features; null if never published |
| `offline_sales_date` | latest day of `silver_sales`, in the reader's own regions |
| `lag_days` | days between the two |
| `unpublished_builds` | table builds newer than the published one |
| `endpoint_build_id` | build the endpoint was last verified against |
| `endpoint_matches_online` | that build is the published one |
| `is_current` | no lag, no unpublished build and the endpoint matches |

The view reports the window the endpoint serves, **not the champion**: a champion promoted by hand is not seen until the next deploy. After a failed publish, do not rely on the online copy: rerun it (`databricks bundle run retail_serving_refresh` from `serving/`). Whether a half-finished snapshot keeps the previous rows is not verified.

### Setting it up

Prerequisites, made by hand once: a named CLI profile (never `DEFAULT`); the **Lakebase project**, which F14 shares with F9 and does not create (`databricks postgres create-project retail-demo --profile <name>`; Free Edition allows one per account); two service principals, a publisher that is a member of `retail-hq` and a scoring one in no `retail-*` group; and the groups of "Access control". Run `scripts/f14_smoke_test.py` in the workspace first: it says whether publish, lookup and serving work at all.

One identity deploys both bundles and runs `retail_daily` (it owns the feature table, the logs and the champions):

```bash
pip install "databricks-sdk>=0.178"
python scripts/f14_setup.py --profile <name> --phase pre --publisher-principal <app-id> --scoring-principal <app-id>
databricks bundle deploy --profile <name> && databricks bundle run retail_daily --profile <name>
python scripts/f14_setup.py --profile <name> --phase post --publisher-principal <app-id> --scoring-principal <app-id>
cd serving
export BUNDLE_VAR_publisher_service_principal=<app-id> BUNDLE_VAR_scoring_service_principal=<app-id>
databricks bundle deploy --profile <name>
databricks bundle run retail_serving_refresh --profile <name>   # or wait for the next retail_daily
```

After a change to the served model's own code in `src/08b_publish_online_features.py` (the pyfunc wrapper, its error mapping or the lookup definition; the three library files are covered by a hash and redeploy by themselves), start the refresh with `databricks bundle run retail_serving_refresh --params force=true` from `serving/`: the notebook is not a file the hash can read.

The two `BUNDLE_VAR_*` variables have no defaults and the CLI does not keep values between commands, so keep them exported for every `databricks bundle` command in `serving/` (`deploy`, `run`, `destroy`); without them the command stops with "no value assigned to required variable".

`retail_daily` ends with `build_feature_table` and `refresh_serving`. Without the `serving/` bundle the last one does nothing, so the daily demo needs no Lakebase project.

**Changing the features.** The feature table is created once. After `FEATURES` in `forecast_lib.py` changes, drop `pos_forecast_features` and its online table (`w.feature_store.delete_online_table("workspace.feature_store.pos_forecast_features")`), add the column in `05c_apply_access.sql` (a test checks it), then run `retail_daily`. A recreated online table is a new object that has lost the endpoint's `SELECT` grant on it, so lookups would fail while the endpoint still shows Ready: finish with `databricks bundle run retail_serving_refresh --params force=true` (a new model version re-runs the permission setup), and the deploy ends with a real lookup that fails loudly if the grant is still missing. With `serving/` deployed, that run ends with `refresh_serving` failing once, because the publisher's `SELECT` grant went with the dropped table: this is expected. Run `scripts/f14_setup.py --phase post`, then `databricks bundle run retail_serving_refresh` from `serving/`.

**Removing it.** Delete the endpoint, the model `demand_forecast_serving`, the online table, the publisher's Postgres role and schema `feature_store`, then `databricks bundle destroy` in `serving/`. **Never delete the Lakebase project**: F9's data lives in it.

## Forecasts on the event stream (F14b)

With `ADAPTER_ENRICH_FORECAST=true` the point-of-sale adapter asks the forecast endpoint once per store, product and day
and publishes a [`retail.sales.forecast.v1`](contracts/events/retail.sales.forecast.v1.md) event beside each sale line.
`apps/forecast_demo/` is a one-form app that shows one prediction and its feature row. Off by default: the adapter then
behaves exactly as before. The forecast of a day is repeated on every line of that day, so **never sum it over events**.

**Only the local walkthrough has run**, against a stand-in that answers with the served model's request checks but a
simple rule instead of the model: its numbers say nothing about the forecast
(`specs/020-forecast-client/gates.md`).

### Local walkthrough

Needs Docker, a JDK 21 or newer and Python 3.11. The adapter and demo commands set `FORECAST_ENDPOINT_URL` to the
stand-in themselves: keep that, because a `.env` filled in for the real endpoint holds the workspace URL and only a value
set on the command wins over it.

```bash
docker compose -f docker-compose.kafka.yml up -d --wait   # creates both topics; rerun it on an older stack
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r apps/forecast_demo/requirements.txt
python apps/forecast_demo/standin.py                      # leave it running (port STANDIN_PORT, default 8077)

# second terminal: one day with forecasts, then read them
ADAPTER_ENRICH_FORECAST=true FORECAST_ENDPOINT_URL=http://127.0.0.1:8077/invocations \
  ADAPTER_FROM_DATE=2026-11-24 ADAPTER_TO_DATE=2026-11-24 scripts/run_adapter_local.sh
./gradlew :pos-adapter:printEvents --args='5 retail.sales.forecast.v1'

# the demo
. .venv/bin/activate
FORECAST_ENDPOINT_URL=http://127.0.0.1:8077/invocations streamlit run apps/forecast_demo/app.py
```

The demo makes one attempt and does not retry: after a timeout, 429 or 5xx, submit again. (The adapter does retry.)

### Against a workspace (NOT RUN)

Deploy F14, put `FORECAST_ENDPOINT_URL` and a short-lived `FORECAST_ENDPOINT_TOKEN` of the scoring service principal in
`.env`, and run the same adapter and demo commands **without** the `FORECAST_ENDPOINT_URL=` setting. For the feature row
the demo also needs `DATABRICKS_HOST`, `WAREHOUSE_ID` and `DATABRICKS_PROFILE` (a named profile of your own, never
`DEFAULT`, with `DATABRICKS_HOST` equal to its host); it reads the offline row of `pos_forecast_features`, which is not the row the endpoint looked up. The endpoint
is chain-wide: whoever holds the token can ask about any store. For Confluent Cloud see the
[adapter README](adapters/pos-adapter/README.md#confluent-cloud).

## How to run it

The whole example runs in about 45 minutes: Databricks Free Edition for the lakehouse, and Docker on a laptop for Odoo. Everything uses the catalog `workspace` that Free Edition creates. On a full workspace, replace it with a catalog you can write to.

**Accounts you need up front.** Track A (F1-F10) needs a Databricks Free Edition account only. Track B (F11-F17; see [docs/plan.md](docs/plan.md)) starts with F11, which runs on a local Docker stack and needs only Docker and a JDK 21 or newer (see "Running the stack locally"). A [Confluent Cloud](https://www.confluent.io/get-started/) account is optional and not free without conditions: a payment method is required to create resources, the trial ends after 30 days (the organization is then suspended unless a payment method is on file) and "first eCKU free" is unconfirmed. Sign up for [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition) before starting. Datadog is optional: Track B's F13 runs a committed local Prometheus + Grafana stack as the primary observability path, so you can skip the Datadog account unless you already have a paid plan and want to see the real-stack view.

**Databricks setup and sales data**

1. Sign up for [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition) and open the workspace.
2. Add this repository as a Git folder, or import its files. Keep `forecast_lib.py` next to the forecast notebook.
3. Run `src/00_setup.sql`: creates schema `retail_demo` and volume `raw`. Then create the groups of "Access control" and run `src/05_access_control.sql` as a member of `retail-hq`: the pipeline needs its functions. Without account groups ("Open access mode"), run `src/05_access_control_open.sql` instead. Skip both if you plan to use the bundle in step 13 — its `setup_schema` and access function tasks run these notebooks idempotently (the groups are still needed in `enforced` mode).
4. Run `src/01_generate_data.py`: writes about 13 MB of sales CSV files into the volume. Skip if you plan to use the bundle in step 13 — the `seed_data` task runs this notebook idempotently.

**Odoo CRM** (to skip it, upload the pre-extracted `data/odoo/` folders to `/Volumes/workspace/retail_demo/raw/odoo/`, or let the bundle do it — the `seed_odoo` task in step 13 copies them from the bundle workspace files on every run)

5. In `odoo/`, copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` and `ODOO_ADMIN_PASSWORD`, run `docker compose up -d`, then create the database and install the CRM app with `docker compose run --rm odoo odoo -d retail_crm -i crm --stop-after-init` (the database manager page is disabled and the port is bound to localhost). Open http://localhost:8069.
6. In Odoo, create an API key (avatar > My Preferences > Account Security > New API Key) and put it in `odoo/.env`.
7. Run `python odoo/seed_odoo_crm.py` to load the teams, 150 companies and 700 opportunities, with their category tags and contract start dates. It creates the date field `x_contract_start`, which needs an administrator API key (and developer mode on some editions); it stops with a message when it cannot.
8. Run `databricks auth login` once, then `python odoo/odoo_extract.py --volume /Volumes/workspace/retail_demo/raw`. Rerun the extract whenever you want fresh CRM data; only changes travel. On a workspace deployed from a real Odoo before F7, `dim_crm_customer.email` is NULL until a fresh extract re-ships res.partner: run the extract once with `--full` so every existing partner carries an email on the next pipeline run (`python odoo/odoo_extract.py --full --volume /Volumes/workspace/retail_demo/raw`).

**Pipeline, model, dashboard and Genie**

9. Create an ETL pipeline named `retail-demo-pipeline` (catalog `workspace`, schema `retail_demo`, serverless) with both `src/pipeline/retail_pipeline.sql` and `src/pipeline/crm_pipeline.sql` as source. Under Advanced, Configuration, add the keys `catalog` = `workspace` and `schema` = `retail_demo`: the SQL reads the volume paths from them (`/Volumes/${catalog}/${schema}/raw/`; the bundle sets them for you). Run it.
10. Run `src/02_metric_view.sql`, `src/04_demand_forecast.py`, `src/05_stock_cover.sql` and, then, `src/05c_apply_access.sql` (row filters and grants; `src/05c_apply_access_open.sql` in open access mode). For F16 run `src/09_crm_ai_setup.sql`, `src/09c_crm_ai_grants.sql` (or `src/09c_crm_ai_grants_open.sql`) and `src/09b_crm_ai_fill.py`.
11. Deploy the dashboard with `databricks bundle deploy` (it is part of the bundle, see "Dashboard and Genie"; on a workspace without the retail groups use `databricks bundle deploy -t open`, see "Open access mode"). It needs the tables of steps 9 and 10 to show data.
12. Create the Genie space following `genie/genie_space_setup.md`.
13. Optional: `databricks bundle deploy` with the included `databricks.yml` creates the pipeline and a daily job that chains `setup_schema` → `access_mode_check` → `access_functions` (or `access_functions_open`) → (`seed_data` + `seed_odoo`) → `refresh_pipeline` → (`demand_forecast` → `stock_cover`, and `metric_view`) → `apply_access` (or `apply_access_open`) → `build_feature_table` → `refresh_serving`, and beside it `crm_ai_setup` → (`crm_ai_grants` or `crm_ai_grants_open`, and `crm_ai`). On a fresh workspace with the groups in place, or with `access_mode=open`, this replaces steps 3, 4, the sample-Odoo upload in the CRM block, 9 and 10: `databricks bundle run retail_daily` takes it end-to-end. The end-to-end runs reported below were made before the access tasks were added.

Free Edition limits apply: one small SQL warehouse, serverless only, no outbound connections to private servers, and non-commercial use. The demo stays within them because it uses only synthetic data.

### First real-env dry-run — 2026-12-21

- **End-to-end runtime**: 5 min 10 s on Free Edition serverless (`setup_schema` + `seed_data` + `refresh_pipeline` + `demand_forecast`), the full chain post PRs #6 (F4), #7 (bundle self-seed) and #8 (F5).
- **F4 interval coverage**: `interval_coverage = 0.793` (target 0.75 – 0.85). Ordering invariant `0 <= forecast_p10 <= forecast_units <= forecast_p90` holds on every one of the 13 440 `gold_demand_forecast` rows.
- **F5 additive line**: `forecast_total = forecast_units + b2b_units` holds on every row with `b2b_units >= 0`; 332 won contracts loaded (100% usable), 169 630 B2B units spread across all 12 stores (the sample seed places contracts in every store, so every `(store, product, day)` row of the forecast horizon carries a non-zero B2B slice — not a bug, see plan Decision 3).
- **F5 backtest caveat confirmed**: `wape_retail_only_contract_stores = 0.339`, `wape_with_b2b_contract_stores = 0.689`. The sample actuals exclude contract purchases, so adding B2B to the retail baseline for contract stores makes it worse by construction (`specs/005-b2b-known-demand/plan.md` Risks).
- **Registry aliases** (quickstart step 5): `demand_forecast@champion → v1` (`backtest_wape=0.339280`), `demand_forecast_p10@champion → v1` (`paired_point_version=1`, `quantile=0.1`), `demand_forecast_p90@champion → v1` (`paired_point_version=1`, `quantile=0.9`).

Closes the deferred task from F4 (`specs/004-forecast-prediction-intervals/tasks.md` T026).

**Known follow-ups surfaced by this dry-run** (not in scope for F4):

- The `demand_forecast` notebook reports SUCCESS but does not set the three `@champion` aliases on a fresh workspace (version tags are set, then the promotion block silently no-ops; the aliases in this dry-run were set via the UC alias API after the fact). Likely a Free-Edition / serverless-job quirk around `MlflowClient().set_registered_model_alias` on first run. **Closed by PR #11** (`fix/champion-alias-promotion`): the notebook now sets `@champion` through the UC alias REST API directly and verifies it stuck.
- The bundle self-seeds schema, volume and sales CSVs (PR #7), but the CRM pipeline (F3 + F5) also reads `/Volumes/workspace/retail_demo/raw/odoo/<model>/` and `/Volumes/.../odoo/ids_*/`; on a fresh workspace those remain empty and the bundle run fails in `refresh_pipeline`. The dry-run worked around it by uploading `data/odoo/` and synthesising `ids_crm_lead/`, `ids_res_partner/` snapshots. **Closed by PR #10** (`fix/bundle-crm-seed`): new `seed_odoo` task in the bundle, parallel to `seed_data`, copies `data/odoo/` into the volume and synthesises the two id snapshots from the just-uploaded CRM JSONL.

### Follow-up dry-run — 2026-12-21

After PR #10 and PR #11 merged, the two manual workarounds were removed from the workspace (the two `ids_*/` folders deleted, `@champion` cleared on all three models) and `databricks bundle run retail_daily --target dev` was re-run to prove the full chain reaches green without any hand-holding.

- **End-to-end runtime**: 5 min 36 s with the four seed/forecast tasks plus `refresh_pipeline` (`seed_data` and `seed_odoo` fan out from `setup_schema` in parallel, so the extra task adds ~25 s).
- **F4 gates preserved**: `interval_coverage = 0.793` on the backtest, ordering invariant still holds on every one of the 13 440 forecast rows.
- **`@champion` set by the notebook** (PR #11): `demand_forecast@champion → v2` with `backtest_wape=0.339280`, `demand_forecast_p10@champion → v2` and `demand_forecast_p90@champion → v2` with matching `paired_point_version=2`. No post-run API call needed.
- **CRM volume seeded by the bundle** (PR #10): `seed_odoo` recreated `ids_crm_lead/crm_lead_ids_seed.jsonl` and `ids_res_partner/res_partner_ids_seed.jsonl`, and overwrote the eight Odoo model folders in place; `refresh_pipeline` resolved every bronze/dim CRM flow.

With both follow-ups closed, a fresh clone against a fresh workspace now goes from `databricks bundle deploy --target dev` to `databricks bundle run retail_daily --target dev` to a populated gold layer with no intermediate step.

### F6 + F8 dry-run — 2026-12-21

After F6 (inventory + stock cover) and F8 (dashboard as code) merged, the bundle was redeployed against the same workspace and `databricks bundle run retail_daily --target dev` ran end-to-end with the new `stock_cover` task. The eleven dashboard datasets were loaded in Databricks SQL afterwards. Closes `specs/006-inventory-stock-cover/tasks.md` T021 and `specs/007-dashboard-as-code/tasks.md` T011, T013 and T025.

- **End-to-end runtime**: 5 min 26 s on Free Edition serverless. Five tasks: `setup_schema` → (`seed_data`, `seed_odoo`) → `refresh_pipeline` → `demand_forecast` → `stock_cover`.
- **F6 shape (SC-003)**: `gold_stock_cover` holds exactly 480 rows and 480 unique `(store_id, product_id)` pairs at the latest inventory date (12 stores × 40 products). At-risk rows present with sensible `suggested_order_units`: S08/P009 cover 0.0 suggested 553; S05/P038 cover 0.0 suggested 335; S05/P006, S06/P003 and S02/P028 also in stock-out with populated orders.
- **F4 ordering invariant** still holds across all 13 440 `gold_demand_forecast` rows, and **F5 additive line** `forecast_total = forecast_units + b2b_units` holds across every row with `b2b_units >= 0`. Zero bad rows on both.
- **Dashboard (F8)**: deployed through the bundle resource `retail_dashboard`, catalog `workspace`, schema `retail_demo`. All eleven widgets render end-to-end. The 11th dataset `stock_cover` orders `cover_days` ASC NULLs last; at-risk rows surface first.

**Known follow-ups surfaced by this dry-run** (not in scope for F6 or F8):

- **Metric view not in the bundle.** `src/02_metric_view.sql` creates `sales_metrics`, read by three dashboard widgets, but no bundle job task runs it on deploy. A fresh workspace hits "[TABLE_OR_VIEW_NOT_FOUND] sales_metrics" until someone runs that notebook by hand (the dry-run used the SQL statement API with the warehouse). Fix: add `setup_metric_view` task to `databricks.yml` between `refresh_pipeline` and `demand_forecast`, analogous to the `seed_odoo` task added by PR #10 and the champion-alias fix in PR #11. Open as a follow-up PR.
- **Stock cover table needs a `retail_daily` run after bundle deploy.** The `stock_cover` task only runs through the full job, so a deploy alone does not populate `gold_stock_cover` and the dashboard shows "[TABLE_OR_VIEW_NOT_FOUND] gold_stock_cover" until `databricks bundle run retail_daily --target dev` runs at least once. This is how every notebook table behaves today and is noted in the dashboard section rather than fixed.

### F7, F9, F10 — not deployed on Free Edition

After F7, F9 and F10 merged, a bundle redeploy to the same Free Edition workspace was attempted and stopped at G1. The function `is_account_group_member` only recognises account-level groups, and Free Edition exposes no API (CLI, REST or UI) to create them; `databricks groups create` makes `WorkspaceGroup` entries, which the function does not see (confirmed on 2026-12-22: `is_account_group_member('users')` returns `false` for an admin that belongs to `users`). On a redeploy in `enforced` mode, `access_functions` would fail its first assert and stop `retail_daily` before any downstream task ran. The pre-F7 bundle (six tasks: `setup_schema` → (`seed_data` + `seed_odoo`) → `refresh_pipeline` → `demand_forecast` → `stock_cover`) stays live in this workspace; F7, F9 and F10 are merged in `main` but platform-unverified until the deploy moves to a Standard, Premium or Enterprise workspace. Evidence and next steps live in `specs/008-region-row-filters/gates.md` ("G1 attempted on Free Edition"), with cross-references from F9's and F10's `gates.md`.

F7b added `access_mode=open` (see "Open access mode"), in which a redeploy no longer stops at `access_functions`. It restricts nothing and has not been run, so the statement above stands: F7, F9 and F10 are platform-unverified.

## Running the stack locally

The point-of-sale adapter (F11) replays `data/sales/` as basket-line events on a Kafka topic, with a schema registry, all on your laptop:

```bash
docker compose -f docker-compose.kafka.yml up -d --wait
./gradlew :pos-adapter:bootRun
```

[`adapters/pos-adapter/README.md`](adapters/pos-adapter/README.md) covers consuming the events, the configuration, changing the event contract and publishing to Confluent Cloud (not yet run against a cloud cluster). The next section ingests these events.

## Streaming ingest (F12)

Spark reads the topic `retail.sales.line.v1` and appends one row per Kafka record to a table `bronze_sales_stream`, which is then checked against the daily batch. Gold tables, the forecast and the dashboard are not fed from the stream: the batch stays the system of record.

There are two paths. **The local one is the accepted tutorial path.** The workspace one is written but **has not been run** in a workspace or against Confluent Cloud (see [gates](specs/012-spark-stream-ingest/gates.md)).

### Local

**Prerequisites:** Docker (with Compose), Python 3.11 or newer, `make`, and a JDK **17, 21 or 25.0.3 or newer 25** in `JAVA_HOME` (Spark does not run on 27; 21 or 25 also serve the adapter). Run everything from the repository root.

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-stream.txt
export JAVA_HOME=<path to the JDK>                    # macOS: $(/usr/libexec/java_home -v 25)
docker compose -f docker-compose.kafka.yml up -d --wait
make f12-local                                        # terminal 1: stays running, Ctrl+C stops it
```

```bash
# terminal 2 (same venv and JAVA_HOME): publish one business day, then check it
ADAPTER_FROM_DATE=2026-11-26 ADAPTER_TO_DATE=2026-11-26 ./gradlew :pos-adapter:bootRun
# wait until terminal 1 logs "batch N done, ... rows in the table" (about 30 seconds after publishing)
make f12-reconcile                                    # rows in the table, then batch against stream: expect 0 bad rows
make f12-lag                                          # age of the newest processed record, records waiting
```

- The **first run downloads jars** (about 100 MB, into `tmp/stream/ivy`) before the ingest logs `reading topic`, which can take a few minutes; later runs need no network. Events published meanwhile are read once it starts.
- Data, checkpoint and `status.json` are under `tmp/stream` (ignored by git; `STREAM_DIR` moves it).
- **Busy port 8081 or 9092:** export the variables of [the adapter README](adapters/pos-adapter/README.md) (`KAFKA_PORT`, `SCHEMA_REGISTRY_PORT`, `KAFKA_BOOTSTRAP_SERVERS`, `SCHEMA_REGISTRY_URL`) in **both** terminals.
- The table is at `tmp/stream/bronze_sales_stream`. A record that cannot be decoded is kept there with `decode_error` and `raw_value`; it does not stop the stream, and `make f12-reconcile` counts such rows. A registry that does not answer does stop it (exit 1), without advancing.
- `make f12-reconcile` runs the same `SELECT` as the workspace view, over the local table and `data/sales/`. Only days with events are compared, so a partly published day shows as bad. Keep one adapter seed per topic: another seed makes new basket ids and the day is counted twice.
- `make f12-lag` prints one JSON object ([contract](specs/012-spark-stream-ingest/contracts/lag.md)). The age also grows when nothing is being published; `records_waiting` tells the two apart.
- **Reset** with `make f12-reset` (table, checkpoint and status; the jars stay). Do it after every `docker compose down`: the ingest stops with `data loss` when the topic no longer holds its stored position, and a recreated topic whose offsets have already passed that position may not be noticed.
- `make f12-it` runs the integration test (stack up, same venv plus `pip install -r requirements-test.txt`).
- Plaintext or authenticated is chosen from the environment or `.env`, with the adapter's variable names.

### Workspace (not run)

A continuous serverless Lakeflow pipeline, `retail_stream_pipeline`, reads Confluent Cloud into `<catalog>.<schema>.bronze_sales_stream`; it is in its own bundle, [`stream/databricks.yml`](stream/databricks.yml), so the daily demo does not need it. **None of the steps below has been run**; correct them on first use. Whether Free Edition can reach Confluent Cloud, and accepts a continuous pipeline and a service principal as `run_as`, is not known yet.

1. **Confluent Cloud** (administrator, once; see also [the adapter README](adapters/pos-adapter/README.md) for the cluster and topic):

   ```bash
   confluent kafka topic update retail.sales.line.v1 --config message.timestamp.type=LogAppendTime
   confluent iam service-account create retail-stream-ingest --description "Stream ingest, read only"
   confluent kafka acl create --allow --service-account <sa-id> --operations read,describe --topic retail.sales.line.v1
   confluent kafka acl create --allow --service-account <sa-id> --operations read --consumer-group spark-kafka- --prefix
   confluent iam rbac role-binding create --principal User:<sa-id> --role DeveloperRead \
     --resource Subject:retail.sales.line.v1-value --environment <env-id> --schema-registry-cluster <lsrc-id>
   ```

   Then create one Kafka and one Schema Registry API key for that account.

2. **Service principal**, used by nothing else, and its secrets. The person deploying needs the role to use it.

   ```sql
   GRANT USE CATALOG ON CATALOG workspace TO `<application-id>`;
   GRANT USE SCHEMA, CREATE TABLE ON SCHEMA workspace.retail_demo TO `<application-id>`;
   ```

   ```bash
   databricks secrets create-scope retail_stream
   for key in kafka_bootstrap_servers kafka_api_key kafka_api_secret \
              schema_registry_url schema_registry_api_key schema_registry_api_secret; do
     databricks secrets put-secret retail_stream "$key"     # prompts for the value
   done
   databricks secrets put-acl retail_stream <application-id> READ
   ```

   The pipeline creates and therefore owns the table (ownership also allows dropping it).

3. **Deploy and start**, after the main bundle has run once (groups, F7 functions, `dim_store`, `silver_sales`):

   ```bash
   export BUNDLE_VAR_stream_service_principal=<application-id>
   (cd stream && databricks bundle deploy)
   make f12-start-stream
   (cd stream && databricks bundle run stream_reconciliation)     # once the table exists
   make f12-lag SOURCE=workspace WAREHOUSE_ID=<id>
   ```

   `stream_reconciliation` creates `v_sales_batch_vs_stream` (region-filtered), and `v_stream_reconciliation_health` and `v_sales_stream_status`, which have no store rows and are granted to the seven retail groups ([access matrix](specs/008-region-row-filters/contracts/access-matrix.md), "On-demand stream views"). Run it as the identity that deploys and runs `retail_daily` (owner of the schema, `silver_sales` and `dim_store`), in `retail-hq`; another identity needs `USE CATALOG`, `USE SCHEMA`, `CREATE TABLE` on the schema, `SELECT` on `silver_sales` and `dim_store`, and `MANAGE` plus `SELECT` on `bronze_sales_stream`. The lag command needs a login in one of the retail groups, and the cloud Kafka variables in `.env` for `records_waiting`.

**Stop the stream before every `retail_daily` run and start it afterwards.** Free Edition allows one active pipeline per type, so the batch refresh may not be able to start while the stream runs:

```bash
make f12-stop-stream
databricks bundle run retail_daily
make f12-start-stream
```

The restarted stream reads what was published meanwhile, as long as the topic still holds it (7 days by default). If the daily job is unpaused, this is a manual step around its schedule. **Stop the stream when a demo ends**: a continuous pipeline uses the daily compute quota, and exceeding it stops all compute for the day. A deploy may start a continuous pipeline by itself.

## F13 observability

Watch the pipeline on your laptop: Prometheus, Grafana, Alertmanager, a mock webhook receiver and a lag exporter, with no workspace account. Details, ports and Linux notes: [`observability/local/README.md`](observability/local/README.md).

**Prerequisites:** those of the F12 local path above, with the F11 stack and `make f12-local` running.

```bash
cp observability/local/.env.example observability/local/.env    # set the two passwords
docker compose -f observability/local/compose.yml up -d
make f13-backfill                                                # one paced day, about a minute
```

Open `http://localhost:3000` (`GRAFANA_PORT`): the dashboard shows the adapter's publish rate and the consumer offset age, with records waiting, the reconciliation difference (needs a workspace) and the collection status below. `make` calls `python`; pass `PYTHON=.venv/bin/python` if yours is elsewhere.

**Alert demo** (about ten minutes, one command):

```bash
make f13-alert-demo
docker compose -f observability/local/compose.yml logs webhook     # the firing and resolved notifications
```

It publishes a day, stops the consumer (`pkill -f src/01b_stream_ingest.py`), publishes unread events, waits six minutes while `retail_stream_lag_exceeds_5m` fires (offset age above 300 s) and reaches the receiver, publishes again, restarts the consumer in the background (log in `tmp/f13-consumer.log`) and waits for the alert to resolve. If you interrupt it, restart the consumer with `make f12-local`. The alert looks at offset age only, so it also fires whenever nothing has been published for 5 minutes. The demo refuses to run while the root `.env` holds Confluent Cloud settings.

**Workspace source (not run).** With the credentials of a dedicated service principal, `retail-stream-observer` (in no retail group), the exporter can read the workspace lag and the reconciliation difference, and `make f13-alert-demo LAG_SOURCE=workspace` drives the workspace stream; run `make f13-restart-exporter LAG_SOURCE=workspace` first. Setup is in [quickstart.md](specs/013-observability-core/quickstart.md), section "Workspace": create the principal, deploy `stream/`, run `stream_reconciliation` (`01c`) and then `grant_observer` (`01d`), and run `grant_observer` again whenever `01c` ran. The exporter's queries use the warehouse quota (lag every 60 s, reconciliation every 15 minutes), so stop the stack after a demo. **None of this has been run** ([gates](specs/013-observability-core/gates.md)).

Stop it with `docker compose -f observability/local/compose.yml down`. If the Kafka topic was lost (`docker compose -f docker-compose.kafka.yml down`, or the broker container was recreated), run `make f12-reset` before `make f12-local`. On a Linux engine set `ADAPTER_METRICS_ADDRESS` and `KAFKA_DOCKER_BIND` to the Docker bridge address (not tested).

## Optional observability extensions (F13b)

One setting, `OBSERVABILITY_EXT`, adds logs and traces to the F13 stack: `local` shows them in Grafana (Loki, Tempo;
Docker only, no account), `datadog` sends them with metrics to Datadog. The default, `none`, changes nothing.

```bash
make f13b-up OBSERVABILITY_EXT=local
OBSERVABILITY_EXT=local make f13-backfill     # then http://localhost:3000/d/retail-signals
make f13b-down
```

Details: [`observability/local/README.md`](observability/local/README.md) and
[`observability/datadog/README.md`](observability/datadog/README.md). Only the local path and offline checks were run;
nothing was run against a Datadog account or a workspace.

## Ask the catalog (F15)

A search box over the 40 products: type "productos para desayuno" and see the ten best matches with a score and a "why?" expander. **Nothing in this section has run in a workspace**; [gates](specs/015-vector-search-catalog/gates.md) lists what is unverified, and whether Free Edition offers managed Vector Search at all is open.

Each product becomes one text, `product name + category + description` (the sample data has no description yet, so name and category), built by the marked SELECT in `src/07_catalog_documents.sql`. Only those fields are searched: words about margin, price or region filter nothing.

There are three paths, chosen by `CATALOG_SEARCH_MODE` in `apps/catalog_search/.env`:

| Mode | What answers | Needs |
| --- | --- | --- |
| `offline` (default) | A word-overlap demo over `data/products/products.csv`. Labelled "offline demo (word overlap, not semantic)" on screen; it shows the app and its rules, not meaning-based search, and it never answers a gate. | nothing |
| `index` | The managed Vector Search index `dim_product_catalog_index`, built from `dim_product_catalog` with managed embeddings. | Vector Search on the workspace, a named profile |
| `fallback` | One vector per product in `dim_product_embedding` (made with `ai_query`), ranked by cosine similarity in memory. | an embedding endpoint, a SQL warehouse, a named profile |

**Run order.** `src/05c_apply_access.sql` creates and grants the two new tables (run it with the access step as usual). Then run the notebook `src/07_catalog_vector_index.py` **by hand**, with the widget `mode=index` or `mode=fallback`; it is not a job task, so `retail_daily` never depends on it. Run `scripts/f15_smoke_test.py` first to learn whether the managed index works at all. Re-running either mode is safe.

**Start the app.** `pip install -r apps/catalog_search/requirements.txt`, `cd apps/catalog_search`, `cp .env.example .env` (leave the mode at `offline` to try it without a workspace), `streamlit run app.py`. Never use the `DEFAULT` profile. In `index` and `fallback` modes the app queries with the signed-in user's own token.

**What the fallback lacks.** It is a lesson about embeddings, not a Vector Search replacement: no managed index sync (re-run the notebook after the products change), no approximate retrieval (it compares the query with every vector), no filtering, no serving endpoint and no access-rule propagation.

**Access rules.** The product tables are chain-wide, granted to the seven groups like `dim_product`. Whether row-level rules reach the search results has not been checked end to end as a non-admin user (gate V4), so nothing here says they do.

**Things to know before relying on it.** (1) `05c` stops the `apply_access` task of `retail_daily` when `dim_product_catalog` has rows but not one per product in `dim_product` (it passes when the table is empty): if the product list changes, rerun `07_catalog_vector_index.py` before the next daily run. (2) In `fallback` mode the app sends the typed text to the SQL warehouse as a parameter of `ai_query`, so the warehouse's own query history may keep it; the app itself writes no log. (3) After `index.sync()` the notebook waits for the index to be ready at once, and whether the status flips to "not ready" fast enough for that wait to be meaningful has not been observed (gate U9).

## Reading lineage

What would a change to one table affect? Unity Catalog records which object was read to write which other object, and by what. **Nothing in this section has run in a workspace**, and whether Free Edition offers the lineage record is unknown ([gates](specs/018-uc-lineage-walkthrough/gates.md)).

**How to run it.** Import or open `src/10_lineage_walkthrough.sql`, attach a SQL warehouse and run its three queries: (a) everything downstream of `bronze_sales_stream`, (b) everything upstream of `gold_daily_sales` with what wrote each step, (c) the change impact of `dim_product`. It only reads the lineage record. The permission it needs exposes the lineage of the whole metastore, and an administrator has to grant it. Without the permission, follow the Catalog Explorer recipe. Both, and the smoke test to run first, are in [docs/lineage/README.md](docs/lineage/README.md).

### What lineage covers and doesn't

Lineage is per object and per run, never per row: nobody traces an individual sale. An empty result means "not recorded", never "nothing depends on this". The record keeps history for about a year, and it is lost when an object is renamed, so check when each step was last seen.

Dashboards, Genie spaces and models are not guaranteed to appear, and nothing here is known to be recorded until a run shows it. The queries cannot tell a Genie space read apart from another read.

**Real dependencies the record is expected to miss**, so check them by hand before a change: the forecast outputs (`gold_demand_forecast` and its history, `forecast_accuracy`, `gold_b2b_known_units`, `gold_b2b_quality`), `pos_forecast_features`, the registered models and, through the forecast, `gold_forecast_approved` (the approved lines of the forecast review app) and part of `gold_stock_cover`.

### The Kafka boundary

Lineage does not record automatically that the topic `retail.sales.line.v1` feeds `bronze_sales_stream`: a recorded chain begins no earlier than that table. The step is written down by hand next to the event contract, in [contracts/events/retail.sales.line.v1.md](contracts/events/retail.sales.line.v1.md). The stream does not feed `gold_daily_sales`: the gold tables are fed by the batch files only, and the stream table is read by the reconciliation views.

### Streaming step and batch extract step

Topic → `bronze_sales_stream` is a continuous consumer of an event contract: a schema change reaches it as soon as the producer publishes. Odoo → volume is a scheduled extract (`odoo/odoo_extract.py`, with a watermark) that pushes files in from outside. Neither source is recorded automatically: a recorded batch chain is expected to start at the file ingest, a stream chain at `bronze_sales_stream`.

### Access modes

The permission and the queries are the same in both modes. `open` mode has **no regional access control**. What differs for a walker: `dim_product` is granted to the seven retail groups (`enforced`) or to `account users` (`open`), and `dim_store` and `gold_daily_sales` rows are filtered only in `enforced`. In either mode `01c_stream_reconciliation.sql` grants to `retail-hq` first, so without that group it is expected to stop before creating a view, and query (a) is then empty; all seven groups are needed for it to create all four views.

## Files and next steps

The code and data in this repository:

| Path | What it is |
| --- | --- |
| src/00\_setup.sql | Notebook: schema and volume |
| src/01\_generate\_data.py | Notebook: synthetic sales data generator (also runs locally) |
| src/pipeline/retail\_pipeline.sql | Lakeflow pipeline, sales part: bronze, silver, gold |
| src/pipeline/crm\_pipeline.sql | Lakeflow pipeline, Odoo CRM part: bronze, silver, gold |
| src/02\_metric\_view.sql | Notebook: metric view sales\_metrics |
| src/03\_dashboard\_queries.sql | Thirteen dashboard datasets, with the widget for each (documentation; kept in sync with the JSON by a test) |
| src/dashboards/retail\_sales\_demand.lvdash.json | The deployed dashboard definition (bundle resource `retail_dashboard`) |
| tests/test\_dashboard\_definition.py | CI check of the dashboard file and its consistency with the query file |
| src/05\_stock\_cover.sql, src/05b\_low\_cover\_alert.sql | Notebook: views replenishment\_params and gold\_stock_cover; the low-cover alert query |
| apps/forecast\_review/ | Forecast review and approval app (not yet a bundle resource) |
| apps/catalog\_search/, src/07\_catalog\_vector\_index.py, src/07\_catalog\_documents.sql, src/catalog\_search\_lib.py, scripts/f15\_smoke\_test.py | Ask the catalog: Streamlit search app, notebook (index or fallback vectors), text rule, library and workspace smoke test (not run yet) |
| src/06\_sync\_approvals.py, src/approval\_sync\_lib.py | Notebook and SQL: copy approved lines to gold\_forecast\_approved |
| src/04\_demand\_forecast.py | Notebook: backtest, MLflow, Unity Catalog registration, 28-day forecast |
| src/05\_access\_control.sql, src/05c\_apply\_access.sql | Notebooks: row filter and mask functions; filters on notebook tables, completeness checks and grants |
| src/05\_access\_mode\_check.sql, src/05\_access\_control\_open.sql, src/05c\_apply\_access\_open.sql | Notebooks: open access mode (no regional access control, not run yet) |
| src/09\_crm\_ai\_setup.sql, src/09b\_crm\_ai\_fill.py, src/09c\_crm\_ai\_grants.sql, src/09c\_crm\_ai\_grants\_open.sql, src/crm\_ai\_lib.py | AI on CRM notes: caches, settings and views, the fill and its logic, grants per access mode (not run yet) |
| scripts/f16\_local\_demo.py, scripts/f16\_smoke\_test.py | Offline demo of the AI fill with canned answers; workspace smoke test of the model call (not run yet) |
| src/10\_lineage\_walkthrough.sql, docs/lineage/, contracts/events/retail.sales.line.v1.md | Lineage walkthrough: three queries over the lineage record, the Catalog Explorer recipe and the manual Kafka step (not run yet) |
| src/forecast\_lib.py | Feature and model code, and the B2B contract-to-units helpers |
| src/08\_build\_feature\_table.py, src/08b\_publish\_online\_features.py, src/08c\_trigger\_serving\_refresh.py, src/serving\_lib.py | Serving feature table, online publish and endpoint deploy, daily trigger, and their logic (not run yet) |
| serving/, scripts/f14\_setup.py, scripts/f14\_smoke\_test.py | Serving bundle, one-time admin setup and workspace smoke test (not run yet) |
| adapters/pos-adapter/ | Spring Boot point-of-sale adapter publishing sales line events to Kafka (Gradle, root `settings.gradle`) |
| contracts/events/ | Canonical event contracts: Avro, with a JSON Schema copy |
| docker-compose.kafka.yml | Local Kafka broker and schema registry |
| src/01b\_stream\_ingest.py, src/stream\_\*.py, Makefile | Local stream ingest, its decoder, local reconciliation and lag |
| src/pipeline/retail\_stream\_pipeline.py, src/01c\_stream\_reconciliation.sql, stream/ | Workspace stream pipeline, reconciliation views and their bundle (not run yet) |
| src/generate\_data\_lib.py | Generator logic, imported by the notebook and the tests |
| odoo/docker-compose.yml | Odoo 19 Community and PostgreSQL 16 |
| odoo/seed\_odoo\_crm.py | Loads synthetic B2B CRM data into Odoo through the JSON-2 API |
| odoo/odoo\_extract.py, odoo/odoo\_client.py | Incremental extract to JSON Lines and upload to the volume |
| odoo/odoo\_writeback.py, odoo/setup\_writeback.py | Write the customer health score back to Odoo as contact tags; one-time setup of the tags, group and rights |
| genie/genie\_space\_setup.md | Genie space tables, instructions and sample questions |
| databricks.yml | Optional bundle: pipeline with both source files and a daily job |
| data/ | Pre-generated sales and inventory CSV files and an Odoo CRM extract |
| tests/, pyproject.toml, requirements-\*.txt | Test suite, fixtures and lint configuration |
| .github/workflows/ci.yml | CI: lint, tests and bundle validation on every pull request |

**Checks.** Every pull request runs `lint`, `test` and `bundle-validate` in GitHub Actions. To run them locally, and to set up the workspace token and branch protection, see [CONTRIBUTING.md](CONTRIBUTING.md).

**Tested so far.** The data generator, forecast code and MLflow flow ran locally. The Odoo scripts ran against an Odoo 19.0 Community server, including an incremental extract after an opportunity was marked won. The pipeline and dashboard SQL was checked with DuckDB on the same files and parsed for Databricks syntax, but has not yet run in a Databricks workspace.

To turn this into a real pilot:

- **Sales source:** replace the CSV files with the point-of-sale database through Lakeflow Connect, keeping the same silver and gold tables.
- **Odoo at scale:** ingest Odoo's PostgreSQL database directly with the Lakeflow Connect PostgreSQL connector (Public Preview, change data capture). That needs network access from Databricks to the database and mapping Odoo's internal tables; the API extract avoids both.
- **Schedule the extract:** run `odoo_extract.py` as a Lakeflow Job task in a workspace that can reach Odoo, instead of from a laptop.
- **Access control:** run the platform checks and the acceptance run of the region-based access (see "Access control"); restrict who can write the data and manage the groups.
- **Close the loop:** serve the model through Model Serving, or show the forecast in a Databricks App where planners adjust and approve orders.
