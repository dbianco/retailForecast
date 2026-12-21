# Review — specify — 2026-12-21

verdict: ISSUES

## Summary
The spec covers almost every F1 scope item and acceptance criterion, but it names specific tools and platforms (pytest, Python, Databricks SQL, GitHub secrets), which breaks spec-kit's tech-agnostic rule, and it leaves a few minor gaps for the plan stage.

## Findings
- category: leakage
  severity: blocking
  detail: The Acceptance section names implementation tools and mechanisms: "Run Python and Databricks SQL lint, pytest and bundle validation on pull requests", "one minute for pytest", "Use GitHub secrets only in the validation job", "Require successful checks on main through repository settings". Rewrite these as outcomes, for example "automated code-style checks for all source and query files", "the unit-test stage finishes in under one minute", "credentials come from the code host's encrypted secret store", "merges to the main branch are blocked unless all checks pass". Move tool choices (pytest, ruff, sqlfluff, GitHub Actions, `databricks bundle validate`) to plan.md. Naming the existing platform as a constraint (the deployment bundle must validate) is acceptable if it sits in an Assumptions/Constraints section.
- category: gaps
  severity: warn
  detail: The spec has no spec-kit structure: no User Scenarios & Testing section with prioritized stories and Given/When/Then scenarios, no numbered Functional Requirements (FR-xxx), no measurable Success Criteria (SC-xxx), no Edge Cases and no Key Entities. The F1 user story ("As a developer, I want every pull request to run tests and checks automatically...") is not restated. The spec frames the user as "A reviewer", which is not wrong but differs from F1. Without numbered requirements, plan and tasks cannot trace back to them.
- category: gaps
  severity: warn
  detail: The fork-PR policy is not resolved. The spec says "never on untrusted fork code" and "A missing credential must not appear as successful validation", and it also requires successful checks on main. Taken together, fork PRs can never pass the bundle-validation check. The spec should state what happens on fork PRs: the check fails and a maintainer reruns it on a trusted branch, or validation is a separate required check, or something else.
- category: gaps
  severity: warn
  detail: External prerequisites: "Workspace token availability still needs verification in the target workspace" is still open. It has a fallback ("use a workspace that supports CI authentication"), so it does not block planning. It should still be recorded as an explicit assumption with an owner, to match F1's "Free Edition check" requirement to state whether a full workspace is needed.
- category: coverage
  severity: warn
  detail: The F1 Security notes ask for a token "with read-only scope where possible". The spec only covers where the secret is stored and when it is exposed. It does not cover least-privilege scope. Add a requirement that the CI credential has the narrowest permissions that still allow validation.
- category: coverage
  severity: warn
  detail: F1 "Why" lists "the Odoo scripts" among the code tested by hand, but F1 Scope only tests `forecast_lib` and the generator, and the spec does not say whether Odoo scripts are in scope. Add an explicit Out of Scope line (for example, Odoo extractor tests are deferred to F2) so the plan does not guess. Linting still applies to them.
- category: coverage
  severity: warn
  detail: F1 Scope allows either moving the generator notebook into an importable module or running it as a script. The spec's "Run the original generator" and "must not ... alter notebook output" imply the script route without saying so. State the constraint plainly: generator behavior and notebook output stay unchanged, and refactoring into a module is allowed only if output stays identical.

## Checklist
- Coverage of F1 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: FAIL
- No open gaps for next stage: PASS
