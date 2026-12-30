# Research: Forecast prediction intervals (F4)

**Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

Sources: `docs/plan.md` (F4), the local code on `nsandrin-clean` (`src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md`, `README.md`, `tests/`, `.github/workflows/ci.yml`, `pyproject.toml`, `requirements-test.txt`), the accepted F1 contract (`specs/001-ci-pipeline/contracts/ci-checks.md`) and the F4 specify review (`reviews/specify-review.md`). Each decision has the form Decision / Rationale / Alternatives. R9–R13 answer the five warnings in the specify review.

No live Databricks, MLflow or Odoo call was made. No local Python environment with scikit-learn was available, so timing figures in R8 are budgets to be checked during implementation, not measurements.

---

## R1. How the low and high models are trained

**Decision**: Use the same `HistGradientBoostingRegressor` pipeline as the point model, with `loss="quantile"` and `quantile=0.1` or `0.9`. The library gets one shared private builder (encoder + regressor) used by `train_model` (point, unchanged signature and defaults) and a new `train_quantile_model(train, quantile, **params)`. Quantile models use `QUANTILE_PARAMS`, which equals `DEFAULT_PARAMS` with only the loss changed (`loss="quantile"`). The quantile level is passed separately. Same features (`FEATURES`), same rows, same `OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=nan)`, same `random_state=42`.

**Rationale**:
- The F4 entry asks for "two extra models with quantile loss … reusing the same features". scikit-learn's `HistGradientBoostingRegressor` supports `loss="quantile"` since 1.1. The test pin is 1.6.1 and the notebook installs `scikit-learn>=1.4`, so no new dependency is needed.
- A shared builder guarantees FR-001 (same features, rows and categorical handling) by construction, and keeps `train_model(train, **params)` and `DEFAULT_PARAMS` byte-for-byte equal in behaviour (FR-002).
- `random_state` and deterministic data give reproducible predictions (FR-003). HistGB is deterministic for a fixed seed when early stopping is off. Early stopping is `"auto"`, which turns on only above 10,000 rows, and then uses a seeded split. The point model already relies on this.
- The models remain plain scikit-learn `Pipeline` objects, so the README promise ("only standard scikit-learn classes … Model Serving can serve it without custom code") holds for all three.

**Alternatives considered**:
- *One model predicting mean and variance, then a parametric interval (for example negative binomial)*: closer to how the data is generated, but not what F4 asks for, and it needs custom distribution code.
- *Conformal intervals around the point model only*: no extra models, but F4 explicitly asks for two quantile-loss models.
- *LightGBM or another library*: new runtime dependency; rejected.

## R2. Ordering rule: clip, not sort (FR-004, FR-005)

**Decision**: Clip. For each row, in this order:
1. Floor all three values at 0.
2. `low = min(low, point)` and `high = max(high, point)`.
3. Round all three to one decimal.

The point forecast is never changed except for the rounding it already gets today. Because rounding to a fixed grid is monotone (if a ≤ b then round(a) ≤ round(b)), the order holds after rounding. The same library function `order_intervals` is used in the backtest and in scoring.

**Rationale**:
- Sorting would sometimes swap the point forecast with a crossing quantile and change `forecast_units`. That breaks US1 scenario 5 and FR-002 (published values unchanged) and would change the point WAPE.
- Clipping leaves `forecast_units` identical to today's value, so dataset 6, Genie and any query on the column are unaffected (FR-020, SC-003).
- The F4 entry offers clipping as an option ("or clip p10 and p90 to the point forecast").
- Flooring before clipping means a negative quantile prediction never ends up below 0, and the point value from the Poisson model is already > 0.

**Alternatives considered**:
- *Sort the three values*: simple, but it can change the point forecast (see above).
- *Monotone constraints or joint training*: no support in HistGB across separate quantile models.
- *Round first, then order*: also valid, but ordering first keeps the counting of crossed rows (R3) based on raw model output.

## R3. Counting reordered rows (FR-006)

**Decision**: `order_intervals` also returns the number of rows where the raw low was above the raw point or the raw high was below it, counted after flooring at 0 and before rounding. The backtest logs it as `interval_crossed_rows_backtest`, the final run as `interval_crossed_rows_forecast`, and both runs also log the matching share of rows (`…_share`). Rows only floored at 0 (negative low, no crossing) are not counted as reordered. They are a normal effect of quantile loss on slow movers and are not a model problem.

