# Review — specify — 2026-12-28

verdict: ISSUES

## Summary
The spec covers every F6 point and agrees with the F4/F5 forecast-table contracts, but its generator requirements conflict with each other: a fixed delivery cycle per pair (FR-006) cannot meet "zero stock on flagged days, never negative, never zero on unflagged days" (FR-004, FR-005), so this must be resolved before planning.

## Findings
- category: gaps
  severity: blocking
  detail: The generator MUSTs cannot all hold. FR-004 says a flagged day has "zero closing stock and zero units sold" and "no delivery MAY arrive on a flagged day". With the balance in FR-003 ("closing stock = previous closing stock + units received − units sold"), the day after a flagged run starts with 0 stock. FR-006 says deliveries come "on a regular cycle (between 2 and 7 days, fixed per pair)", and the Edge Cases say "stock recovers only with the first delivery after the run". On any unflagged day between the run and the next cycle delivery that has sales above zero, stock either goes negative (breaks FR-004) or the sales file has to change (breaks FR-007). If those days had zero sales instead, they would be unflagged zero-stock days (breaks FR-005 and SC-002). Sales cannot change, demand averages 3–30 units/day (`base_daily_units` in `src/01_generate_data.py:118`), and there are about 3,355 flagged days, so this will happen thousands of times on demo data. The same problem appears before a run. Because a flagged day starts with 0 stock, the day before it must end at exactly 0. If that day or several days before it have zero sales from noise, they become unflagged zero-stock days, which breaks FR-005 ("only ... the day the last units are sold right before a flagged stock-out") and the edge case "Zero sales without a stock-out flag: ... stock stays positive". The spec has to change before planning. For example, it could allow an off-cycle recovery delivery on the first unflagged day after a run, and it could reword FR-005, SC-002 and the edge case to allow the zero-stock tail just before a flagged run. Then update US1.5, FR-006 and SC-002 to match.
- category: coherence
  severity: warn
  detail: FR-010 requires each `gold_stock_cover` row to show "the forecast's model version and run identifier". The run identifier (`model_set_run_id`) only exists with F4 (specs/004 data-model.md, `gold_demand_forecast` table). Yet Assumptions ("F4 dependency") and the Edge Case "Forecast without F4 columns" say stock cover and the alert work without F4. The plan should say that the run identifier is NULL until F4 lands, or that it waits for F4 like the order quantity does.
- category: gaps
  severity: warn
  detail: FR-015 leaves open how the cover gets the forecast from the same run, because the `retail_daily` job runs `refresh_pipeline` before `demand_forecast` (`databricks.yml:35-40`). The spec says "the plan decides how (job order or where the table is computed)". This is bounded and does not block, but the answer may touch `databricks.yml` or move `gold_stock_cover` out of the pipeline, neither of which is in F6's "Touches" list (`src/01_generate_data.py`, `src/pipeline/retail_pipeline.sql`, dashboard dataset, README). The plan should record which it picks and explain why it differs from the F6 Touches list.
- category: gaps
  severity: warn
  detail: FR-003 says "with opening stock defined for the day before the first day" but gives no rule for it, and the edge case "Stock-out on the first day of the period" needs opening stock of 0 for those pairs. This is fine to leave to the plan, but the plan needs a rule that meets FR-004 and FR-005 on day one.
- category: leakage
  severity: warn
  detail: The spec names tools and code: "Databricks SQL alerts", "Free Edition", `src/01_generate_data.py`, `rng.random(...) < 0.01`, `tests/test_generator.py`, `databricks.yml` and "CI" (Current State, FR-018, FR-021, SC-007). The checklist note says these are named deliverables in `docs/plan.md` F6 ("A Databricks SQL alert", "Free Edition check") or in the accepted F4/F5 contracts. That is acceptable here. The "Current State (input for planning)" section is planning context and should not be read as requirements.

## Checklist
- Coverage of F6 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: FAIL
