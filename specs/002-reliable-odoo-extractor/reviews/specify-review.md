# Review — specify — 2026-12-18

verdict: PASS

## Summary
The spec covers every point of the F2 entry in tech-agnostic terms, with only minor wording that leans on implementation vocabulary.

## Findings
- category: leakage
  severity: warn
  detail: User Story 3 and SC-005 say log lines must be "valid JSON" / "machine-readable ... JSON". The F2 entry asks for JSON lines, but the spec's own Assumptions and FR-005 already express this as "structured, machine-parseable". Consider using only the behavioural wording so the format choice stays with plan.md.
- category: leakage
  severity: warn
  detail: Story 2 scenario 3 ("unauthorized or forbidden") and the edge case "A retry-after hint accompanies a rate-limit response" echo HTTP vocabulary. These are borderline; the checklist note says the specific codes are deferred to plan.md, which holds. Optional rewording only.
- category: gaps
  severity: warn
  detail: Assumptions leave the exact retry defaults and the maximum wait cap to planning ("exact defaults are decided at planning"). This does not block plan, but plan.md must fix them so FR-001 and the edge case "bounded by a maximum wait" become testable.
- category: coverage
  severity: warn
  detail: The F2 entry's test list names normalization of many2one, many2many and `false`, pagination, watermark handling and retry behaviour. All appear in Story 4 scenario 1 and FR-011 to FR-013. FR-011 adds "many-to-many fields are kept as lists of ids", which is not stated in the F2 entry or CLAUDE.md. Plan should confirm this matches the current extractor behaviour.

## Checklist
- Coverage of F2 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