**Rationale**: The edge case asks that crossing be visible as a model-health signal. Counting floor-only rows would mix in an expected effect.

**Alternatives**: Count every row the rule changed in any way. Rejected because it would flag most zero-sales pairs.

## R4. Registration: three registered models (FR-014, FR-015, FR-016)

**Decision**: Register three Unity Catalog models, all logged in the same MLflow run (`final`):

| Model | Content | Alias |
|---|---|---|
| `workspace.retail_demo.demand_forecast` | point model, unchanged | `champion` |
| `workspace.retail_demo.demand_forecast_p10` | 10th percentile model | `champion` |
| `workspace.retail_demo.demand_forecast_p90` | 90th percentile model | `champion` |

Each version gets the tags `model_set_run_id=<run id>` and `model_role=<point|p10|p90>` (see [contracts/mlflow-tracking.md](./contracts/mlflow-tracking.md)).

The three `champion` aliases are moved only after all three versions are registered. Scoring uses the three in-memory models trained in that same run, as today's notebook does for the point model. A consumer that loads the set from the registry loads the three `@champion` versions and checks that their `model_set_run_id` tags are equal.

**Rationale**:
- FR-015: `demand_forecast@champion` keeps returning the same point forecast with the same signature, so nobody loading it today needs a migration.
- A single combined model would need a custom `mlflow.pyfunc` wrapper that returns three columns. That breaks the "no custom code" promise in the README, and under the existing name it changes the output of `demand_forecast@champion` (FR-015). Under a new name it duplicates the point model.
- Three models in one run, with the run-id tag and aliases moved last, satisfy FR-016 ("never a mix of versions from different runs"). A failure while registering the second or third model leaves new versions without an alias. The `champion` aliases still point to the previous complete set, and the notebook stops before scoring (FR-017).
- The names follow the column names `forecast_p10` and `forecast_p90`, so the mapping is obvious to readers of the table and the README (SC-007).

**Alternatives considered**:
- *One pyfunc model returning (p10, point, p90)*: rejected, see above.
- *Three versions of one registered model with aliases `point`, `p10`, `p90`*: allowed by the F4 wording. But versions of one model are meant to be successive candidates of the same model, so `champion` would no longer mean "the model to use". It also breaks FR-015 because `champion` and `point` would compete.

## R5. Version traceability in the table (FR-008; review warning 5)

**Decision**: Keep `model_version` (INT) with its current meaning, the point model version, and add `model_version_p10` (INT) and `model_version_p90` (INT). Add `model_set_run_id` (STRING), the MLflow run id that produced all three. The table comment names the three model names, their versions and the run id. See [contracts/gold-demand-forecast.md](./contracts/gold-demand-forecast.md).

**Rationale**:
- With three registered models (R4), one integer cannot identify the set. Keeping `model_version` unchanged means no existing query changes meaning.
- Dataset 6 reads only `store_id`, `product_id` and `forecast_units`, and Genie is pointed at `forecast_units` and `forecast_accuracy`. Neither reads `model_version`, so additions are safe (FR-020).
- `model_set_run_id` makes FR-016 checkable with one SQL query (every row has one run id, equal to the tag on each version).

**Alternatives**: A single STRING such as `"12/7/7"`. It is harder to join to the registry and changes the column type. Rejected.

## R6. Coverage metrics (FR-009–FR-012)

**Decision**: A library function `interval_coverage(actual, low, high) -> dict` returns `coverage` (share with low ≤ actual ≤ high, inclusive), `share_below` (actual < low) and `share_above` (actual > high). The three shares sum to 1, and an empty input raises `ValueError`. The backtest computes it on the ordered and rounded values (US2 scenario 5) for all test rows and for promotion days (`discount_pct > 0`, the same filter as `promo_days_wape`). It logs:

- metrics: `interval_coverage`, `interval_share_below_p10`, `interval_share_above_p90`, `promo_days_interval_coverage`, `interval_crossed_rows_backtest`, `interval_crossed_rows_backtest_share`;
- params: `quantile_low=0.1`, `quantile_high=0.9`, `coverage_target_min=0.75`, `coverage_target_max=0.85`, plus every `QUANTILE_PARAMS` entry with the prefix `quantile_model_`.

