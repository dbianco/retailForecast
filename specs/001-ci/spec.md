# F1 — Automated checks before merge

As a developer, I want every pull request checked automatically so I can detect regressions before merging. Reviewers need a separate result for each check and a clear reason for any failure.

## User Scenarios & Testing

### P1 — Prevent a broken change from merging
Given a proposed change with a style violation or incorrect forecast calculation, when the developer opens or updates a pull request, then the failing check identifies the problem and the main branch stays protected. Given a correction, when checks rerun, then only results for the latest revision count.

### P1 — Validate deployment readiness safely
Given an invalid deployment bundle or unavailable credentials, when validation runs, then the result blocks merging and explains the failure without revealing credentials. Given a valid trusted change, when all checks pass, then the automated gate clears without deploying anything.

### P2 — Verify data reproducibility
Given two isolated runs with seed 42, when their generated records are compared, then the contents match and the original data is untouched.

## Functional Requirements

- FR-001: Check all application and query source files for style violations on each pull request and update, including the Odoo scripts.
- FR-002: Verify forecast accuracy measures (WAPE and signed bias) against hand-calculated examples. Changes to sales less than 28 days before a prediction must not affect its historical demand features. Verify the boundary at 28 days.
- FR-003: Using two stores, three products and 120 historical days, verify that missing sales through the last observed date become zero while future targets stay unknown.
- FR-004: Check deterministic generator output, row counts and deliberate defects without changing existing notebook results or overwriting source data.
- FR-005: Validate the deployment bundle without deployment. Require all three checks (style, tests, validation) to pass before merging to main.
- FR-006: Restrict credentials to trusted validation runs, use encrypted storage outside the repository, grant only necessary permissions (read-only where possible), and keep secrets out of logs.

## Edge Cases

External fork contributions run style checks and tests without credentials. Validation reports a blocking failure. A maintainer must review the change and submit the reviewed revision on a trusted internal branch for all checks. Only that replacement request may merge. Missing or expired credentials also block validation.

## Key Entities

A proposed revision identifies the exact code under review. Each check result belongs to one revision. A sales observation identifies one store, product and day. A forecast target is unknown until observed.

## Success Criteria

- SC-001: A deliberately failing test and a deliberate style violation each independently prevent merging. A valid revision clears all three checks.
- SC-002: Tests finish in under one minute and the entire workflow in under five minutes, measured from execution start.
- SC-003: Seed 42 yields 12 stores, 40 products, 192 promotions and 335,520 sales across 23 monthly files, including exactly 335 invalid sales.
- SC-004: The forecast fixture passes every boundary and metric check in FR-002 and FR-003. A malformed bundle fails validation without deployment.

## Assumptions and scope

The workspace administrator must confirm whether the target Databricks Free Edition workspace permits a suitable validation credential before enabling the gate. If unavailable, validation requires a full workspace supporting automated authentication. The repository administrator owns main branch protection. Neither setting is presumed active.

Generator refactoring is allowed only with identical output. Deployment, model changes and Odoo extractor unit tests are excluded. Extractor tests belong to F2.
