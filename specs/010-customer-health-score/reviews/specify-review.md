# Review — specify — 2026-12-21

verdict: PASS

## Summary
The spec covers the F10 scope and acceptance criteria with no blocking problem; the warnings below (implementation names, score and visibility edge cases, one contradiction about tag creation) should be settled in clarify or plan.

## Findings
- category: leakage
  severity: warn
  detail: Assumptions, second bullet, names implementation items: "Databricks Free Edition", "a job task in `databricks.yml`", "the same cron/Docker host that already runs `odoo_extract.py`" and "README documents the setup". Reword as "runs outside the lakehouse, from a machine that can reach Odoo, as the extract does" and move the rest to plan.md. Names inside the quoted Input line are not counted. checklists/requirements.md ticks "No implementation details", which is slightly out of step with this bullet.
- category: coverage
  severity: warn
  detail: F10 "Touches" lists "`databricks.yml` (job task)", but the Assumptions say the write-back "does NOT run as a Databricks job task". The reason given (Free Edition cannot reach a private server) is sound, so this is a recorded deviation. The wording "planning CONFIRMS" is unclear at specify stage, where no plan exists, and checklists/requirements.md still lists "where the write-back runs" as needing confirmation. State it as decided or as open.
- category: coherence
  severity: warn
  detail: The edge case "A health tag does not exist in Odoo yet: the run does not create a second tag with the same name on later runs" implies the run may create a tag. FR-018 says the three tags "MUST be created once by the setup, not by the write-back". FR-016 does not say what a run does when a tag is missing. Suggest "stop without changes and name the missing tag".
- category: gaps
  severity: warn
  detail: FR-004(c) gives a point when the "recent win rate [is] equal to or above the previous one, both known". A company that lost every decided deal in both periods (0% and 0%) earns it, so with open pipeline it scores `medium` although it has never won. Confirm this is intended, or require a recent win rate above zero. FR-002/FR-004(d) also do not say that "days since the last won deal" is empty and earns no point for a never-won company (only implied by the edge case "scored by the same rule").
- category: gaps
  severity: warn
  detail: FR-008 makes a company "visible to any user who sees any one of those regions", and FR-002 puts won value and open pipeline in that single row. If these are totals over all of the company's opportunities, a region-limited user sees money figures from other regions, which goes against F7 ("sensitive figures stay within each region"). The plan should record this as an accepted choice or restrict those rows.

## Checklist
- Coverage of F10 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
