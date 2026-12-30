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

Store sales arrive as CSV files, and Odoo CRM records arrive as JSON Lines files written by an incremental extract. Both land in the same Unity Catalog volume. One Lakeflow pipeline refines them into bronze, silver and gold tables, where CRM opportunities are joined with stores and their sales. The gold tables and the metric view feed the dashboard and Genie. The forecast notebook trains on silver sales and writes its forecast back as a gold table. Daily store inventory arrives next to the sales files and becomes days of cover and a suggested order per store and product. A daily job runs the pipeline, then the forecast, then the pipeline again for stock cover, and Unity Catalog governs every step.

## Data model

The synthetic chain has 12 stores in 6 regions of Argentina and 40 products in 5 categories, with daily sales from 1 January 2025 to 30 November 2026: 335,520 rows, about 41 million USD of revenue. Prices are in USD to keep the example free of inflation effects.

| Source file | Rows | Key columns |
| --- | --- | --- |
| stores.csv | 12 | store\_id, store\_name, city, region, store\_format (Street, Mall, Outlet), size\_sqm, open\_date |
| products.csv | 40 | product\_id, product\_name, category, brand, unit\_price, unit\_cost |
| promotions.csv | 192 | promo\_id, product\_id, region (empty = chain-wide), start\_date, end\_date, discount\_pct |
| sales\_YYYY\_MM.csv (23 files) | 335,520 | sale\_date, store\_id, product\_id, units\_sold, unit\_price, discount\_pct, net\_revenue |
| inventory\_YYYY\_MM.csv.gz (23 files) | 335,520 | stock\_date, store\_id, product\_id, opening\_stock, units\_received, units\_sold, closing\_stock, is\_stockout |

The generator builds in realistic patterns so the dashboard and the model have something to find:

- **Weekly cycle**: Saturday sells about 50% more than Monday.
- **Southern Hemisphere summer**: beverages peak in January, sunscreen swings strongly, and the coastal store (Mar del Plata) gains up to 45% in summer.
- **Calendar**: national holidays lower traffic, and 15–24 December is a pre-Christmas peak.
- **Growth**: 4% to 13% a year, depending on the region.
- **Promotions**: lift depends on the discount and the category. Promotions are planned through 28 December 2026, so the forecast can use them.
- **Bad rows on purpose**: 167 rows without a store and 168 with negative units, for the pipeline's quality rules to catch.
- **Stock and stock-outs**: each store receives each product on its own fixed delivery cycle of 2 to 7 days. About 1% of days are recorded stock-outs (`is_stockout`, 3,342 days) with zero stock and zero sales. Before each stock-out the stock sells out exactly on the last day with sales, and a recovery delivery arrives on the first day after it. Days with zero sales from ordinary noise are not stock-outs, and the shelf still holds stock, with one exception: zero-sales days that lead up to a stock-out with no sale in between (17 tail days on demo data) already have zero stock, but they are not flagged. The inventory always agrees with the sales (closing = opening + received − sold, never negative); the bad sales rows above are not repeated in it. The files are gzip-compressed (`.csv.gz`); Spark and DuckDB read them directly.

**B2B sales in Odoo CRM.** The chain also sells monthly supply contracts to restaurants, hotels, cafes, offices, schools, gyms and caterers through six regional teams. They use the standard CRM app of Odoo 19 Community, with no custom modules. Two standard features carry the link to the retail model:

- **Store:** a CRM tag on each opportunity names the store that serves the account, for example “S04 Nueva Cordoba”.
- **Industry:** a contact tag on each company gives its industry.

`odoo/seed_odoo_crm.py` loads 150 companies and 700 opportunities opened between January 2025 and November 2026. Of those, 329 were won, 330 were lost and 41 are still open. `expected_revenue` is the expected monthly contract value in USD.

| Odoo model | Records | Fields extracted |
| --- | --- | --- |
| crm.lead (opportunities, including lost ones, which Odoo archives) | 700 | name, customer, team, salesperson, stage, tags, expected\_revenue, probability, won\_status, lost reason, date\_open, date\_deadline, date\_closed, write\_date |
| res.partner (companies) | 151 | name, city, country, industry tag, email, write\_date |
| crm.tag, res.partner.category | 12, 7 | store tags, industry tags |
| crm.stage, crm.team, crm.lost.reason, res.users | 4, 9, 5, 7 | lookup names |

