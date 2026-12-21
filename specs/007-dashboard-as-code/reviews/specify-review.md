# Review — specify — 2026-12-21

verdict: PASS

## Summary
The spec covers every point of the F8 entry and has no open gaps, with a few warn-level items: minor technology mentions, and edge cases that no requirement covers.

## Findings
- category: leakage
  severity: warn
  detail: User Story 4, scenario 1 says "a definition file that is not valid" and the story text says "not valid JSON". FR-010 and the Key Entities section also mention the bundle and the warehouse. The file format and bundle are the deliverable of F8 (the checklist notes this), so this is tolerable. Consider "not well-formed" instead of "JSON", and leave the format choice to the plan.
- category: coverage
  severity: warn
  detail: Two edge cases have no matching FR or success criterion. (1) "Several people deploy to the same workspace with different catalogs: each deployment keeps its own dashboard". (2) "No SQL warehouse ... fail with a clear message". The plan stage may drop them because nothing requires them. Consider adding an FR for each, or marking them as out of scope.
- category: coherence
  severity: warn
  detail: FR-004 requires "the same query logic" as the query file. FR-011 and US4 scenario 3 only check that dataset names match. Query drift between the two sources is therefore not caught by CI, and SC-004 says "missing dataset" without covering changed queries. Add this to the plan's risks or narrow FR-004.
- category: coverage
  severity: warn
  detail: The F8 entry's acceptance criterion says "ten datasets". The spec says eleven and records this in Assumptions and FR-004. This is a correct deviation. It is listed here so the coordinator knows plan.md still says ten.

## Checklist
- Coverage of F8 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
