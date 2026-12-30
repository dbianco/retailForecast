# Review — tasks — 2026-12-28

verdict: PASS

## Summary
tasks.md covers every point of the F4 entry. Its tasks follow the plan's decisions (clip rule, three registered models with aliases moved last, additive table columns, long-format dataset 5, characterisation test first) and fit the current local code on nsandrin-clean. Each of the five plan-review warnings maps to named tasks, and no open gap blocks implementation. The findings below are warnings only.

## Findings
- category: coherence
  severity: warn
  detail: T024 says "run `order_intervals` on the test predictions into separate columns; log `interval_coverage`, `interval_share_below_p10`, `interval_share_above_p90`, `promo_days_interval_coverage` …", but it never says that these metrics, the `coverage_warning` input and the R11 per-pair relative width must be computed from the ordered and rounded `forecast_p10`/`forecast_p90` columns rather than the raw quantile predictions. spec US2 scenario 5, FR-004 ("one documented rule applied in both the backtest and the published forecast") and data-model.md §4 ("The values are the ordered and rounded ones (US2-5)") require this. Add it to T024 so an implementer cannot compute coverage on the raw output.
- category: coherence
  severity: warn
  detail: "Within Each User Story" says "notebook sections in file order (backtest, final, scoring) when edited by one person". But the phase order edits the final run and scoring first (T016–T018 in US1) and the backtest later (T024 in US2). Nothing breaks, because the sections are independent cells. Still, the note contradicts the phase sequence, and it also contradicts plan.md "Implementation outline", which lists the backtest (step 3) before the final run (step 4). Either reword the note or say that US1 deliberately edits sections 3–4 before section 2.
- category: gaps
  severity: warn
  detail: T035 (V4) checks that backtest `wape`, `bias`, `weekly_wape`, `promo_days_wape` and every `forecast_units` value equal the T002 baseline. That only holds if the source data and the non-F4 code are the same in both runs. T002 says "before any F4 code reaches the workspace", but neither task says that the pipeline and the data generator must not be re-run between the baseline run and the post-change run. Neither task records a data fingerprint either, such as the `gold_daily_sales` row count and `MAX(sale_date)`. The working tree also holds uncommitted F3 changes (`src/pipeline/crm_pipeline.sql`, `src/01_generate_data.py`) that could be deployed at the same time. Record a fingerprint in T002 and compare it in T035, so a V4 failure cannot come from data drift.
- category: gaps
  severity: warn
  detail: T042 (conditional R12 tuning) says to record the trial table in `implementation-report.md`, but it does not say where the inner-split trial code runs or how it is kept. No task adds it to the repository, and the notebook and library tasks do not cover it. If T042 triggers, the chosen `QUANTILE_PARAMS` values would rest on a table nobody can re-run. Name where the trial runs (for example a scratch notebook cell whose code is pasted into the report next to the table). This is conditional and does not block the other tasks.
- category: coherence
  severity: warn
  detail: T017 logs `interval_crossed_rows_forecast` and `…_share` "to the `final` run (reopen it by run id or compute before the run closes)". In the current notebook, scoring (section 4, src/04_demand_forecast.py:134) runs after the `with mlflow.start_run(run_name="final")` block has closed (lines 111–122). The alias is set after that block (line 125). If the implementer picks "compute before the run closes", the `order_intervals` call on `future` has to move into section 3, before the alias moves. That is harmless, but it changes the section boundaries T016 describes. Picking one option, preferably reopening the run by id, would leave less to decide during implementation.

## Checklist
- Coverage of F4 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