A library function `coverage_warning(coverage, target=(0.75, 0.85)) -> str | None` returns the warning text, or `None` when coverage is inside the band. The notebook prints the text with a `WARNING:` prefix, calls `warnings.warn` and continues (FR-012). Coverage is counted per store × product × day row, not weighted by units (spec Assumptions).

**Rationale**: Pure functions on arrays can be tested on hand-made inputs without the hosted platform (FR-013). Logging the shares below and above shows which side misses, which a single coverage number cannot.

**Alternatives**: Unit-weighted coverage. Rejected by the spec Assumptions. A pinball-loss metric could be added later, but it is not required.

## R7. Dashboard dataset 5 shape (FR-018, FR-019)

**Decision**: Keep the long format (`week`, `category`, `series`, `units`) so the existing line chart keeps working, and add two columns, `units_p10` and `units_p90`. They are NULL on `actual` rows, and on `forecast` rows they hold `SUM(forecast_p10)` and `SUM(forecast_p90)` per week and category. The header comment's `Widget:` line and a new `Note:` line say that the band is the weekly sum of daily 10th and 90th percentile estimates and is wider than a true weekly 80% interval. See [contracts/consumers.md](./contracts/consumers.md).

**Rationale**:
- Existing widget settings (`y = units`, `color = series`) are unchanged. The band columns are additive.
- Sums of ordered daily values stay ordered, so low ≤ forecast ≤ high holds per week (US3 scenario 1).
- `sqlfluff` rules LT01 and LT02 apply to the new lines as to the rest of the file.

**Alternatives**: Two extra series (`forecast_p10`, `forecast_p90`) in the long format. This draws two extra lines, not a band, and would mislabel them as series of the same kind. Rejected. A separate dataset 5b would duplicate the forecast query. Rejected.

## R8. Tests and the CI time budget (FR-023, SC-006)

**Decision**: New tests go in `tests/test_forecast.py`, which already holds the forecast-library tests. They use the existing session fixtures (`panel`, `features`) and one new session-scoped fixture that runs `split_backtest(features)` and trains the point, p10 and p90 models once with default parameters. Test groups:

1. **Point model unchanged (characterisation)**: written and committed before any library change. It records the fixture backtest predictions of `train_model(train)` (sum, min, max and the first 5 values, with `pytest.approx(rel=1e-9)`) and asserts `DEFAULT_PARAMS` equals its literal value.
2. Quantile models train and predict one value per row, deterministically (two fits give identical predictions).
3. `order_intervals` on hand-made crossing, negative and rounding-edge inputs (for example 0.04 / 0.05 / 0.06, and low 2.26, point 2.25), including the crossed-row count.
4. `interval_coverage` on known inputs (10 actuals, 8 inside, 1 on a boundary, 1 outside; zero actual with zero low) and `coverage_warning` at 0.74, 0.75, 0.85 and 0.86.
5. An end-to-end check on the fixture: ordered fixture forecast rows satisfy 0 ≤ low ≤ point ≤ high, with one decimal.

Budget: the new tests add at most 10 s to the suite, checked with `--durations=5`. The CI test step has a 1-minute timeout (`.github/workflows/ci.yml`), and the last recorded full run took about 13 s (`specs/002-reliable-odoo-extractor/implementation-report.md`). The fixture backtest train set has about 420 rows (days 50–92 of 120 for 6 pairs), so three 400-iteration fits are expected to take a few seconds. If the measured time exceeds the budget, the quantile tests (not the characterisation test) may pass `max_iter=50`.

No new test dependency. `pyproject.toml` coverage scope is unchanged (it covers only the Odoo modules, by F2 decision).

**Rationale**: It keeps the F1 contract (test command, check names, timeout) unchanged. A characterisation test written before the change is the only way to prove SC-003 offline without a stored artefact.

**Alternatives**: A golden predictions CSV in `tests/fixtures`. Fine but heavier than five numbers. Rejected.

## R9. Review warning 1 — platform names in the spec (leakage)

