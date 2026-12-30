# Contract: job order and setup placeholder (F6, FR-015)

Both files are outside the F6 "Touches" list in `docs/plan.md`; the justification is research R10.

## `databricks.yml` — job `retail_daily`

Decision: **the job order changes; `gold_stock_cover` stays in the pipeline.**

```yaml
      description: Refresh the sales pipeline, retrain the demand forecast and score the next 28 days, then refresh the pipeline again for stock cover
      tasks:
        - task_key: refresh_pipeline          # unchanged
        - task_key: demand_forecast           # unchanged (depends_on refresh_pipeline)
        - task_key: refresh_stock_cover       # new
          depends_on:
            - task_key: demand_forecast
          pipeline_task:
            pipeline_id: ${resources.pipelines.retail_pipeline.id}
```

- No other change to the bundle (pipeline libraries already include the whole `retail_pipeline.sql`; schedule, target and pause status unchanged).
- Effect: after a successful job run, `gold_stock_cover.forecast_start_date = stock_date + 1` and `undefined_reason` is never `forecast_stale` (quickstart §4). Between the first and the third task the table may show `forecast_stale` (documented).
- If `demand_forecast` fails, the third task does not run and the table keeps the first refresh's result (stale reason visible) — no silent wrong cover.
- `databricks bundle validate` (F1's `bundle-validate` check) must pass.

## `src/00_setup.sql` — forecast placeholder

A new cell after the volume:

```sql
-- Empty placeholder so the pipeline's gold_stock_cover can resolve the forecast table before the forecast
-- notebook has ever run (F6). 04_demand_forecast.py overwrites it (mode overwrite, overwriteSchema).
CREATE TABLE IF NOT EXISTS workspace.retail_demo.gold_demand_forecast (
  sale_date DATE, store_id STRING, product_id STRING, category STRING, region STRING, discount_pct DOUBLE,
  forecast_units DOUBLE, forecast_p10 DOUBLE, forecast_p90 DOUBLE,
  model_version BIGINT, model_version_p10 BIGINT, model_version_p90 BIGINT,
  model_set_run_id STRING, created_at TIMESTAMP
) COMMENT 'Placeholder until 04_demand_forecast.py writes the forecast';
```

- Columns and order: F4's contract (`specs/004-forecast-prediction-intervals/contracts/gold-demand-forecast.md`). `demand_type` (F5) is not needed: F6 filters on `product_id IS NOT NULL`.
- `IF NOT EXISTS`: an existing forecast is never touched. Existing workspaces that already ran the notebook need nothing, **including** those whose table was written before F4 (no `forecast_p10`, `forecast_p90` or `model_set_run_id`): the placeholder does not add those columns, and it does not need to, because the pipeline reads them through `retail_forecast_input`, where a missing column is NULL (contracts/pipeline-tables.md, research R16). On the first job run after the upgrade, `refresh_pipeline` publishes `no_p90_forecast` (or `forecast_stale`), `demand_forecast` (F4) rewrites the table with its new columns, and `refresh_stock_cover` fills the orders (quickstart §6.3). No schema-upgrade step is added to setup or the job.
- With the placeholder, `gold_stock_cover` shows 480 rows with `undefined_reason = 'forecast_missing'` until the forecast runs (US2.5 / edge case "Forecast table missing").
