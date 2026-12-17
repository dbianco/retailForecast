# Feature Specification: CI Pipeline: Tests, Linting and Bundle Validation

**Feature Branch**: `feature/F1-ci-pipeline`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "F1. CI pipeline: tests, linting and bundle validation. Every pull request runs automated tests, lint checks and a deployment-bundle validation, so that a change that breaks the demo cannot be merged. Includes a tests folder covering the forecast library and the data generator, linting for Python and SQL, a small fixture dataset, and credentials kept out of the repository."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Automatic checks on every pull request (Priority: P1)

A developer opens or updates a pull request. Without any manual step, the repository runs the lint checks, the automated tests and the deployment-bundle validation, and shows one clear pass/fail result per check on the pull request.

**Why this priority**: This is the safety net every later feature depends on. Without it, nothing else in the feature has value.

**Independent Test**: Open a pull request with a trivial change and confirm that all three checks start by themselves and report a result on the pull request.

**Acceptance Scenarios**:

1. **Given** a pull request that changes nothing harmful, **When** it is opened, **Then** lint, tests and bundle validation all run automatically and all report success.
2. **Given** a pull request that introduces a failing test, **When** the checks run, **Then** the test check reports failure and names the failing test.
3. **Given** a pull request that introduces a lint violation in a Python or SQL file, **When** the checks run, **Then** the lint check reports failure and points to the file and line.
4. **Given** a pull request that breaks the deployment bundle definition, **When** the checks run, **Then** the bundle validation check reports failure with the validation error.

---

### User Story 2 - Failing checks block the merge (Priority: P1)

A maintainer wants the main branch protected: a pull request whose lint, test or bundle validation check fails cannot be merged into `main`.

**Why this priority**: Checks that can be ignored do not protect the demo. This is the acceptance criterion that turns reports into a guarantee.

**Independent Test**: Open a pull request with a deliberately failing test and confirm the merge control is disabled until the check passes.

**Acceptance Scenarios**:

1. **Given** a pull request with any failing required check, **When** a maintainer tries to merge, **Then** the merge is refused.
2. **Given** a pull request whose required checks all pass, **When** a maintainer tries to merge, **Then** the merge is allowed.

---

### User Story 3 - Tests protect the forecast library (Priority: P2)

A developer changing the forecast library gets immediate feedback if a change breaks its core guarantees: sales-derived features never look back less than 28 days, the accuracy metrics (`wape` and `bias`) return the expected values on known inputs, and the daily panel fills missing days up to the last sale date with 0 while leaving the forecast days empty.

**Why this priority**: The forecast library is the most logic-heavy code in the demo, and a silent look-ahead leak would invalidate the backtest numbers.

**Independent Test**: Run the forecast tests against the current code and confirm they pass; then alter a feature to look back 27 days and confirm a test fails.

**Acceptance Scenarios**:

1. **Given** the feature-building step, **When** it runs on fixture data, **Then** every sales-derived feature uses a lag of at least 28 days.
2. **Given** known actual and predicted values, **When** `wape` and `bias` are computed, **Then** they equal the hand-calculated results.
3. **Given** sales data with gaps, **When** the daily panel is built, **Then** missing days up to the last sale date have 0 units and the days after it (the forecast days) are left empty.

---

### User Story 4 - Tests protect the data generator (Priority: P2)

A developer changing the synthetic data generator gets feedback if row counts change unexpectedly, if the number of deliberately injected bad rows is no longer 335 (167 with no store and 168 with negative units), or if the same seed stops producing the same output.

**Why this priority**: The deliberate bad rows drive the data-quality demo; changing them silently would break the story told in the README.

**Independent Test**: Run the generator tests against the current code and confirm they pass; change the seed handling and confirm the determinism test fails.

**Acceptance Scenarios**:

1. **Given** the generator run with a fixed seed, **When** it finishes, **Then** the row counts match the expected values.
2. **Given** the generated sales data, **When** bad rows are counted, **Then** there are exactly 335 (167 without a store plus 168 with negative units).
3. **Given** two runs with the same seed, **When** their outputs are compared, **Then** they are identical.

---

### User Story 5 - Fast feedback from a small fixture dataset (Priority: P3)

A developer runs the whole test suite locally or in the pull request check and gets a result quickly, because tests use a small committed fixture dataset (2 stores, 3 products, 120 days) instead of the full sample data.

**Why this priority**: Slow checks get skipped or resented; speed keeps the safety net in use.

**Independent Test**: Run the full test suite on a clean checkout and confirm it completes in under a minute.

**Acceptance Scenarios**:

1. **Given** a clean checkout, **When** the test suite runs, **Then** it finishes in under one minute.
2. **Given** the fixture dataset, **When** it is inspected, **Then** it contains exactly 2 stores, 3 products and 120 days of sales.

---

### User Story 6 - Credentials never live in the repository (Priority: P1)

A maintainer wants bundle validation to reach the Databricks workspace without any credential being stored in the repository or printed in logs.

**Why this priority**: A leaked workspace token is a security incident; this is a hard constraint, not a nicety.

**Independent Test**: Search the repository and the check logs for the token value; confirm it appears nowhere and that the validation still succeeds.

**Acceptance Scenarios**:

1. **Given** the repository, **When** it is searched, **Then** no workspace token or password is present in any file or history added by this feature.
2. **Given** a bundle validation run, **When** its log is read, **Then** the credential value is not visible.
3. **Given** a pull request from a fork that has no access to the secrets, **When** the checks run, **Then** lint and tests still run, and the bundle validation step does not expose or require the secret.

