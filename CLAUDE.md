# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A retail demo for Databricks Free Edition: synthetic store sales (CSV) plus an Odoo 19 CRM extract (JSON Lines) flow through one Lakeflow pipeline into bronze/silver/gold tables, a metric view, a dashboard, a Genie space and a 28-day demand forecast. `README.md` is the design document (data model, backtest numbers, run steps); `docs/plan.md` lists planned features F1–F10, each meant to go through a full SDLC cycle on a branch named `feature/F<n>-<short-name>`.

There is no build system. F1 added a pytest suite, ruff and sqlfluff linting and a GitHub Actions workflow (`.github/workflows/ci.yml`). Most code is Databricks notebooks and SQL that only run in a workspace; `.py` notebooks start with `# Databricks notebook source` and use `# COMMAND ----------` cell separators and `dbutils`.

## Commands

- Checks (same as CI): `pip install -r requirements-dev.txt`, then `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80` (coverage of `odoo/`, seed script excluded). Config is in `pyproject.toml`; `CONTRIBUTING.md` has the details (workspace token, branch protection).
- Generate sales data locally: `python src/01_generate_data.py` (also runs as a notebook; writes to the `raw` volume in Databricks; the logic lives in `src/generate_data_lib.py`, which tests import). Output matches `data/sales/`.
- Odoo (needs Docker; copy `odoo/.env.example` to `odoo/.env` with the API key): `cd odoo && docker compose up -d`, then `python odoo/seed_odoo_crm.py`.
- Extract Odoo incrementally: `python odoo/odoo_extract.py --volume /Volumes/workspace/retail_demo/raw` (needs `databricks auth login`). Local watermark state is `odoo/extract_state.json` (gitignored); the extract writes into `extract/` (gitignored). Options `--max-attempts` and `--max-wait` tune retries; events are JSON lines on stderr; exit code 0 ok, 1 a model failed, 2 credentials missing or rejected.
- Install Odoo script deps: `pip install -r odoo/requirements.txt`.
- Bundle: `databricks bundle validate`, `databricks bundle deploy`, `databricks bundle run retail_daily` (`databricks.yml`: pipeline `retail-demo-pipeline` and a PAUSED daily job running the pipeline, then `src/04_demand_forecast.py`).

## Architecture

- **Single pipeline, two source files.** `src/pipeline/retail_pipeline.sql` and `src/pipeline/crm_pipeline.sql` are both libraries of the same Lakeflow pipeline (`databricks.yml`, README step 9). Both land raw files in the same volume `/Volumes/workspace/retail_demo/raw/` (sales CSVs, and `odoo/<model>/` JSON Lines). Catalog `workspace`, schema `retail_demo` are hard-coded throughout; the forecast notebook takes them as widgets.
- **Join point of the two sources:** `gold_store_b2b_monthly` joins CRM opportunities to retail revenue per store and month. The store link comes from a CRM tag named like `S04 Nueva Cordoba`, parsed in `dim_crm_tag`; the industry comes from a partner tag. Retail revenue and B2B `expected_revenue` (a monthly contract value) must never be summed.
- **Notebook order** (outside the pipeline): `00_setup.sql` (schema and volume) → `01_generate_data.py` → pipeline → `02_metric_view.sql` (`sales_metrics`, the single KPI definition; query with `MEASURE(...)`) → `04_demand_forecast.py`. `03_dashboard_queries.sql` holds the ten dashboard datasets and is not run as a notebook.
- **Forecast:** `src/forecast_lib.py` is pure pandas/scikit-learn (runs locally and in the notebook; notebook imports it, so keep them side by side). One `HistGradientBoostingRegressor` (Poisson) covers all store×product pairs; two more with quantile loss (10th and 90th percentile, `train_model(..., quantile=q)`) give `forecast_p10` and `forecast_p90`, clipped around the point forecast by `enforce_interval` (the point forecast never changes). Every sales-derived feature lags at least `HORIZON` (28) days so the same model scores any day in the horizon without recursion; planned promotions are the only future-known feature. Keep the model as standard scikit-learn classes so Unity Catalog and Model Serving can serve it. The notebook backtests on the last 28 days, logs to the MLflow experiment `retail-demand-forecast`, registers `workspace.retail_demo.demand_forecast`, `demand_forecast_p10` and `demand_forecast_p90`, each with alias `champion` and promoted together (gate: the point model's WAPE), logs `interval_coverage` (target 75% to 85%), and writes `gold_demand_forecast` and `forecast_accuracy`.
- **Odoo extract:** `odoo/odoo_client.py` wraps the Odoo JSON-2 API (Odoo 19; not XML-RPC); `odoo_extract.py` pulls records with `write_date` greater than a stored watermark (archived records included, since lost deals are archived), flattens many2one fields into `_id` and `_name` columns, turns `false` into null, and writes one JSONL file per model per run. A model's watermark is committed only after its file is uploaded (deliver, then commit; state saved atomically), temporary errors are retried with backoff in `OdooClient.call` (`create` is never retried), and `odoo/jsonlog.py` emits redacted JSON log lines. Tests in `tests/odoo/` use a fake HTTP session and uploader. Hard deletes are detected by the weekly `--reconcile` mode: it writes id snapshots (`odoo/ids_<model>/`, ids only through `search`, archived included, all-or-nothing per model, never touches the watermark). The pipeline tables `bronze_odoo_id_snapshots`, `crm_latest_snapshot` and `gold_crm_deleted_records` (audit, derived from snapshot history, no state) and the filter in `silver_crm_opportunities` and `dim_crm_customer` use them. SQL is unit-tested in DuckDB through `tests/sql_harness.py`. Extraction runs from outside Databricks and pushes files in, because Free Edition cannot reach private servers.
- **Data quality** lives in pipeline expectations (silver drops rows with no store, negative units or no date). The generator injects 167 no-store and 168 negative-unit rows on purpose, so do not "fix" them in `data/`.

## Conventions and gotchas

- Source code, comments, log messages and test names are in English (user's global rule); Spanish only for domain data such as store and product names.
- `data/` is committed, pre-generated sample data (sales, reference CSVs, an Odoo extract); `data/odoo/` can be uploaded to the volume to skip running Odoo.
- Prices are USD. Keep the SQL for Databricks (Unity Catalog, streaming tables, materialized views); it was checked with DuckDB and parsed, but has not run in a workspace yet.
- Free Edition limits matter when proposing features: serverless only, one small SQL warehouse, no outbound connections to private servers.
