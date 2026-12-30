# Contract: `gold_demand_forecast` table (F4)

`{catalog}.{schema}.gold_demand_forecast` (default `workspace.retail_demo`), written by `src/04_demand_forecast.py` with `mode("overwrite")` and `overwriteSchema=true`, as today. Columns marked *unchanged* keep their name, type and meaning.

| Column | Spark type | Status | Meaning |
|---|---|---|---|
| `sale_date` | DATE | unchanged | forecast day |
| `store_id` | STRING | unchanged | |
| `product_id` | STRING | unchanged | |
| `category` | STRING | unchanged | |
| `region` | STRING | unchanged | |
| `discount_pct` | DOUBLE | unchanged | planned discount |
| `forecast_units` | DOUBLE | unchanged | point forecast, daily units, 1 decimal |
| `forecast_p10` | DOUBLE | new | low estimate: 10th percentile of daily units, 1 decimal, ≥ 0 |
| `forecast_p90` | DOUBLE | new | high estimate: 90th percentile of daily units, 1 decimal |
| `model_version` | BIGINT | unchanged | version of `demand_forecast` (point) |
| `model_version_p10` | BIGINT | new | version of `demand_forecast_p10` |
| `model_version_p90` | BIGINT | new | version of `demand_forecast_p90` |
| `model_set_run_id` | STRING | new | MLflow run id that trained and logged all three |
| `created_at` | TIMESTAMP | unchanged | |

Column order: the new forecast columns go right after `forecast_units` (`forecast_units`, `forecast_p10`, `forecast_p90`), the version columns after `model_version`, and `model_set_run_id` before `created_at`.

## Guarantees
- Every row: `0 ≤ forecast_p10 ≤ forecast_units ≤ forecast_p90`, with no NULL in the three columns (FR-004, FR-005, SC-002).
- All rows share one `model_set_run_id`, one `model_version`, one `model_version_p10` and one `model_version_p90`, all from the same run (FR-016).
- The table is overwritten only after all three models are registered and their aliases are moved (FR-017).
- `forecast_units` values equal what the notebook would write without F4 on the same data (FR-002, US1-5).

## Table comment
```
Daily unit forecast per store and product for the next 28 days. forecast_units = point forecast;
forecast_p10 / forecast_p90 = 10th / 90th percentile of daily units (about 8 days in 10 fall between them;
do not sum them over several days as an 80% interval). Models: <MODEL_NAME> v<version>,
<MODEL_NAME>_p10 v<version_p10>, <MODEL_NAME>_p90 v<version_p90>; MLflow run <run_id>.
```
The exact wording may change, but it must name the three columns, their meaning, the warning about sums and the three versions (FR-007).

## Consumers
Dataset 5 (changed, see [consumers.md](./consumers.md)), dataset 6 (unchanged: it reads `store_id`, `product_id` and `forecast_units`), Genie (instructions updated), and F5, F6 and F9 later (they read the new columns as documented here).
