# Review — specify — 2026-12-28

verdict: PASS

## Summary
The repaired spec covers every F6 point, resolves the prior blocking conflict with one satisfiable generator rule set (recovery delivery after each run plus a defined pre-stock-out tail), addresses all four prior warnings, and matches the accepted F4/F5 forecast contracts; only minor warnings remain for the plan.

## Findings
- category: gaps
  severity: warn
  detail: Prior blocking finding (history/specify-1, "The generator MUSTs cannot all hold") is resolved. FR-006(b) now requires "a recovery delivery, off-cycle if needed, ... on the first unflagged day after each flagged run". FR-005 defines the "pre-stock-out tail" as the only place an unflagged day may have zero stock. FR-004 forbids receipts "on every pre-stock-out tail day after the sell-out day". US1.3, US1.5, the new US1.6, SC-002, Key Entities and the edge cases all use the same rule. The trial figures in Current State agree with themselves: 3,309 runs minus the 3 first-day runs gives the 3,306 sell-out days, and 3,306 + 17 = 3,323 tail days. A residual wording gap remains for a stretch of unflagged days that has no sales and no sell-out day ("if that stretch has no sales at all, the whole stretch is the tail"). FR-004 and FR-006(a) only bar deliveries "after the sell-out day", so neither one forbids a cycle delivery in such a stretch. The ban follows only from FR-005 (zero stock on tail days) together with the FR-003 balance, and from the edge case "Unflagged days between two runs with no sales at all: no delivery". The plan and tests should state outright that an all-tail stretch has no receipts.
- category: gaps
  severity: warn
  detail: FR-006 asks for two sizings at once: "enough buffer that stock stays positive until the next delivery", and a last delivery before a run "sized so stock reaches exactly zero on the sell-out day". FR-004 also says "units received MUST never be negative". These conflict when an earlier delivery's buffer is larger than all the sales up to the sell-out day: the last delivery would then have to be negative, or zero. If it is zero, stock does not end at zero on the sell-out day. The generator knows its future sales, so a look-ahead sizing can always meet all three rules, and the Current State trial found 0 violations. The spec also leaves the sizing method to the plan ("the plan still owns the sizing method"). The plan must still pick a method that caps the buffer by the sales left before the next sell-out day, and the same applies to the opening stock (FR-003: "sized like a delivery ..., including the exact sell-out sizing").
- category: gaps
  severity: warn
  detail: The prior warnings are resolved in the spec, and the decisions still belong to the plan. FR-010 now says the run identifier is "NULL until F4 is built". FR-003 gives the opening-stock rule. FR-015 makes the plan "record whether it changes the job order or where `gold_stock_cover` is computed, and justify any file it touches outside the F6 'Touches' list". This matters because `databricks.yml:35-40` runs `refresh_pipeline` before `demand_forecast`. The F4 build order for the suggested order quantity (Assumptions, "F4 dependency") is also left for the plan to record. None of these blocks planning.
- category: leakage
  severity: warn
  detail: The spec names tools, files and code: "Databricks SQL alerts" and "Free Edition" (FR-018, US4.5), `src/01_generate_data.py`, `rng.random(...) < 0.01`, `databricks.yml` and `tests/` (Current State), `genie/genie_space_setup.md` (FR-020), "CI" (FR-021, SC-007), and `forecast_p90` / `model_set_run_id` (FR-010, FR-013). Each of these is a deliverable named in `docs/plan.md` F6 ("A Databricks SQL alert", the touched files, `silver_inventory`, `gold_stock_cover`) or a column fixed by the accepted F4/F5 contracts. I checked them: `forecast_p90`, `model_version` and `model_set_run_id` are in specs/004 data-model.md, and `demand_type` 'retail'/'b2b' with `product_id` NULL for b2b is in specs/005 data-model.md. Current State is labelled "planning context, not requirements". Acceptable as named contracts; how things are built is not specified.

## Checklist
- Coverage of F6 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
