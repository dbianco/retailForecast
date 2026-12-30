# Review — specify — 2026-12-24

verdict: PASS

## Summary
The spec covers every scope item and acceptance criterion of F3 and adds safeguards against mass deletion; the only findings are minor tool-name mentions in Assumptions and an unclear way to verify the 30-second target.

## Findings
- category: leakage
  severity: warn
  detail: The Assumptions section names specific tools and formats outside the quoted Input: "the Databricks job keeps refreshing the pipeline daily" (Assumptions, 5th bullet), "JSON-lines logging" (6th bullet), the branch `nsandrin-clean` and the path `data/odoo/` (9th bullet). The FRs also use lakehouse layer names ("bronze table", "silver") in FR-011 and FR-023. These are project-context references, not design decisions, and the FRs stay behaviour-focused, so this does not block. Planning can keep them as they are.
- category: gaps
  severity: warn
  detail: SC-003 measures "Reconciliation of 700 opportunities and 150 companies ... under 30 seconds against a local Odoo", but the operator constraint and FR-025 rule out live Odoo calls during development and testing. The spec does not say whether SC-003 is checked with a timed mocked run (for example, recorded responses with simulated latency) or with a manual run by the operator after the feature is built. The plan should choose one.
- category: gaps
  severity: warn
  detail: Assumptions defer "The approval mechanism for held-back snapshots (for example, a pipeline setting or a small approval file naming the snapshot)" to planning, and FR-015 needs the held-back snapshot to be "visible to the operator" without saying where it is shown (log, table or README query). Both are handed to planning on purpose, so they do not block, but the plan must settle them.
- category: coverage
  severity: warn
  detail: The edge case "Company turned into an individual contact ... is treated like a removed customer" means FR-019 will write an audit row for a record that was not deleted in Odoo. The audit table and README (FR-024) should say that a row can mean "left the reconciled scope", not only "deleted", so that people asking why a customer vanished get the right answer.

## Checklist
- Coverage of F3 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
