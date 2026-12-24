# Feature Specification: CI Pipeline: Tests, Linting and Bundle Validation

**Feature Branch**: `feature/F1-ci-pipeline`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "docs/plan.md F1 - CI pipeline: tests, linting and bundle validation"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Automatic checks on every pull request (Priority: P1)

As a developer, I open a pull request and the repository automatically runs code style checks, the automated tests and the deployment-configuration validation. I see a clear pass or fail result on the pull request before asking anyone to review it.

**Why this priority**: Nothing runs automatically today. Every later feature (F2 to F10) depends on this safety net.

**Independent Test**: Open a pull request with a trivial change and confirm that all three checks run and report a result on the pull request.

**Acceptance Scenarios**:

1. **Given** a pull request with a correct change, **When** it is opened or updated, **Then** style checks, tests and configuration validation all run and report success.
2. **Given** a pull request that breaks a test, **When** the checks run, **Then** the failure is reported with the name of the failing test.
3. **Given** a pull request with a style violation in Python or SQL, **When** the checks run, **Then** the violation is reported with file and line.

---

### User Story 2 - Failing changes cannot be merged (Priority: P1)

As a maintainer, I want a pull request with a failing check to be blocked from merging into the main branch, so that the main branch always stays in a working state.

**Why this priority**: Checks that can be ignored do not protect the demo.

**Independent Test**: Open a pull request with a deliberately failing test and confirm the merge is blocked; fix it and confirm the merge is allowed.

**Acceptance Scenarios**:

1. **Given** a pull request with any failing required check, **When** a developer tries to merge it, **Then** the merge is refused.
2. **Given** a pull request where all required checks pass, **When** a developer tries to merge it, **Then** the merge is allowed.

---

### User Story 3 - Tests protect the forecast and data generator logic (Priority: P2)

As a developer, I want automated tests covering the demand forecast library and the sales data generator, so that I notice when a change breaks the rules the demo relies on.

**Why this priority**: These are the two pieces of logic tested only by hand so far. They need the checks of Story 1 to be useful.

**Independent Test**: Run the test suite locally with only the small fixture dataset and confirm it passes in under a minute.

**Acceptance Scenarios**:

1. **Given** the forecast features, **When** the tests run, **Then** they confirm no sales-derived feature looks back fewer than 28 days.
2. **Given** known actual and predicted values, **When** the accuracy metrics (WAPE and bias) are computed, **Then** the tests confirm the expected numbers.
3. **Given** daily sales with missing days, **When** the daily panel is built, **Then** the tests confirm missing days up to the last sale date are filled with 0 and the forecast days are left empty.
4. **Given** the data generator with a fixed seed, **When** it runs twice, **Then** the tests confirm identical output, the expected row counts and exactly 335 deliberate bad rows (167 with no store, 168 with negative units).

---

### User Story 4 - Secure deployment validation (Priority: P2)

As a maintainer, I want the deployment configuration validated against the real workspace on every pull request without any credential stored in the repository.

**Why this priority**: Catches broken pipeline and job configuration before merge, but depends on the workspace being reachable.

**Independent Test**: Break the deployment configuration in a pull request and confirm the validation check fails; inspect the repository and logs to confirm no credential appears.

**Acceptance Scenarios**:

1. **Given** an invalid deployment configuration, **When** the checks run, **Then** the validation check fails with the reason.
2. **Given** any run, **When** logs and repository contents are inspected, **Then** no workspace credential is visible.

---

### Edge Cases

- A pull request from a fork has no access to credentials: configuration validation must be skipped or reported clearly, not leak or fail confusingly.
- The workspace is temporarily unreachable: the validation check fails with a message that distinguishes this from a configuration error.
- A pull request changes only documentation: checks still run and pass quickly.
- Existing code does not yet satisfy the style rules: the rule set must be introduced so the first run on `main` passes, without changing runtime behaviour.
- The deliberate bad rows in `data/` must not be flagged or "fixed" by any check.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST run style checks, tests and configuration validation automatically on every pull request targeting the main branch, on open and on each update.
- **FR-002**: The style check MUST cover all Python files and all SQL files, using the Databricks SQL dialect for SQL.
- **FR-003**: The test suite MUST verify that no sales-derived forecast feature looks back fewer than 28 days.
- **FR-004**: The test suite MUST verify the WAPE and bias metrics against inputs with known results.
- **FR-005**: The test suite MUST verify that the daily panel fills missing days up to the last sale date with 0 and leaves forecast days empty.
- **FR-006**: The test suite MUST verify the data generator: row counts, the 335 deliberate bad rows (167 no store, 168 negative units), and identical output for the same seed.
- **FR-007**: The generator logic MUST be usable from tests without a Databricks workspace, with no change in the data it produces.
- **FR-008**: Tests MUST use a small fixture dataset (2 stores, 3 products, 120 days) instead of the full sample data.
- **FR-009**: The main branch MUST be protected so a pull request cannot merge while any required check fails.
- **FR-010**: Configuration validation MUST authenticate with a credential held only as an encrypted secret of the repository, with the narrowest permissions available, and MUST NOT print it.
- **FR-011**: Each check MUST report failures with enough detail (file, line or test name) to fix them without rerunning locally.
- **FR-012**: A developer MUST be able to run the same style checks and tests locally with documented commands.
- **FR-013**: The feature MUST NOT change runtime behaviour of the pipeline, notebooks or Odoo scripts.

### Key Entities

- **Check**: One automated verification (style, tests, configuration validation) with a pass or fail result tied to a pull request.
- **Fixture dataset**: A small, fixed set of sales data (2 stores, 3 products, 120 days) used only by tests.
- **Workspace credential**: A secret allowing configuration validation against the workspace; lives only in the repository's secret store.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of pull requests to the main branch show all three check results before merge.
- **SC-002**: A pull request with a failing test or style error cannot be merged.
- **SC-003**: The full set of checks finishes in under 5 minutes.
- **SC-004**: The test suite runs locally in under 1 minute.
- **SC-005**: Zero credentials appear in the repository history, workflow files or run logs.
- **SC-006**: The deliberately broken sample (167 + 168 rows) is verified by tests, so changing that count fails a check.

## Assumptions

- The repository is hosted on GitHub and the maintainer can configure branch protection and repository secrets.
- Databricks Free Edition: whether it provides a token usable for configuration validation must be confirmed in the PRD before implementation; if not, validation needs a full workspace or an offline fallback.
- Fork pull requests are out of scope for configuration validation (no secrets available).
- Moving generator logic into an importable form is allowed provided output stays identical and the notebook still works.
- Dependencies for style checks and tests are declared in the repository so local and automated runs match.
- Out of scope: deploying the bundle, running the pipeline or forecast notebook in a workspace, and tests for the Odoo scripts (F2).