Win rates differ by design so the analysis has something to find. Cafes win 69% of the time and schools 28%. By region, Patagonia wins 59% and Costa 35%. Price and competitors explain two thirds of lost deals.

## Pipeline

One Lakeflow Spark Declarative Pipeline (sales part: `src/pipeline/retail_pipeline.sql`, about 300 lines of SQL) turns the CSV files into governed tables in `workspace.retail_demo`, following the bronze, silver and gold layers. It runs on serverless compute, and Lakeflow works out the order from the table dependencies.

| Layer | Table | Type | What it holds |
| --- | --- | --- | --- |
| Bronze | bronze\_sales | Streaming table | Sales rows as they arrived, plus source file and load time. Auto Loader reads only new files |
| Silver | silver\_sales | Streaming table | Validated sales. Three expectations drop rows without a store, with negative units or without a date |
| Silver | dim\_store, dim\_product, dim\_promotion | Materialized views | Typed reference data from the CSV files |
| Gold | gold\_daily\_sales | Materialized view | One row per day, store and product with revenue, cost and gross margin, joined with names and attributes |
| Gold | gold\_promo\_lift | Materialized view | Average units on promotion vs. without, per product and discount level |
| Bronze | bronze\_inventory | Streaming table | Daily inventory rows as they arrived (gzip CSV), plus source file and load time |
| Silver | silver\_inventory | Streaming table | Validated daily stock. Four expectations drop rows without a store, product or date, or with negative closing stock; a fifth counts rows whose balance does not hold, without dropping them |
| Silver | stock\_cover\_settings | Materialized view | One row: lead time (3 days), alert threshold (3.0 days of cover) and horizon (7 days). An out-of-range lead time fails the update |
| Gold | gold\_stock\_cover | Materialized view | One row per store and product for the latest stock date: stock on hand, days of cover against the next 7 days of forecast, below-threshold flag and suggested order quantity, or the reason they are undefined |

The expectations drop the 335 bad rows on the first run. The pipeline UI shows how many rows each rule rejected, so data quality is visible without extra code. Because Unity Catalog records lineage automatically, the Catalog page shows each gold table traced back to the original CSV files.

To see incremental loading, the generator can hold back the last month. A second run then reads only that month's file. The inventory files follow the same months.

**Stock cover and suggested orders.** `gold_stock_cover` has one row per store and product for the latest stock date in `silver_inventory`. It reads the retail rows of `gold_demand_forecast` (business-contract rows never change it) for the 7 days after that date:

- **Days of cover** = closing stock ÷ (next 7 days of point forecast ÷ 7), computed as closing stock × 7 ÷ the 7-day sum and rounded to 2 decimals. 40 units in stock and 70 forecast over 7 days give 4.00 days.
- **Below threshold** = days of cover < 3. The threshold applies to the cover as shown, rounded to 2 decimals: a pair shown at 3.00 days is not below it, even if its unrounded cover is 2.996.
- **Lead-time demand** = the point forecast summed over the lead time (3 days, from the day after the stock date).
- **Safety stock** = Σ (`forecast_p90` − `forecast_units`) over the same days. Summing daily p90 values over the lead time is a conservative buffer, not an 80% interval.
- **Suggested order** = lead-time demand + safety stock − closing stock, at least 0 and rounded up to whole units. With a lead time of 3 days, a point forecast of 10, 12 and 8, a p90 of 14, 15 and 11 and 20 in stock: 30.0 + 10.0 − 20 = 20 units.

The lead time (1–28 days) and the threshold are set in one place, the `stock_cover_settings` view at the end of `src/pipeline/retail_pipeline.sql`: edit the line and refresh the pipeline. A lead time outside 1–28 fails the update.

When the order cannot be computed it is NULL and `undefined_reason` says why (first match wins). For every reason except `no_p90_forecast`, cover is also NULL and `below_threshold` is false. The reasons are: `forecast_missing` (no forecast yet, for example the empty placeholder from `00_setup.sql`), `forecast_stale` (the forecast does not start the day after the stock date), `no_stock_on_latest_date`, `no_forecast_for_pair` (fewer than 7 forecast days, or fewer than the lead time), `zero_forecast`, and `no_p90_forecast`. `no_p90_forecast` is the only reason with cover shown: the forecast table was written before the forecast notebook added its high estimate (`forecast_p90`), so the cover and the alert work, but the order waits until the forecast notebook rewrites the table. The pipeline reads the forecast through the internal view `retail_forecast_input`, so a forecast table without those columns never fails the update.

