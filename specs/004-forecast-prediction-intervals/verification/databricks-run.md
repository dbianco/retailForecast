# F4 Databricks verification (pending operator)

Template prepared during offline implementation. **Nothing below has been run on Databricks.** Every value marked `<pending operator>` is filled in by the operator (tasks T002, T033–T043; quickstart.md §3). Replace each placeholder with the measured value, query output, screenshot or link, and set each check to PASS or FAIL.

## Summary (T041)

| Check | What | Result |
|---|---|---|
| V1 | Backtest interval metrics, coverage 0.75–0.85 (SC-001) | `<pending operator>` |
| V2 | Table invariants (SC-002, FR-008, FR-016) | `<pending operator>` |
| V3 | Relative interval width versus backtest error (WAPE) (US1-3 proxy, R11) | `<pending operator>` |
| V4 | Point forecast unchanged (SC-003, FR-002) | `<pending operator>` |
| V5 | Dashboard dataset 5 band, dataset 6 unchanged (US3) | `<pending operator>` |
| V6 | Registry: three models, aliases, tags (FR-014–FR-016) | `<pending operator>` |
| V7 | Genie (US4, SC-005) | `<pending operator>` |
| V8 | Failure path and alias recovery (FR-017), optional | `<pending operator: run / not run>` |

F4 status: **offline-verified, Databricks verification pending** until V1–V7 are PASS and T043 is done.

---

## Baseline (T002, before any F4 code reaches the workspace)

Deploy nothing from F4 yet. Also do not deploy the uncommitted F3 changes (`src/pipeline/crm_pipeline.sql`, `src/01_generate_data.py`) between the baseline and the post-change run, and do not re-run the data generator or the pipeline in between (tasks-review warning 3: otherwise a V4 difference could come from data drift).

1. Run the unchanged `src/04_demand_forecast.py`. From the `backtest` run record:

| Metric | Baseline value |
|---|---|
| `wape` | `<pending operator>` |
| `bias` | `<pending operator>` |
| `naive_wape` | `<pending operator>` |
| `naive_bias` | `<pending operator>` |
| `weekly_wape` | `<pending operator>` |
| `promo_days_wape` | `<pending operator>` |
| `promo_days_naive_wape` | `<pending operator>` |
| MLflow backtest run id | `<pending operator>` |

2. Keep the baseline table and record the data fingerprint:

```sql
CREATE TABLE workspace.retail_demo.gold_demand_forecast_f4_baseline AS
SELECT * FROM workspace.retail_demo.gold_demand_forecast;

-- data fingerprint: compare again right before the post-change run (V4)
SELECT
  (SELECT COUNT(*) FROM workspace.retail_demo.silver_sales) AS silver_sales_rows,
  (SELECT MAX(sale_date) FROM workspace.retail_demo.silver_sales) AS silver_sales_max_date,
  (SELECT COUNT(*) FROM workspace.retail_demo.gold_daily_sales) AS gold_daily_sales_rows,
  (SELECT MAX(sale_date) FROM workspace.retail_demo.gold_daily_sales) AS gold_daily_sales_max_date,
  (SELECT SUM(units_sold) FROM workspace.retail_demo.silver_sales) AS silver_units_total,
  (SELECT COUNT(*) FROM workspace.retail_demo.dim_promotion) AS dim_promotion_rows;
```

Fingerprint: `<pending operator>`

3. Run dataset 5 and dataset 6 of the unchanged `src/03_dashboard_queries.sql` and keep the output (dataset 5 actual weeks: `<pending operator>`; dataset 6 row count: `<pending operator>`).

---

## Post-change run

Deploy the F4 versions of `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql` and `genie/genie_space_setup.md`. Re-run the fingerprint query above first; it must equal the baseline (`<pending operator: equal / different>`). Then run `src/04_demand_forecast.py`.

## V1. Backtest interval metrics (T033)

From the `backtest` run (MLflow run id `<pending operator>`):