---

### Edge Cases

- A pull request from a fork cannot read the secrets: bundle validation must not fail confusingly or leak data; it should be skipped with a clear message or handled per the assumption below.
- The workspace is unreachable or the token has expired: the bundle validation check fails with an authentication or connectivity message that is distinguishable from a real bundle definition error.
- A SQL file uses Databricks-specific syntax (streaming tables, materialized views, `MEASURE(...)`): the SQL linter must understand it and not report false violations. Files that cannot be parsed by the linter are handled explicitly rather than silently ignored.
- The notebook-style Python files (`# Databricks notebook source`, `# COMMAND ----------`, `dbutils`) must not produce false lint errors.
- The checks take longer than the time budget (for example, slow dependency installation): the total must still stay within 5 minutes.
- Pre-generated sample data in `data/` contains deliberate bad rows and must not be altered or flagged by any check.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST run lint, automated tests and deployment-bundle validation automatically on every pull request targeting `main`, on opening and on each new push to the pull request.
- **FR-002**: Each of the three checks MUST report its own pass/fail status on the pull request so a developer can tell which one failed.
- **FR-003**: The test suite MUST verify that every sales-derived feature in the forecast library looks back at least 28 days.
- **FR-004**: The test suite MUST verify `wape` and `bias` against known inputs with hand-calculated expected values, including at least one case with a non-zero bias.
- **FR-005**: The test suite MUST verify that the daily panel fills missing days up to the last sale date with 0 units and leaves the forecast days empty.
- **FR-006**: The test suite MUST verify the data generator's row counts, that exactly 335 deliberate bad rows are produced (167 with no store, 168 with negative units), and that the same seed yields identical output.
- **FR-007**: The data generator's logic MUST be runnable from outside Databricks (importable or runnable as a script) so it can be tested without a workspace, while still working as a notebook in the workspace.
- **FR-008**: Python files MUST be linted with a Python linter configured in the project's single configuration file; SQL files MUST be linted with a SQL linter configured for the Databricks dialect.
- **FR-009**: Lint configuration MUST accommodate the repository's existing notebook-style files so the current code base passes lint, either by fixing violations or by documented, narrowly scoped exceptions.
- **FR-010**: A small committed fixture dataset (2 stores, 3 products, 120 days of sales) MUST be provided and used by the tests instead of the full sample data.
- **FR-011**: The full test suite MUST complete in under one minute on a standard CI runner.
- **FR-012**: The whole pull request workflow (lint, tests and bundle validation) MUST complete in under 5 minutes.
- **FR-013**: A pull request with any failing required check MUST be blocked from merging into `main` (branch protection requiring the checks).
- **FR-014**: Bundle validation MUST obtain the workspace host and token from encrypted repository secrets; no credential may be committed to the repository or written to logs.
- **FR-015**: The workspace token used for validation SHOULD have the narrowest scope available (read-only where the platform allows it), and the documentation MUST say how to create and rotate it.
- **FR-016**: The feature MUST NOT change the behavior of runtime code (forecast library, pipeline SQL, Odoo scripts); the only permitted source change is restructuring the generator so its logic is importable, with identical output.
- **FR-017**: Contributor documentation MUST explain how to run the same lint and test commands locally.

### Key Entities

- **Check**: One automated verification on a pull request (lint, tests, bundle validation), with a pass/fail result and a log.
- **Fixture dataset**: A small, committed sample of sales data (2 stores, 3 products, 120 days) used only by tests.
- **Required-check rule**: The repository setting on `main` that makes the checks mandatory before merge.
- **Workspace credential**: The host and token used by bundle validation; exists only as an encrypted secret, never as a file.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of pull requests targeting `main` get lint, test and bundle validation results without any manual action.
- **SC-002**: A pull request containing a failing test, a lint violation or an invalid bundle definition cannot be merged; this is demonstrated at least once for each of the three failure types.
- **SC-003**: The full pull request workflow finishes in under 5 minutes on at least 95% of runs.
- **SC-004**: The test suite finishes in under 1 minute on a clean checkout.
- **SC-005**: Deliberately breaking each protected guarantee (a 27-day lag, a wrong `wape`, a missing zero-fill, a changed bad-row count, a changed seed behavior) makes at least one test fail.
- **SC-006**: Zero credentials are present in the repository files or visible in any check log.
- **SC-007**: The current code base passes all checks on `main` before branch protection is enabled, so the first pull request is not blocked by pre-existing violations.

## Assumptions

- The repository is hosted on GitHub, and the maintainer has permission to configure branch protection and repository secrets; those settings are applied by the maintainer and documented, since they cannot be committed as files.
- Python tests and linting need only the libraries already used by the forecast code plus the test and lint tools; no Databricks workspace is needed to run them.
- The generator is currently a notebook; restructuring it so its logic is importable is allowed under "no change to runtime code" provided its output stays identical (same files, same content for the same seed).
- Odoo scripts are out of scope for tests in this feature (the source description mentions them only as untested context); they are still covered by Python linting.
- Forked pull requests are not expected for this demo repository; if they occur, bundle validation is skipped with a clear message rather than failing.
- Bundle validation targets the default bundle target and only checks the definition; it does not deploy or run anything.
- Free Edition limits apply: bundle validation talks to the workspace API only, and uses a personal access token, since service principals may not be available.
- The 5-minute budget assumes dependency caching is acceptable.