The daily job refreshes the pipeline a second time after the forecast (task `refresh_stock_cover`), so the cover uses the forecast written that morning. Between the two refreshes the table may briefly show `forecast_stale`.

**Stock-out alert.** `src/05_stock_cover_alert.sql` returns the store and product pairs below the threshold, lowest cover first, with their stock, days of cover and suggested order, and the count `pairs_below_threshold` on every row. To create the alert in Databricks SQL: save the query on the SQL warehouse, then Alerts > Create alert with the trigger "`pairs_below_threshold` of the first row > 0" (an empty result means OK), a daily schedule after the job (for example 07:00 America/Argentina/Cordoba), and the query result table in the notification body. The default destination is the user who creates the alert; any other destination is configured in the workspace, never in the repository. Pairs with undefined cover never fire.

Free Edition: the Free Edition limitations page does not exclude Databricks SQL alerts, but creating and evaluating one in a Free Edition workspace is still pending verification. If alerts turn out to be unavailable there, create the same alert, with the same steps, on a full Databricks workspace.

**Getting data out of Odoo.** `odoo/odoo_extract.py` reads Odoo through its JSON-2 API: an API key, one HTTPS call per model, and no direct database access.

- **Incremental:** each run asks only for records changed since the previous run, using a `write_date` watermark. Archived records are included, so lost deals arrive too.
- **Flattened:** each link to another record becomes an id column plus a name column, and Odoo's `false` for empty fields becomes null.
- **Output:** one JSON Lines file per model and run, uploaded to `/Volumes/workspace/retail_demo/raw/odoo/` with the Databricks SDK.
- **No change lost:** a model's watermark moves only after its file has been uploaded, and is saved (atomically) before the next model. A run without `--volume` writes local files only and never touches the watermarks. Any failure stops the run with exit status 1.
- **Resilient:** temporary Odoo errors (timeouts, connection errors, 429, 5xx) on reads are retried with exponential backoff, tuned with `ODOO_RETRY_ATTEMPTS`, `ODOO_RETRY_BASE_SECONDS`, `ODOO_RETRY_MAX_SECONDS` and `ODOO_TIMEOUT_SECONDS` (see `odoo/.env.example`). A rejected API key fails at once. Writes are never retried.
- **Traceable:** progress is written as JSON lines on standard error: one line per model, one per retry and a final run summary. The API key never appears in them.

The extract runs where it can reach Odoo, such as a laptop or a server on the same network. Free Edition cannot open connections to a private Odoo server, so the files are pushed to it, not pulled.

The JSON-2 API was introduced in Odoo 19. Odoo 19 still accepts the older XML-RPC and JSON-RPC APIs, but has deprecated them, and Odoo plans to remove them in Odoo 22. An incremental extract cannot see records deleted in Odoo (it only asks for changed records), so a weekly reconciliation run detects them; see "Records deleted in Odoo" below.

**CRM tables** (`src/pipeline/crm_pipeline.sql`, a second source file in the same pipeline):

