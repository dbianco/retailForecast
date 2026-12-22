# Review — plan — 2026-12-21

verdict: PASS

## Summary
The plan covers the F7 entry and the spec's requirements and nothing blocks task breakdown, but its premise about the sample email data is false and a few risks need tightening before tasks are written.

## Findings
- category: coherence
  severity: warn
  detail: Risks says "Existing Odoo extracts have no email" and plans a new file `res_partner_2026-12-21.jsonl` with a synthetic email (Source Code: "add synthetic email"; quickstart Deploy step 3 says email "is NULL in `bronze_odoo_res_partner` until a new file is ingested"). The committed `data/odoo/res_partner/res_partner_20261211T174401Z.jsonl` already has a non-null `email` on 150 of 151 records (the null one is "My Company"), and `odoo/seed_odoo_crm.py` sets `...@example.com` addresses. Only the extractor's field list omits it. Drop the new sample file and re-check the quickstart step. If a second file is kept, it must carry a later `_extracted_at`, because `dim_crm_customer` breaks equal `write_date` ties on it and could otherwise pick either version.
- category: gaps
  severity: warn
  detail: The gates are listed as "prerequisites ... run before any code", but G6 (filtered totals through the metric view and `gold_stock_cover`) and G7 (the pipeline accepts the clauses on existing materialized views) need the functions, filters and view changes, or scratch copies of them. Tasks should say what each gate runs against, or place G6 and G7 after that code. G1 to G7 also need a workspace admin and three users; docs/plan.md asks to confirm Free Edition availability before implementation, and research R1 only infers it.
- category: coherence
  severity: warn
  detail: Risks describes `gold_promo_lift` as "averages that include other regions". The specify review found that 18 of 103 product and discount combinations have promoted sales in a single region, so those rows are that region's figures. This contradicts FR-013's "no store or region figures" and F7's "only my region's" data. The plan should state this exposure as accepted, or restrict or suppress those rows.
- category: gaps
  severity: warn
  detail: The `access_functions` assertion checks only the job identity. Risks says "the pipeline owner must be the same" but nothing verifies it, so an owner outside `retail-hq` would still give the partial `gold_store_b2b_monthly` that the spec's edge cases forbid. Add a post-refresh completeness check or a deploy-time check.

## Checklist
- Coverage of F7 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
