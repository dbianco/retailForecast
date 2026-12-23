# Review — specify — 2026-12-23

verdict: PASS

## Summary
The spec covers every scope item, acceptance criterion, touch constraint and security note of F1 with testable requirements; only warn-level points remain for the plan stage to settle.

## Findings
- category: leakage
  severity: warn
  detail: The spec names platform and tooling: "Databricks SQL dialect" (US2, FR-008), "Python 3.11" (Assumptions), "Databricks bundle" (US3), "Databricks Free Edition" (Edge Cases, Assumptions), "encrypted repository secrets" and "branch protection on `main`" (FR-009, FR-012). The checklist note explains these are part of the requirement for a developer-tooling feature, and the specific tools from F1 (ruff, sqlfluff, pytest, GitHub Actions, `databricks bundle validate`) are left to the plan. Acceptable, but the plan should treat "Python 3.11" as an assumption to confirm, not a fixed requirement.
- category: gaps
  severity: warn
  detail: docs/plan.md says "Before starting F1 (workspace token) ... confirm in the PRD that the feature is available there. If not, state that it needs a full workspace." The spec defers this instead: "Free Edition support must be confirmed before enabling the bundle-validation check ... if unsupported, a compatible workspace is used" (Assumptions; Edge Cases). The plan stage (research.md) should resolve whether Free Edition supports token auth for `bundle validate` and record the outcome.
- category: coherence
  severity: warn
  detail: FR-012 requires the bundle-validation check to pass before merging, while the fork/bot edge case says validation "is skipped with a visible note, and the pull request needs validation from a trusted branch before merge". The spec does not say how a skipped required check is treated (blocks merge, or counts as passing). The plan must define this so fork PRs neither bypass the gate nor become permanently unmergeable.
- category: gaps
  severity: warn
  detail: Assumptions say the generator test runs the full-size generator to hit the 335 bad rows, "acceptable within the one-minute test budget, otherwise the test is moved to a separate, still-required job". F1 ties the under-a-minute target to the small fixture. The plan should measure the full generator's runtime and pick one option, keeping SC-002 (under 5 minutes overall) and SC-003 (tests under 1 minute) consistent.

## Checklist
- Coverage of F1 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