| Layer | Table | Type | What it holds |
| --- | --- | --- | --- |
| Bronze | bronze\_odoo\_crm\_lead, bronze\_odoo\_res\_partner | Streaming tables | Every extracted record version, read incrementally from the JSON Lines files |
| Bronze | bronze\_odoo\_ids, bronze\_odoo\_snapshot\_approvals | Streaming tables | Id snapshots written by `--reconcile` (with each file's upload time) and operator approvals |
| Silver | crm\_reconcile\_settings | Materialized view | Deletion safeguards, one row per settings version: maximum share a snapshot may drop (10%) and clock margin (10 minutes) |
| Silver | crm\_reconcile\_snapshot\_status | Materialized view | One row per id snapshot: applied, superseded, held back, bypassed or ignored, with the reason; warns while a snapshot is held back |
| Silver | silver\_crm\_opportunities | Materialized view | Latest version of each opportunity (highest write\_date wins); rejects negative amounts; opportunities deleted in Odoo removed |
| Silver | dim\_crm\_customer, dim\_crm\_tag, dim\_crm\_industry | Materialized views | Companies with industry (companies deleted in Odoo removed); tags with the store code parsed from the name |
| Silver | deleted\_crm\_records | Materialized view | Audit: one row per opportunity or company removed because Odoo no longer lists it, with its detection date |
| Gold | gold\_crm\_opportunities | Materialized view | Each opportunity with industry, serving store, region, status (won, lost, open), weighted value and days to close |
| Gold | gold\_store\_b2b\_monthly | Materialized view | Per store and month: retail revenue from gold\_daily\_sales next to B2B deals won, lost and their contract value |

The last table is where the two sources meet: it puts the point-of-sale view and the CRM view of each store on one row.

**Records deleted in Odoo.** Odoo deletes records outright; it keeps no trace that the incremental extract could pick up. A weekly reconciliation run, next to the daily incremental extract, lists which records still exist, and the pipeline removes the ones that are gone:

- **Id snapshots:** `python odoo/odoo_extract.py --reconcile --volume /Volumes/workspace/retail_demo/raw` reads only the ids of `crm.lead` and of the companies in `res.partner`, archived ones included (4 Odoo calls for the demo data). It writes one snapshot file per model to `odoo_reconcile/snapshots/<model>/<model>_ids_<UTC stamp>.jsonl`, next to (not inside) the `odoo/` extract folder, and never reads or writes the watermark state. A snapshot is published only when every id page was read, the ids are unique and their number equals Odoo's own count; otherwise the run stops with exit status 1 and nothing is uploaded for that model. The log line `snapshot_result` gives each model's id count; `run_summary.snapshots_published` says how many were published. Published is not applied: the pipeline decides. A published file is never overwritten. The extractor publishes it with a hard link, or, on a `--out` folder without hard links (FAT/exFAT, many SMB shares, `/dbfs` or `/Volumes/...` FUSE mounts on a Databricks driver), with an exclusive create that likewise refuses an existing name.
- **Completeness:** the pipeline ignores a snapshot (`incomplete_ignored`) unless it has exactly one distinct end row, consistent metadata on every row, a `started_at` in `YYYY-MM-DD HH:MM:SS` form, and as many distinct ids as Odoo counted, for a known model.
- **Clock margin:** a record is removed only if its latest version was written more than 10 minutes before the snapshot started, so records created or changed during the run are never removed by it. Archived records are listed in the snapshots and stay, with their archived status.
- **Safety threshold:** a snapshot is held back when what it drops is more than 10%, measured as the ids the previous complete snapshot listed and this one no longer lists, as a share of the previous snapshot's count (for a model's first snapshot: lakehouse records it lacks, as a share of its own count; only records whose earliest known version predates its start by the clock margin count). An empty snapshot of a model that has records is always held back. The verdict uses only the snapshot files and the settings in force when the snapshot started, so lakehouse growth, edits, late extract files and reruns never release a held-back snapshot. Every later snapshot of that model is held back too until the operator approves the held one or a later one (sticky hold).
- **Which snapshot decides:** the latest complete snapshot that is not held back. A record it no longer lists is removed from `silver_crm_opportunities` or `dim_crm_customer`, and therefore from the gold tables, unless a later complete snapshot lists it again. With no snapshot at all, nothing is removed.

Snapshot statuses in `crm_reconcile_snapshot_status`:

| Status | Meaning |
| --- | --- |
| applied | The deciding snapshot of its model: its removals are in effect |
| superseded | An older snapshot that was never held back; its detections keep their dates |
| held\_back | Over the threshold, or follows one that is, and not approved: removes nothing and raises the `snapshot_not_held_back` warning |
| bypassed | Was held back, then a later snapshot was approved; removes nothing and no longer waits for review |
| out\_of\_order\_ignored | Complete, but uploaded after a newer snapshot of the same model; never decides, but its ids still protect records |
| incomplete\_ignored | Fails the completeness rules; never used |

The pipeline UI shows a warning count on `crm_reconcile_snapshot_status` while a snapshot is held back. To see why:

```sql
SELECT model, snapshot_id, started_at, status, reason, threshold_basis, predecessor_snapshot_id,
       threshold_count, threshold_base, threshold_share, max_removal_share, held_by_snapshot_id, is_approved
FROM workspace.retail_demo.crm_reconcile_snapshot_status
ORDER BY model, started_at DESC;
```

If the drop is real (for example, test opportunities deleted on purpose), approve that snapshot, or a later one, by its id: `python odoo/odoo_extract.py --approve-snapshot crm_lead_ids_20261224T060000Z --volume /Volumes/workspace/retail_demo/raw --reason "test data deleted"`. It writes a one-line file to `odoo_reconcile/approvals/` and makes no Odoo call; uploading the same JSON by hand to that folder works too. Then refresh the pipeline. An approval releases only the snapshot it names (and the held snapshots before it, which become `bypassed`); a later snapshot that drops too much is held back again. Approvals cannot be withdrawn. Approving a `bypassed` snapshot afterwards has no effect: it keeps its status and the detection dates do not move. Approval files are never overwritten: approving the same snapshot again re-uploads the first approval from `--out` unchanged, or fails if the volume already holds it. Never overwrite, rename or delete an approval file in the volume, since the pipeline orders approvals by their `approved_at` (and, for equal times, by upload time).

