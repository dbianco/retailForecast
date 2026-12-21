# Contract: model registry

| Model (UC) | Output | Alias for current | Tags |
|---|---|---|---|
| `workspace.retail_demo.demand_forecast` | expected daily units | `champion` | `backtest_wape` |
| `workspace.retail_demo.demand_forecast_p10` | 10th percentile | `champion` | `quantile=0.1`, `paired_point_version` |
| `workspace.retail_demo.demand_forecast_p90` | 90th percentile | `champion` | `quantile=0.9`, `paired_point_version` |

Look up the current model: `models:/<name>@champion`. The three aliases always move together, after the forecast tables are written. All three are plain scikit-learn pipelines with the same input signature. The scheme and its rationale are repeated in the README.
