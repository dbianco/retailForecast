# Review — specify — 2026-12-21

verdict: PASS

## Summary
The spec covers the F9 scope, acceptance criteria and security notes; the warnings below should be settled at the start of planning.

## Findings
- category: gaps
  severity: warn
  detail: Free Edition availability is not confirmed. `docs/plan.md` ("Free Edition check") says to "confirm in the PRD that the feature is available there. If not, state that it needs a full workspace", while the spec (Assumptions, line 136) says it "is not confirmed that an app can act with the signed-in user's permissions and groups there, or how Lakebase data can be copied back" and that the plan requires confirmation "before implementation". Planning research must settle both first, since they decide how FR-001, FR-002, FR-015 and FR-016 can be met.
- category: coverage
  severity: warn
  detail: SC-001 narrows the F9 criterion "The app loads one store's forecast in under 2 seconds" to "under 2 seconds in 95% of loads after the app and its data store are awake". Cold starts and the slowest 5% are left unbounded; accept this explicitly or tighten it.
- category: gaps
  severity: warn
  detail: "Original value" (FR-011, Key Entities "Change record", SC-003) is not defined. For a second adjustment it could be the model value or the previous adjusted value. After a new forecast run (Edge Cases, line 81, "both model values are visible"), FR-015's "model value" could be the one at adjustment or at approval; US3 scenario 3 only says "the model value it was compared with". The data model needs one definition for each.
- category: gaps
  severity: warn
  detail: FR-003 (every region group member may adjust and approve; "no separate planner permission exists") and FR-007 (B2B units shown beside, never added) were decided by the author "after the coordinator stopped without answering" (Assumptions, line 137) and are "open to revision before planning". The coordinator should confirm both before the plan stage, FR-003 in particular because it sets who can lock an order number.
- category: leakage
  severity: warn
  detail: The body names technology or tooling in Assumptions line 136 ("Lakebase project", "Lakebase data") and FR-019 ("project bundle"). The names in the quoted Input line and the table and group names are scope taken from the request and are not counted.
- category: gaps
  severity: warn
  detail: Edge Cases, line 84, "The store of the change service is unavailable or waking up" is garbled and uses "store" next to retail stores; it appears to mean "the data store of the change records".

## Checklist
- Coverage of F9 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
