# Review — plan — 2026-12-28

verdict: PASS

## Summary
The repaired plan covers every F6 point and resolves the plan-2 day 0 blocker with option (a): day 0 is an ordinary cycle day and the opening stock is a separate anchor. R2, R3, data-model V8 and §3, quickstart §2 and contracts/inventory-files.md guarantee 4 now agree with spec US1.5 and FR-003 to FR-006 without a spec change. The plan-1 and plan-2 warnings are each resolved or traced, and only non-blocking warnings remain.

## Findings
- category: coherence
  severity: warn
  detail: Plan-2 blocker resolved; this item records the check. R2 (research.md:62-70) now indexes a sequence whose anchor is the opening stock at `r_0 = 0`, and "Day 0 is a cycle day like any other ... it receives `units_received > 0` on day 0 *in addition to* the opening stock". The empty-range rule (`target_0 = ceil(SAFETY_DAYS × mu[0])`, `lower_0 = 1`, research.md:87) keeps the induction valid. I re-derived it: R3 at i = 1 gives `S(0, end) ≥ k`, so with `stock_0 = 0` both the invariant and `lower_0 ≤ upper_0` hold. R3 (research.md:118) treats day 0 as element 1, which can be dropped only when `S(0, end) < k`. V8 step 3 (data-model.md:63) compares "`D*` without the opening anchor" with the days that have `units_received > 0`. The infeasibility check `S(c, end) ≤ |{d ∈ D* real days : d > c}| + 1` matches R3's condition with c added back, and it also holds for c = 0. The day 0 assertions (data-model.md:67-70), quickstart §2 "Day 0" row and fixture cases (quickstart.md:42, 50-58) and contracts/inventory-files.md guarantee 4 say the same thing. They also agree with US1.5 (spec.md:40), which has no day 0 exception, and with FR-003 (spec.md:145), which says the opening stock is "sized like a delivery". The re-run figures are consistent: 134 + 343 + 3 = 480 pairs, and 92,561 − 92,427 = 134 deliveries (research.md:21, 30-34). No spec amendment was made, so specify-review.md stays valid.
- category: gaps
  severity: warn
  detail: One open item carries over from plan-2 and needs no plan change. Nobody has checked on a live Free Edition workspace that `get_json_object(to_json(struct(f.*)), ...)` resolves inside a Lakeflow materialized-view definition (R16, research.md:390). The plan places it as an early Phase B gate with a stop-and-report rule (plan.md:200, quickstart §6.3), which is the right place. `/speckit-tasks` must keep that gate before the alert, dashboard, README and Genie tasks. It must also keep the rule "do not switch to direct column references".
- category: gaps
  severity: warn
  detail: The plan-2 warning about the `inventory/` upgrade path is resolved in R6 (research.md:166), contracts/consumers.md:28, plan.md:21 and quickstart §6.7. The fix assumes that Auto Loader does not ingest the rewritten sales files a second time (default `cloudFiles.allowOverwrites = false`), and planning did not verify this. Quickstart §6.7 checks that `bronze_sales` keeps its row count and stops if it grows. `/speckit-tasks` should schedule §6.7 as an explicit Phase A task that comes with the README note, as plan.md:196 states, and not leave it as an optional workspace step.
- category: coherence
  severity: warn
  detail: Minor wording only. The first-trial table says "Opening stock zero | 3 pairs (the 3 pairs flagged on day 1)" (research.md:17). The rest of the artifacts count days from 0 and say these pairs are "flagged on day 0" (research.md:32, data-model.md:70, quickstart.md:43). In data-model §2, the parenthetical "(A day dropped by R3 stays infeasible ...)" (data-model.md:70) sits inside the day 0 seeded-data bullet, though it belongs to the general V8 infeasibility assertion. Neither problem blocks tasks. Tasks and tests should use the 0-based "day 0" wording.
- category: coverage
  severity: warn
  detail: Every F6 point is covered, so nothing needs fixing. The kept mask, with stock derived from it, is covered by R2–R5 and contracts/inventory-files.md. Poisson zero-sales days are not stock-outs ("Normal" state, data-model §3). `silver_inventory` and `gold_stock_cover` compute cover as stock × 7 ÷ the 7-day forecast (R6, R8, R9, contracts/pipeline-tables.md). The order quantity is lead-time forecast plus F4 p90 safety stock minus stock (R9, data-model §6, US3.1 worked example). The SQL alert fires below 3 days (R12, contracts/alert.md), with the Free Edition check as the first Phase B task (quickstart §6.1). The new dashboard dataset and the README data model are covered (R14, contracts/consumers.md). Each acceptance criterion has a check: flagged days have zero stock and zero sales (V4); no negative stock (V3); one row per pair for the latest date (pipeline-tables guarantee 1); the alert fires when one product's stock is set low (alert cases, quickstart §4). The plan-2 warnings are resolved: rounding near the threshold (R9 computes cover from `closing_stock × 7 / forecast_7d_units`, uses the 2.996 fixture, and documents it in the README, the alert header and the table comment), and the F1 timing baseline is cited (R15, plan.md Performance Goals). The F4 and F5 contracts are read and not changed. I found no `[NEEDS CLARIFICATION]` or `TBD` in the artifacts. The placeholder constitution is correctly treated as having no gates.

## Checklist
- Coverage of F6 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
