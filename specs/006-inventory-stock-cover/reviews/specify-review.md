# Review — specify — 2026-12-28

verdict: PASS

## Summary
The amended spec covers every F6 point. The planning-time amendment (FR-006(a2), US1.5, and the edge cases at spec.md:122-123) is consistent and can be satisfied. It resolves the specify-1 blocking finding and the specify-2 warnings, and it matches the accepted F4/F5 forecast contracts. Only wording warnings remain.

## Findings
- category: gaps
  severity: warn
  detail: FR-006(a2) (spec.md:147) says a cycle day "gets no delivery when the units sold from that day through the sell-out day are too few for every remaining delivery to be at least one unit". It does not say which day to drop when two or more cycle days in the same stretch fail this test together. Dropping one day changes how many deliveries remain, so the test for the other days changes too. Read on its own, the spec allows more than one valid set of delivery days, and US1.5 (spec.md:40) lists the delivery days as an exact set. The plan already fixes the order (plan.md:118, research R3: "drop the offending day closest to the sell-out day, recompute"), and its tests check that rule, so planning is not blocked. Tasks and tests should cite R3 as the deciding rule rather than the spec wording alone. I checked the example in the amendment: a sell-out day that sells 1 unit, after a day that must end with at least 1 unit, can receive only 1 − 1 = 0 units. That is correct, and US1.5's "every listed delivery has units received above zero" follows from it.
- category: coherence
  severity: warn
  detail: Two definitions of the tail are narrower than FR-005 (spec.md:146). (1) US1.3 (spec.md:38) defines the pre-stock-out tail in parentheses as days that lie "between the sell-out day and the next flagged run, with no sales in between". That leaves out the whole-stretch tail with no sell-out day, which FR-005 includes ("if that stretch has no sales at all, the whole stretch is the tail") and which the edge cases at spec.md:119 and spec.md:123 rely on. (2) The edge case at spec.md:116 says "only zero sales before a first-week run", but FR-003 (spec.md:144) sets opening stock to zero for any first run with no sales before it, whatever its date. FR-003 and FR-005 decide both cases, so this is wording only. Tests should be written against FR-003 and FR-005, not against the parenthesis or "first-week".
- category: gaps
  severity: warn
  detail: The "Current State" trial (spec.md:21) still reports "0 violations" for "the inventory rules in FR-003 to FR-006 ... using simple buffer sizing". That trial ran before the amendment and before US1.5 required every delivery to be above zero. The edge case at spec.md:122 cites a different, later planning trial: "10 of 90,172 cycle days". The section is labelled planning context, not requirements, so nothing is binding here. Still, a reader may take the two trials for one. A one-line note that the earlier trial came before FR-006(a2) would make this clear.
- category: leakage
  severity: warn
  detail: The spec names tools and code: "Databricks SQL alerts" and "Free Edition" (FR-018, US4.5), `src/01_generate_data.py` and `rng.random(...) < 0.01` (Input, Current State; confirmed at src/01_generate_data.py:198), `databricks.yml` (Current State, FR-015), `genie/genie_space_setup.md` (FR-020), "CI" (FR-021, SC-007), and `forecast_p90` / `model_set_run_id` (FR-010, FR-013). Each is either a deliverable named in docs/plan.md F6 or a column in an accepted contract. I checked the columns: `forecast_p90`, `model_version` and `model_set_run_id` are in specs/004 data-model.md:48-51, and `demand_type` 'retail'/'b2b' with `product_id` NULL for b2b is in specs/005 data-model.md:86-87. Current State is labelled planning context. They are acceptable as named contracts. The spec does not prescribe how anything is built.
- category: coverage
  severity: warn
  detail: Every F6 point is covered, and all prior findings are resolved. These items are listed so the coordinator can see they were checked; nothing needs fixing. F6 scope: mask kept and stock derived from it (FR-001, FR-003 to FR-006); Poisson zero-sales days are not stock-outs (FR-005, US1.3); `silver_inventory` and `gold_stock_cover` with stock ÷ (7-day forecast ÷ 7) (FR-008 to FR-011, US2.2); order quantity from lead-time forecast plus F4 p90 safety stock minus stock (FR-013, US3.1); SQL alert below 3 days (FR-016 to FR-018). F6 acceptance: zero stock and zero sales on flagged days, and no negative stock (FR-004, SC-001); one row per pair for the latest date (FR-009, SC-004); alert fires when one product's stock is set low (FR-017, SC-006). Touches: generator, pipeline, dashboard dataset (FR-019), README (FR-020). Prior findings: the specify-1 blocking conflict is resolved by the recovery delivery and the tail rules (FR-005, FR-006(b)). The specify-2 warning about receipts in an all-tail stretch is now stated outright (spec.md:123: "no delivery of any kind ... units received are zero on every day of the stretch"). The specify-2 warning about buffer versus exact sell-out sizing is handled by FR-006(a2) and plan R2/R3. The edge case "Forecast without F4 columns" (spec.md:130) stays binding. Plan-1 blocked on it, and the current plan says it holds through R16 (plan.md:100), which the next plan review must confirm.

## Checklist
- Coverage of F6 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