Never re-upload, overwrite, rename or delete a snapshot file in the volume: the pipeline uses each file's upload time to spot snapshots that arrive out of order. To retry a failed upload, run `--reconcile` again, which makes a new snapshot.

To change the threshold or the margin, add a row at the end of the `VALUES` list of `crm_reconcile_settings` in `src/pipeline/crm_pipeline.sql`, with an `effective_from` later than the moment you deploy it; never edit or remove an existing row. Each snapshot is judged with the row in force when it started, so a change applies to later snapshots only. A backdated row breaks that guarantee: it re-judges snapshots that started after its `effective_from` and can release a held-back snapshot without an approval.

`deleted_crm_records` keeps one row per removed opportunity or company: its name, last known revenue and status (opportunities only), the detection date (the start of the first applied snapshot that no longer listed it, which does not change on later refreshes), the detecting snapshot, and whether it is still removed or was restored by a later snapshot. `removal_reason` is `deleted` for opportunities. For companies it is `deleted_or_left_scope`: the extract reads only companies, so a company that was deleted and one that was turned into an individual contact look the same; check the record in Odoo to tell them apart.

## Dashboard and Genie

Business users get two ways in: a published AI/BI dashboard for the regular view, and a Genie space for their own questions. Both read the same KPI definitions.

**One definition per KPI.** The metric view `sales_metrics` defines revenue, units sold, gross margin, margin %, average selling price and the share of revenue sold on promotion. These are defined once, on top of `gold_daily_sales`. Dashboards, Genie and ad hoc SQL query it with `MEASURE(revenue)`, so they cannot disagree.

**Dashboard “Retail sales and demand”** (eleven datasets on four pages, in `src/03_dashboard_queries.sql`):

| Widget | Shows |
| --- | --- |
| KPI counters | Revenue, units, gross margin and margin % for the last 30 days, with change vs. the previous 30 |
| Monthly revenue by category | Line chart, January 2025 onward: summer and December peaks per category |
| Store scorecard | Revenue, units, margin % and promotion share per store, plus revenue by region |
| Promotion lift | Extra units per discount level and category. In this data, a 30% discount lifts Snacks by about 130% but Dairy by about 55% |
| Actual vs. forecast | Last 12 weeks of actual units and the next 4 weeks of forecast, by category, with the 10–90% range as a band on forecast weeks |
| Forecast watchlist | The 20 store–product pairs with the largest backtest error |

The B2B page uses the Odoo CRM tables:

| Widget | Shows |
| --- | --- |
| Open pipeline | Open opportunities, total and weighted value, by region and stage |
| Retail vs. B2B by quarter | Retail revenue as bars and new B2B monthly contract value as a line, filterable by region |
| B2B win rate | Win rate and average days to win, by industry and region |
| Lost reasons | Deals lost and their monthly value, by reason |

The Stock page uses `gold_stock_cover`:

| Widget | Shows |
| --- | --- |
| Stock cover watchlist | Every store–product pair by days of cover, lowest first and undefined last, with stock, suggested order and the undefined reason; the first rows are the riskiest pairs |
| Pairs below threshold | Counter of pairs with less than 3 days of cover |

**Changing the dashboard (edit loop).** Status: the dashboard definition is not in the repository yet. It must first be exported from a workspace (see `specs/007-dashboard-as-code/operator/README.md`); until it lands, build the dashboard by hand from `src/03_dashboard_queries.sql`. Once `src/dashboards/retail_sales_and_demand.lvdash.json` exists, every dashboard change follows this loop:

1. Edit the dashboard in the editor of a workspace where the bundle is deployed, or edit a dataset's `queryLines` in the JSON file directly.
2. After an editor change, pull it into the file with `databricks bundle generate dashboard --resource retail_sales_and_demand --force`.
3. Normalise the file: `python specs/007-dashboard-as-code/operator/dashboard_tool.py normalise src/dashboards/retail_sales_and_demand.lvdash.json <tmp> --strip-location-keys`, then move `<tmp>` over the file. It writes 2-space indentation and LF line endings on every platform; the test compares bytes, so a CRLF file (for example from `python -m json.tool` on Windows) fails. Remove any per-dataset `catalog`/`schema` keys, warehouse ids, workspace URLs, user names and e-mail addresses the export added. Queries stay unqualified: the bundle sets the catalog and schema from `var.catalog` and `var.schema`.
4. Make the same query change in `src/03_dashboard_queries.sql`. The definition file is the source of truth; the SQL file is its readable copy and the source for the hand-built fallback, and a test fails if the two differ.
5. Run `python -m pytest -q tests/test_dashboard_definition.py`, then check that `git diff` shows only your change.
6. Commit, open a pull request, get it reviewed and merged, then run `databricks bundle deploy`. The published dashboard is updated in place.

If `databricks bundle deploy` stops because the dashboard was modified remotely, someone edited it in the workspace. Do not add `--force`: pull the workspace copy with `databricks bundle generate dashboard --resource retail_sales_and_demand --force`, normalise it, review the diff, then commit and deploy. Use `databricks bundle deploy --force` only to discard those workspace edits on purpose.

Open point before the first export: `src/03_dashboard_queries.sql` already carries the dataset 5 band and `demand_type` filter (F4, F5) and an eleventh dataset, `stock_cover_watchlist` (F6), while the dashboard-as-code design (F8) was written for the ten earlier queries. Which versions the first export uses is decided before the dashboard is built; see "Cross-feature conflict" in `specs/007-dashboard-as-code/operator/README.md`. Later dataset changes, including an eleventh dataset, go through this loop and change the number of datasets the test expects.

**Genie space “Retail sales assistant”** (`genie/genie_space_setup.md`). It covers the metric view, the gold tables (including the two CRM tables), the forecast and its accuracy table. Its instructions tell Genie that expected\_revenue is a monthly contract value and that retail revenue and B2B contract value must never be added together. It has instructions on business rules (USD, net revenue, summer months, how to read the error metrics, and how to read the low and high estimates `forecast_p10` and `forecast_p90` for worst-case or safety-stock questions), ten sample questions and one trusted SQL query. Typical questions: “Which 5 products grew the most in the last 3 months?” or “What is the forecast for Cola 2.25L at Cordoba Shopping over the next two weeks?”. It also covers stock (`silver_inventory` and `gold_stock_cover`), with an instruction that cover and suggested orders exist only for the latest stock date and that "running out" means `below_threshold`. Once published, the dashboard and the Genie space both show up for business users in Genie One.

## Demand forecast

A single gradient-boosting model forecasts daily units for all 480 store–product pairs, 28 days ahead. In the backtest it cuts the error by 13% against a seasonal-naive baseline, and by 29% on promotion days.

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

**Prediction intervals.** Next to the point forecast, two more models give a low and a high estimate for every row: the same features, rows and HistGradientBoostingRegressor settings, with quantile loss at the 10th (`forecast_p10`) and 90th (`forecast_p90`) percentile of daily units (`train_quantile_model` in `src/forecast_lib.py`). Separately trained quantile models can cross, so one rule (`order_intervals`) is applied in the backtest and in the published forecast alike: floor all three values at 0, clip the low estimate to at most the point forecast and the high estimate to at least the point forecast, then round to one decimal. So 0 ≤ `forecast_p10` ≤ `forecast_units` ≤ `forecast_p90` on every row, and `forecast_units` is exactly the point forecast it was before. Coverage is the share of backtest rows (store, product and day) whose actual daily units fall inside the range, boundaries included; the target is 75–85%. The backtest logs it to MLflow as `interval_coverage`, with the shares below the low and above the high estimate and the coverage on promotion days. Outside the target the run prints a warning and tags itself `coverage_in_target=false`, but does not fail. The backtest also logs how the relative width of the range (p90 − p10 over the point forecast) per store and product ranks against that pair's backtest error (WAPE); this compares width with forecast error, not directly with day-to-day demand variability. The p10 and p90 values are daily: summed over a week they give a wider, more cautious range than a true weekly 80% interval.

Latest demo coverage: pending Databricks verification.