| Item | Value |
|---|---|
| `interval_coverage` (PASS if 0.75–0.85) | `<pending operator>` |
| `interval_share_below_p10` | `<pending operator>` |
| `interval_share_above_p90` | `<pending operator>` |
| `promo_days_interval_coverage` | `<pending operator>` |
| `interval_crossed_rows_backtest` / `_share` | `<pending operator>` |
| params `quantile_low`, `quantile_high`, `coverage_target_min`, `coverage_target_max`, `quantile_model_*` logged | `<pending operator>` |
| tag `coverage_in_target` | `<pending operator>` |
| `WARNING:` line printed? | `<pending operator>` |

Result: `<pending operator: PASS / FAIL>`. If FAIL, stop and run T042 (section "R12 trial" below) before V2–V8.

## V2. Table invariants (T034)

```sql
SELECT
  COUNT(*) AS rows_total,
  COUNT_IF(NOT (forecast_p10 >= 0 AND forecast_p10 <= forecast_units AND forecast_units <= forecast_p90)) AS order_violations,
  COUNT_IF(forecast_p10 IS NULL OR forecast_p90 IS NULL OR forecast_units IS NULL) AS null_values,
  COUNT(DISTINCT model_set_run_id) AS run_ids,
  COUNT(DISTINCT model_version) AS v_point,
  COUNT(DISTINCT model_version_p10) AS v_p10,
  COUNT(DISTINCT model_version_p90) AS v_p90
FROM workspace.retail_demo.gold_demand_forecast;
```

Expected: 13,440 / 0 / 0 / 1 / 1 / 1 / 1. Output: `<pending operator>`. Also confirm `model_set_run_id` equals the `final` run id and that `DESCRIBE TABLE EXTENDED` shows the new comment: `<pending operator>`.

Result: `<pending operator: PASS / FAIL>`

## V3. Relative interval width versus backtest error (WAPE) (T036)

This compares width with forecast error, a proxy for US1-3; it is not a direct measure of day-to-day demand variability (plan-review warning 3).

| Metric | Value | PASS when |
|---|---|---|
| `interval_width_wape_spearman` | `<pending operator>` | > 0 |
| `interval_width_ratio_top_vs_bottom_decile` | `<pending operator>` | > 1 |

Result: `<pending operator: PASS / FAIL>`

## V4. Point forecast unchanged (T035)

| Metric | Baseline | Post-change | Equal? |
|---|---|---|---|
| `wape` | `<pending operator>` | `<pending operator>` | |
| `bias` | `<pending operator>` | `<pending operator>` | |
| `weekly_wape` | `<pending operator>` | `<pending operator>` | |
| `promo_days_wape` | `<pending operator>` | `<pending operator>` | |

```sql
SELECT
  COUNT(*) AS joined_rows,
  COUNT_IF(b.forecast_units <> n.forecast_units) AS differences
FROM workspace.retail_demo.gold_demand_forecast_f4_baseline b
FULL OUTER JOIN workspace.retail_demo.gold_demand_forecast n
  ON b.sale_date = n.sale_date AND b.store_id = n.store_id AND b.product_id = n.product_id;
-- also: COUNT_IF(b.store_id IS NULL OR n.store_id IS NULL) must be 0
```

Output: `<pending operator>` (expected 13,440 joined rows, 0 differences). Then `DROP TABLE workspace.retail_demo.gold_demand_forecast_f4_baseline;` (`<pending operator: dropped>`).

Result: `<pending operator: PASS / FAIL>`

## V5. Dashboard (T037)

- Dataset 5 forecast rows satisfy `units_p10 <= units <= units_p90`: `<pending operator>`
- Dataset 5 actual rows have NULL `units_p10` / `units_p90` and equal the baseline output: `<pending operator>`
- Widget: band or two thin lines (record which): `<pending operator>`; widget description carries the dataset 5 `Note:` text: `<pending operator>`
- Dataset 6 returns 20 rows: `<pending operator>`

Result: `<pending operator: PASS / FAIL>`