**Decision**: Leave `spec.md` unchanged. The plan and design artefacts are the right place for platform and tool names (Databricks, MLflow, Unity Catalog, scikit-learn), and they use them freely. In the plan, "without Databricks" in FR-013 and FR-023 means "runs under plain pytest in the CI `test` job, with no workspace, tracking server or registry", and that is how the quickstart checks it.

**Rationale**: The warning does not block planning. The operator constraints limit this step to planning artefacts, and rewording requirements is a `/speckit-specify` or `/speckit-clarify` change. If the operator wants the wording fixed, the edit is limited to FR-013, FR-023, the Assumptions and Current State, with no change in meaning.

## R10. Review warning 2 — "widget description" when there is no dashboard-as-code

**Decision**: The repository already describes each widget in the dataset header comment of `src/03_dashboard_queries.sql` (`-- Widget: …`). That header is the "widget description" for US3 scenario 3. The task changes the dataset 5 `Widget:` line and adds a `Note:` line (R7). In the dashboard itself, the widget is built by hand from that comment (README "How to run it"). Adding the band and pasting the note into the widget description is a manual step, listed in the quickstart manual checks (V5) and in the README dashboard row. No task points at a dashboard JSON file; that file arrives with F8.

## R11. Review warning 3 — "variable products get wider ranges" (US1 scenario 3)

**Decision**: Do not make it a strict unit test. It is a statistical expectation and could be flaky on 6 fixture pairs. It is checked by hand on the demo data (quickstart V3), using numbers the notebook already has:
- For each store × product pair in the backtest, the relative width is `sum(p90 − p10) / sum(point)`. The pair's variability is its backtest `wape` from `accuracy_table`.
- Pass if the Spearman rank correlation between relative width and `wape` across the 480 pairs is positive, and the mean relative width of the 48 pairs with the highest `wape` is larger than that of the 48 with the lowest.
- The notebook prints both numbers after the backtest and logs them as `interval_width_wape_spearman` and `interval_width_ratio_top_vs_bottom_decile`. They are informational, with no warning.

**Rationale**: It turns a qualitative scenario into two numbers a reviewer can read, without a flaky gate.

## R12. Review warning 4 — reaching 75–85% coverage; is calibration in scope?

**Decision**: Post-hoc calibration (conformal adjustment, scaling the band) is **out of scope** for F4. The only lever allowed is the quantile models' own parameters (`QUANTILE_PARAMS`), and only if the first demo run misses the band. Procedure:

1. The first full run uses `QUANTILE_PARAMS` equal to `DEFAULT_PARAMS` except the loss.
2. If `interval_coverage` is outside 0.75–0.85, try a small, documented set of changes on an **inner split**: train on the backtest training data up to its last 28 days and measure on those 28 days, so the reported backtest window stays untouched. The set is `min_samples_leaf` ∈ {40, 100, 200} × `learning_rate` ∈ {0.08, 0.05} × `max_iter` ∈ {400, 200}. Fix the chosen values as constants in `QUANTILE_PARAMS` and record the trial table in the implementation report.
3. If no setting reaches the band on the inner split, stop and escalate. The spec's acceptance criterion would need to change, or calibration would have to be added as a new decision. Do not ship silently.

This keeps FR-002, because the point model's parameters never change, and FR-004, because there is still one ordering rule and no extra adjustment step that the backtest and scoring would both have to apply. A note for reviewers: quantile gradient boosting fitted on the same data it is scored against tends to under-cover slightly out of sample, so a miss on the low side (about 70–75%) is the most likely failure. The lever for that is regularisation (larger `min_samples_leaf`, fewer iterations).

**Alternatives**: Split conformal calibration on the inner window. It is more robust, but it adds a calibration offset that must be stored and applied at scoring, which is a second rule to keep consistent. Kept as the documented next step if R12.3 triggers.

## R13. Partial failure (FR-017)

**Decision**: The notebook order is: (1) train all three final models; (2) log and register all three in one run; (3) only then move the three `champion` aliases; (4) score, order and write the table and comment. Any exception stops the notebook and the job task before step 4, so `gold_demand_forecast` keeps the previous complete set. The backtest also trains all three models before it writes `forecast_accuracy`. That table holds only point-forecast error and keeps its current behaviour.

**Rationale**: Notebook cells run top to bottom, and an uncaught exception fails the Lakeflow Jobs task. No transaction across the registry and the table is needed, because the table is written last and in one overwrite.