**Registration choice.** The three models are registered as three Unity Catalog models from one MLflow run: `workspace.retail_demo.demand_forecast` (point, unchanged), `workspace.retail_demo.demand_forecast_p10` and `workspace.retail_demo.demand_forecast_p90`, each with the alias `champion`. Every version carries the tags `model_set_run_id` (the run that trained all three) and `model_role` (`point`, `p10` or `p90`), and `gold_demand_forecast` stores the same run id and the three versions on every row. Why three models and not one: `demand_forecast@champion` keeps its output and signature for existing users, all three stay plain scikit-learn pipelines that Unity Catalog and Model Serving handle without custom code, and the shared run id with aliases moved last keeps the set consistent. The aliases move only after all three versions are registered and tagged, and the table is written after that, so a failed run leaves the previous table and aliases in place. To load a matching set elsewhere, load the three `@champion` models and check that their `model_set_run_id` tags are equal. If a run stops between two alias moves, the tags differ: re-run the forecast notebook, or point each `champion` alias back to the version whose `model_set_run_id` tag equals the `model_set_run_id` column of `gold_demand_forecast`.

**MLflow and Unity Catalog.** The notebook `src/04_demand_forecast.py` logs the backtest parameters, metrics and per-pair error table to the MLflow experiment `retail-demand-forecast`. It then retrains on all history and registers the point model as `workspace.retail_demo.demand_forecast` and the two quantile models as `workspace.retail_demo.demand_forecast_p10` and `workspace.retail_demo.demand_forecast_p90`, each with the alias `champion`. Finally it writes the next 28 days (1–28 December 2026) to `gold_demand_forecast`, with `forecast_p10` and `forecast_p90` next to `forecast_units`, and the columns `model_version`, `model_version_p10`, `model_version_p90` and `model_set_run_id`. The forecast shows the pre-Christmas week as the peak, about 47% above the first week of December.

## How to run it

The whole example runs in about 45 minutes: Databricks Free Edition for the lakehouse, and Docker on a laptop for Odoo. Everything uses the catalog `workspace` that Free Edition creates. On a full workspace, replace it with a catalog you can write to.

**Databricks setup and sales data**

1. Sign up for [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition) and open the workspace.
2. Add this repository as a Git folder, or import its files. Keep `forecast_lib.py` next to the forecast notebook.
3. Run `src/00_setup.sql`: creates schema `retail_demo`, volume `raw` and an empty placeholder `gold_demand_forecast`, so the pipeline's stock cover can run before the first forecast (it shows `forecast_missing` until then).
4. Run `src/01_generate_data.py`: writes about 13 MB of sales CSV files and about 3 MB of gzip inventory files (`inventory/`) into the volume.

**Odoo CRM** (to skip it, upload the pre-extracted `data/odoo/` folders to `/Volumes/workspace/retail_demo/raw/odoo/`)

5. Run `docker compose up -d` in `odoo/`, open http://localhost:8069, create the database `retail_crm` and install the CRM app.
6. In Odoo, create an API key (avatar > My Preferences > Account Security > New API Key) and put it in `odoo/.env`.
7. Run `python odoo/seed_odoo_crm.py` to load the teams, 150 companies and 700 opportunities.
8. Run `databricks auth login` once, then `python odoo/odoo_extract.py --volume /Volumes/workspace/retail_demo/raw`. Rerun the extract whenever you want fresh CRM data (daily in production); only changes travel. Progress appears as JSON lines on standard error; watermarks move only after a successful upload (never without `--volume`), and temporary Odoo errors are retried according to the `ODOO_RETRY_*` settings. Once a week, also run `python odoo/odoo_extract.py --reconcile --volume /Volumes/workspace/retail_demo/raw` so that records deleted in Odoo are removed (see "Records deleted in Odoo").

**Pipeline, model, dashboard and Genie**

9. Create an ETL pipeline named `retail-demo-pipeline` (catalog `workspace`, schema `retail_demo`, serverless) with both `src/pipeline/retail_pipeline.sql` and `src/pipeline/crm_pipeline.sql` as source, and run it.
10. Run `src/02_metric_view.sql`, then `src/04_demand_forecast.py`, then run the pipeline again so `gold_stock_cover` uses the new forecast.
11. Build the dashboard from the eleven datasets in `src/03_dashboard_queries.sql` and publish it.
12. Create the Genie space following `genie/genie_space_setup.md`.
13. Optional: `databricks bundle deploy` with the included `databricks.yml` creates the pipeline and a daily job with three tasks: refresh the pipeline, run the forecast, refresh the pipeline again for stock cover.
14. Optional: create the stock-out alert from `src/05_stock_cover_alert.sql` (see "Stock-out alert").

