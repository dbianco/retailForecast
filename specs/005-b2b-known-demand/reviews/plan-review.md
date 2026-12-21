# Review — plan — 2026-12-21

verdict: PASS

## Summary
The plan covers every point of the F5 entry and is consistent with spec.md, but it implements the "feature" as an additive data product and leaves one pipeline-schema detail unstated for tasks.

## Findings
- category: coverage
  severity: warn
  detail: F5 Scope says "New feature `b2b_known_units` per store, category and day in `forecast_lib.py`". The plan (Design Decision 3, Summary) deliberately does not add a model feature: it adds a table `gold_b2b_known_units`, a column `b2b_units` and a helper `b2b_daily_units`. The deviation is justified (no contract volumes in history) and flagged for the README and PR. Tasks should still put a store x category x day known-units function in `forecast_lib.py` so the F5 wording is met, and the PR must say the deliverable is additive.
- category: coverage
  severity: warn
  detail: F5 acceptance criterion 2 ("backtest error does not get worse for stores without B2B contracts") is met only by construction (Design Decision 7). The regression guard asserting `forecast_total == forecast_units` for contract-less stores is the real check; tasks must include it.
- category: coherence
  severity: warn
  detail: spec.md FR-008, FR-009 and User Story 4 speak of running the backtest "with and without the B2B feature/input" and of a "stated tolerance" (SC-002, 1%). The plan and quickstart step 4 treat both runs as identical by construction and report contract stores without gating. Compatible, but the spec's "tolerance" language is moot. Optional: note it in the PR.
- category: coherence
  severity: warn
  detail: Plan Design Decision 6 and research R8 list `multiple_store_tags` and `multiple_category_tags` as blocking reasons. spec.md FR-010 does not list them (it says "no store, no category, no price, non-positive value, or no start date and no close date"). Consistent with the "one category per opportunity" assumption, but tasks and the README should include them in the documented reason list.
- category: gaps
  severity: warn
  detail: data-model.md says the extract requests `x_contract_start` only when `fields_get` lists it, so an Odoo without it extracts JSON without that column. `crm_pipeline.sql` reads `crm_lead` with `read_files` and `schemaHints` and the plan does not say how `silver_crm_opportunities.contract_start_date` behaves when the column is absent in all files (reference fails, or needs a schema hint or a null-safe expression). Tasks need an explicit step, with a DuckDB harness test covering the absent-field case, so the `start_date_fallback` path works.
- category: gaps
  severity: warn
  detail: `docs/decisions/` does not exist yet and the plan lists `docs/decisions/005-crm-category-representation.md` as a deliverable. This is fine for planning, but the tasks must create the file (FR-012, SC-005).

## Checklist
- Coverage of F5 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
