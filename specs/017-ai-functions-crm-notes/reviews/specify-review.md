# Review — specify — 2026-12-23

verdict: PASS

## Summary
The amended spec covers the F16 entry and handles both `enforced` and `open` access modes consistently with F7b, with only non-blocking deviations and omissions.

## Findings
- category: coverage
  severity: warn
  detail: F16 says to "invoke `ai_classify`" and "`ai_summarize`" (scope, acceptance criteria and smoke test), while FR-010 (line 163), Assumptions (line 223) and US1 use "the platform's general model call" instead. The deviation is explicit and reasoned in Clarifications (line 18), but the answer was chosen by the pipeline coordinator, not the user, and `docs/plan.md` F16 still names the ready-made functions.
- category: coverage
  severity: warn
  detail: F16 says "`model_pin` records the serving endpoint name + model version + a `temperature` pinned to `0` + a hash of the system prompt". FR-010 (line 163) says "The model's version is the one in its name; no separate version value is read or declared", so a change of model behind the same name is not detected (acknowledged under Risks, line 234). The F16 criterion "version bump" is met only when the name changes.
- category: coverage
  severity: warn
  detail: Open access mode is covered for the list (US2 scenario 6, line 62), requirements (FR-019, FR-029), edge cases (lines 128-130) and SC-007, but US3 (digest) has no open-mode acceptance scenario. Its only access scenario (scenario 5, line 80) is for enforced mode. "Every user sees every region's digest" is stated only in FR-029 (line 186) and the edge case on line 129.
- category: gaps
  severity: warn
  detail: Line 207 says "SC-001 and SC-002 are measured in a workspace; if not measured they are listed as unverified", but SC-005 and SC-007 also need a workspace and are not named there. FR-024 and the Assumptions (line 229, SC-005 "stay NOT RUN") limit the risk; SC-007 should be listed as unverified until run.

## Checklist
- Coverage of F16 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