**Upgrading an existing workspace.** A workspace that already runs `retail_daily` has no `inventory/` folder in its volume, and the new `bronze_inventory` table fails the pipeline update on a missing folder. Upgrade in this order:

1. Re-run `src/01_generate_data.py` (this version) into `/Volumes/workspace/retail_demo/raw`. It creates `inventory/` and rewrites the existing files with identical bytes, which Auto Loader does not load again.
2. Then deploy the new pipeline SQL and the job (`databricks bundle deploy`, or update the pipeline by hand as in step 9).
3. Run `retail_daily`.

If the pipeline was deployed first and its update failed, run the generator and then the job again. The job never runs the generator, so this is a one-time step per workspace.

Free Edition limits apply: one small SQL warehouse, serverless only, no outbound connections to private servers, and non-commercial use. The demo stays within them because it uses only synthetic data.

**Contributing.** Every pull request into `main` must pass three CI checks: `lint`, `test` and `bundle-validate`. See [CONTRIBUTING.md](CONTRIBUTING.md) for the local commands, the required secrets and the branch protection rule.

## Files and next steps

The code and data in this repository:

| Path | What it is |
| --- | --- |
| src/00\_setup.sql | Notebook: schema, volume and the empty forecast placeholder |
| src/01\_generate\_data.py | Notebook: synthetic sales and inventory data generator (also runs locally) |
| src/pipeline/retail\_pipeline.sql | Lakeflow pipeline, sales part: bronze, silver, gold |
| src/pipeline/crm\_pipeline.sql | Lakeflow pipeline, Odoo CRM part: bronze, silver, gold |
| src/02\_metric\_view.sql | Notebook: metric view sales\_metrics |
| src/03\_dashboard\_queries.sql | Eleven dashboard datasets, with the widget for each |
| src/04\_demand\_forecast.py | Notebook: backtest, MLflow, Unity Catalog registration, 28-day forecast |
| src/forecast\_lib.py | Feature and model code |
| src/05\_stock\_cover\_alert.sql | Condition query for the stock-out alert (pairs with less than 3 days of cover) |
| odoo/docker-compose.yml | Odoo 19 Community and PostgreSQL 16 |
| odoo/seed\_odoo\_crm.py | Loads synthetic B2B CRM data into Odoo through the JSON-2 API |
| odoo/odoo\_extract.py, odoo/odoo\_client.py | Incremental extract to JSON Lines and upload to the volume; weekly id snapshots (`--reconcile`) and snapshot approvals (`--approve-snapshot`) |
| genie/genie\_space\_setup.md | Genie space tables, instructions and sample questions |
| databricks.yml | Optional bundle: pipeline with both source files and a daily job (pipeline, forecast, pipeline again for stock cover) |
| data/ | Pre-generated sales CSV files, gzip inventory files and an Odoo CRM extract |

**Tested so far.** The data generator, forecast code and MLflow flow ran locally. The Odoo scripts ran against an Odoo 19.0 Community server, including an incremental extract after an opportunity was marked won. The pipeline and dashboard SQL was checked with DuckDB on the same files and parsed for Databricks syntax, but has not yet run in a Databricks workspace. The dashboard definition for the bundle has not been exported yet: its offline checks are prepared and were tried only on synthetic test files, and deploying, rendering, updating and CI validation of the dashboard have not run in a Databricks workspace.

To turn this into a real pilot:

- **Sales source:** replace the CSV files with the point-of-sale database through Lakeflow Connect, keeping the same silver and gold tables.
- **Odoo at scale:** ingest Odoo's PostgreSQL database directly with the Lakeflow Connect PostgreSQL connector (Public Preview, change data capture). That needs network access from Databricks to the database and mapping Odoo's internal tables; the API extract avoids both.
- **Schedule the extract:** run `odoo_extract.py` (daily) and `odoo_extract.py --reconcile` (weekly) as Lakeflow Job tasks in a workspace that can reach Odoo, instead of from a laptop A local disk is the safest `--out` there; a FUSE mount also works through the exclusive-create fallback.
- **Companies that leave the scope:** an extra, unscoped `res.partner` search during reconciliation could tell a deleted company from one turned into an individual contact, instead of the combined `deleted_or_left_scope` label.
- **Access control:** add Unity Catalog row filters so each regional manager sees only their stores and B2B accounts.
- **Use B2B in the forecast:** add won contracts as known future demand per store and category.
- **Close the loop:** serve the model through Model Serving, or show the forecast in a Databricks App where planners adjust and approve orders.
