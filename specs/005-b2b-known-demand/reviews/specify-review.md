# Review — specify — 2026-12-21

verdict: PASS

## Summary
The spec covers every point of the F5 entry and has no open clarification markers, but it has a few non-blocking ambiguities and some implementation vocabulary.

## Findings
- category: coverage
  severity: warn
  detail: F5 says daily units start "on the close date" and separately asks for a new contract start date. The spec uses only the start date (FR-001, User Story 2) and never says what happens when the start date is missing but a close date exists. FR-010 zeroes such contracts, which is a defensible reading, but the plan stage should confirm that the close date is deliberately not used.
- category: gaps
  severity: warn
  detail: The spec is unclear on whether the B2B units are an input to the learned model or only added after scoring. F5 asks for a "feature `b2b_known_units`" and a with/without backtest. The Assumptions say "the retail model learns from retail history only" and that B2B is "added ... as a known input and shown as a separate line". If the model never sees the feature, the SC-002 comparison for stores without contracts is trivially met. The plan must decide and state this.
- category: gaps
  severity: warn
  detail: "Average price of the contract's category" uses "recent history" (Assumptions) with no window defined, and no rule for a category with several price levels. Acceptable to settle in plan, but SC-001 and SC-004 depend on it.
- category: leakage
  severity: warn
  detail: Some wording is implementation-flavoured: "the seed script" and "extract" (User Story 3, FR-003, FR-004), "tag, product line and custom field" and "custom CRM module" (FR-012; required by F5 as the decision subject), "USD", and "Free Edition limits ... extraction still runs outside the workspace" (Assumptions). No languages, frameworks, file names or APIs are named, so this is not blocking.

## Checklist
- Coverage of F5 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