## V6. Registry (T038)

| Model | `@champion` version | `model_set_run_id` tag | `model_role` tag |
|---|---|---|---|
| `workspace.retail_demo.demand_forecast` | `<pending operator>` | `<pending operator>` | `point` |
| `workspace.retail_demo.demand_forecast_p10` | `<pending operator>` | `<pending operator>` | `p10` |
| `workspace.retail_demo.demand_forecast_p90` | `<pending operator>` | `<pending operator>` | `p90` |

Tags equal each other and the table's `model_set_run_id`: `<pending operator>`. `mlflow.sklearn.load_model("models:/workspace.retail_demo.demand_forecast@champion")` loads and predicts: `<pending operator>`.

Result: `<pending operator: PASS / FAIL>`

## V7. Genie (T039)

Update the live space from `genie/genie_space_setup.md` (table row, the forecast instruction block, the tenth sample question).

- "What is the likely range of daily demand for Cola 2.25L at Cordoba Shopping next week, and what is the worst case?" answers with p10 and p90 and the "about 8 in 10" wording: `<pending operator>`
- The nine existing sample questions still return results: `<pending operator>`

Result: `<pending operator: PASS / FAIL>`

## V8. Failure path and alias recovery (T040, optional)

In a scratch schema (`catalog`/`schema` widgets), make the p90 registration fail (for example an invalid model name). Expected: the notebook stops; `gold_demand_forecast` and the three `champion` aliases are unchanged. Then point one alias at another version, confirm the `model_set_run_id` tags differ, and restore it per the recovery note in section 3 of the notebook.

Output: `<pending operator / not run>`

Offline note (not a substitute for V8): a scratch run of the notebook with stubbed Spark and MLflow on the test fixtures, with the p90 registration made to raise, stopped with no version tags, no alias moves and no `gold_demand_forecast` write (see implementation-report.md).

---

## R12 trial (T042, only if V1 is outside 0.75–0.85)

Run this in a scratch cell of `src/04_demand_forecast.py` after section 1 (it needs `features`), paste the printed table below, and keep the code here so the chosen values can be re-run (tasks-review warning 4). It never touches the reported backtest window or the point model.

```python
import itertools

import pandas as pd

from forecast_lib import (QUANTILE_HIGH, QUANTILE_LOW, TARGET, HORIZON, interval_coverage, model_input,
                          order_intervals, split_backtest, train_model, train_quantile_model)

train, _, _ = split_backtest(features)  # the reported backtest window stays untouched
inner_cutoff = train["sale_date"].max() - pd.Timedelta(days=HORIZON)
inner_train, inner_test = train[train["sale_date"] <= inner_cutoff], train[train["sale_date"] > inner_cutoff]
X_inner = model_input(inner_test)
point = pd.Series(train_model(inner_train).predict(X_inner), index=inner_test.index)
rows = []
for leaf, lr, iters in itertools.product([40, 100, 200], [0.08, 0.05], [400, 200]):
    params = dict(min_samples_leaf=leaf, learning_rate=lr, max_iter=iters)
    low = train_quantile_model(inner_train, QUANTILE_LOW, **params).predict(X_inner)
    high = train_quantile_model(inner_train, QUANTILE_HIGH, **params).predict(X_inner)
    bands, crossed = order_intervals(low, point, high)
    cov = interval_coverage(inner_test[TARGET], bands["forecast_p10"], bands["forecast_p90"])
    rows.append({**params, **cov, "crossed_rows": crossed})
trials = pd.DataFrame(rows)
print(f"inner split: train through {inner_cutoff.date()}, {len(inner_test):,} test rows")
print(trials.to_string(index=False))
```

Trial table: `<pending operator, only if V1 fails>`. If a setting reaches the band, put it in `QUANTILE_PARAMS` in `src/forecast_lib.py` (never `DEFAULT_PARAMS`), re-run the offline checks and repeat V1–V8. If none does, escalate: SC-001 or a calibration decision must change.
