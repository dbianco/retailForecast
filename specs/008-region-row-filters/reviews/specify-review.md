# Review — specify — 2026-12-21

verdict: PASS

## Summary
The spec covers every point of the F7 entry and nothing blocks planning, but its premise that promotion lift holds no regional figures is false for part of the sample data, and a few other points need tightening.

## Findings
- category: coherence
  severity: warn
  detail: FR-013 keeps "promotion lift" visible to all recognised-group users as a summary "with no store or region figures", while User Story 1 says another region's figures are not visible "not even as part of a total" outside these summaries. `gold_promo_lift` groups by product and discount level only, and some promotions are limited to one region. In `data/sales/` (rows with a store and non-negative units), 18 of 103 product and discount combinations have promoted sales in a single region, so those rows are that region's figures. Either restrict or suppress such rows, or state that this exposure is accepted.
- category: gaps
  severity: warn
  detail: The F7 "Free Edition check" in docs/plan.md says to confirm availability in the PRD, and if unavailable to state that a full workspace is needed. Assumptions still says "Not yet confirmed" for groups, row filters, column masks and extra non-admin users. Planning can research it, but it must be settled before implementation, and SC-006 cannot be met without three non-admin users.
- category: gaps
  severity: warn
  detail: Assumptions says FR-008, FR-009 and FR-010 were "decided by the specification author" without an answer and are "open to revision before planning". FR-009 widens scope by adding business customer email to the extract, which `odoo/odoo_extract.py` currently leaves out on purpose ("no partner emails"). It is needed for the F7 column mask to have a column, but the coordinator should confirm these three decisions.
- category: coherence
  severity: warn
  detail: FR-003 says users in none of the groups "MUST see no rows", while FR-013 only says chain-wide data is visible to users who "belong to a recognised group". It does not say whether a user in no group is denied the FR-013 objects, and SC-003 tests only the three tables. State it either way.
- category: coverage
  severity: warn
  detail: The edge case "there must be no window in which it is readable without it" (table rebuild) has no functional requirement or success criterion, so planning or tasks may drop it. F7 asks for filters "applied by the setup", which makes this worth an FR.
- category: coherence
  severity: warn
  detail: SC-004 says "the six regional results add up to the head office total" without naming the objects. Assumptions makes a customer with opportunities in several regions visible to each, so this does not hold for `dim_crm_customer`. Limit SC-004 to the three tables or the revenue totals.
- category: leakage
  severity: warn
  detail: FR-006 names `src/05_access_control.sql`, and Assumptions mentions "row filters, column masks", "pipeline-managed tables" and "pipeline definitions". The table, group, tool and file names come from the F7 entry and are tolerable as scope. The pipeline wording is design detail that belongs in the plan.

## Checklist
- Coverage of F7 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
