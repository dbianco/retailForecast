# Review — specify — 2026-12-28

verdict: PASS

## Summary
The spec covers every scope item and acceptance criterion of the F5 entry in docs/plan.md, and its "Current State" notes match the local code (seed script, extractor field list, CRM pipeline, forecast library). Nothing blocks planning; the findings below are warnings for the plan to settle.

## Findings
- category: coverage
  severity: warn
  detail: F5 asks for a "New feature `b2b_known_units` per store, category and day in `forecast_lib.py`" and a "Backtest comparing the forecast with and without the B2B feature". FR-011 ("B2B units are added as known demand next to the model output, not learned by the model") reads "feature" as an additive known-demand series, not a model input. The reasoning is sound: Current State line 18 and the Assumptions say retail history holds no B2B deliveries, and F5's own acceptance wording ("higher ... by roughly the contract's daily units") implies an additive effect. But this departs from the literal plan wording. It is listed as a default for `/speckit-clarify` in the last Assumptions bullet, and that confirmation should happen before or during planning so the plan does not reopen it.
- category: coherence
  severity: warn
  detail: FR-012 adds B2B rows per store, category and day with no product to `gold_demand_forecast`. The Assumptions say F5 "follows F4's `gold_demand_forecast` contract ... and extends it only with B2B rows and the marker column". F4's accepted contract (specs/004-forecast-prediction-intervals/contracts/gold-demand-forecast.md, data-model.md:44-54) lists `product_id` as "unchanged" and requires that all rows share one `model_set_run_id`, `model_version`, `model_version_p10` and `model_version_p90`, with no NULL in the three forecast columns. The spec does not say what B2B rows carry in `product_id` (NULL or a sentinel) or in the model-version and run-id columns. It also does not say that F4's validation (V2) and consumers.md must be updated for mixed-grain rows. Dataset 6 (src/03_dashboard_queries.sql:101-103) joins on `product_id`, so a NULL product silently drops B2B rows there. FR-020 covers this in general ("documented choice per consumer"), but the plan must write down these column values and the dataset 5/6 choices explicitly.
- category: leakage
  severity: warn
  detail: Beyond the artifacts F5 itself names (`b2b_known_units`, `gold_demand_forecast`, `forecast_lib.py`, Odoo, tags), the spec names platforms and tools: FR-005, FR-022 and SC-007 say "without Databricks", FR-007 says "Odoo Community (no Enterprise-only features)", and FR-018 names the WAPE metric. Current State names Odoo models and fields (`crm.lead`, `expected_revenue`, `date_closed`, `tag_ids`). Current State is labeled as observation, not requirement, and specs 002–004 were accepted with the same convention (see 004's specify-review leakage warning). So this does not block planning. Still, the checklist item "No implementation details (languages, frameworks, APIs)" is marked [x] without noting these platform names.
- category: gaps
  severity: warn
  detail: FR-006 makes the contract end date or term optional ("optionally an end date or term"), and FR-010 says "end, if any". But FR-008 requires the seed to include "contracts that ended before it", and the Assumptions rely on seed terms to keep stores without active contracts for SC-002. So the end date or term is in practice a required structured field for the seed, the extractor and the pipeline. The plan must include it in the FR-007 representation decision (date vs. term in months), not only the category and start date.
- category: gaps
  severity: warn
  detail: The edge case "Lakehouse already holds opportunity extracts from before this feature" (spec line 103) says only that the change "must state how existing data gets the new fields ... without moving F2 watermarks incorrectly". The backfill strategy (a one-time full re-extract, a watermark reset, or a reseed) is left open. It touches F2's watermark contract (specs/002-reliable-odoo-extractor) and F3's id-snapshot reconciliation, so the plan must choose one and show that both contracts still hold (FR-009).
- category: gaps
  severity: warn
  detail: Four material defaults are resolved in the spec, not left as [NEEDS CLARIFICATION]: additive vs. model input (FR-011), separate category-level B2B rows (FR-012), a 28-day all-store net-price window (FR-002), and contracts without an end date treated as ongoing. They are listed for `/speckit-clarify`. None blocks `/speckit-plan`, but if clarify changes any of them, FR-011–FR-013, FR-017, SC-001 and SC-003 will need rework.

## Checklist
- Coverage of F5 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
