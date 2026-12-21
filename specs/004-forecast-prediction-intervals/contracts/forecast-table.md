# Contract: forecast tables

`workspace.retail_demo.gold_demand_forecast` and `gold_demand_forecast_history` gain:

| Column | Type | Meaning |
|---|---|---|
| `forecast_p10` | double | Low estimate: about 1 day in 10 should come in below it |
| `forecast_p90` | double | High estimate: about 1 day in 10 should come in above it |

Guarantees: both non-null; `0 <= forecast_p10 <= forecast_units <= forecast_p90`. Nominal level 80%. Existing columns keep their names, types and meaning.

`forecast_accuracy` gains `interval_coverage` and `mean_interval_width` per store and product.

Dashboard dataset 5 (`actual_and_forecast_weekly`) gains `units_low` and `units_high` (NULL for the actual series; weekly sums of daily bounds).
