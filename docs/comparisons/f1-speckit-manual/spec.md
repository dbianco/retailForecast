# Feature Specification: CI Pipeline: Tests, Linting and Bundle Validation

**Feature Branch**: `feature/F1-ci-pipeline`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "docs/plan.md F1 - CI pipeline: tests, linting and bundle validation"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Automatic checks on every pull request (Priority: P1)

As a developer, I open a pull request and the repository automatically runs the automated tests, the code style checks (Python and SQL) and the deployment-configuration validation. I see a pass or fail result on the pull request, with enough detail to find what broke, without running anything by hand.

**Why this priority**: Nothing runs automatically today. Every later feature (F2 to F10) depends on this safety net, so it is the core value of F1.

**Independent Test**: Open a pull request that changes any Python or SQL file. All three checks run and report a result on the pull request. Then push a deliberate failure (a broken test, a style violation) and see the matching check fail and name the cause.

**Acceptance Scenarios**:

1. **Given** a pull request with a clean change, **When** it is opened or updated, **Then** the tests, style checks and configuration validation all run and report success.
2. **Given** a pull request that breaks an automated test, **When** the checks run, **Then** the test check fails and shows which test failed and why.
3. **Given** a pull request that introduces a style violation in Python or SQL, **When** the checks run, **Then** the style check fails and points to the offending file and line.
4. **Given** a pull request that makes the deployment configuration invalid, **When** the checks run, **Then** the validation check fails with the validation error.

---

### User Story 2 - Failing changes cannot be merged (Priority: P1)

As a maintainer, I want a pull request with a failing check to be blocked from merging into `main`, so that `main` always holds a working demo.

**Why this priority**: Checks that can be ignored do not protect anything. Blocking is what turns the checks into a safety net.

**Independent Test**: With the protection rule on, try to merge a pull request that has a failing check. The merge is refused. Fix the failure and the merge is allowed.

**Acceptance Scenarios**:

1. **Given** a pull request with at least one failing check, **When** someone tries to merge it into `main`, **Then** the merge is blocked.
2. **Given** a pull request whose checks are all green, **When** someone merges it, **Then** the merge is allowed.

---

### User Story 3 - Tests protect the forecast and data generator logic (Priority: P2)

As a developer, I want automated tests for the forecasting logic and the synthetic data generator, so that a change that silently breaks them is caught before merge.

The tests must confirm:
- Sales-derived features never look back fewer than 28 days (the forecast horizon).
- The accuracy measures (`wape` and `bias`) return the expected values on known inputs.
- The daily panel fills missing days up to the last sale date with 0 and leaves the forecast days empty.
- The generator produces the expected number of rows and the 335 deliberate bad rows (167 with no store, 168 with negative units).
- The generator gives identical output for the same seed.

**Why this priority**: These tests give the checks real content. Without them, the pipeline would pass trivially. The first two stories deliver the mechanism and this one delivers the coverage.

**Independent Test**: Run the test suite locally on a fresh checkout. All tests pass. Deliberately change a feature lag to under 28 days and see the matching test fail.

**Acceptance Scenarios**:

1. **Given** a change that makes a sales-derived feature look back fewer than 28 days, **When** the tests run, **Then** a test fails.
2. **Given** known inputs for `wape` and `bias`, **When** the tests run, **Then** results match the expected values.
3. **Given** a sales history that ends before the forecast window, **When** the panel is built, **Then** missing days up to the last sale date are 0 and forecast days are empty.
4. **Given** the generator run with a fixed seed twice, **When** outputs are compared, **Then** they are identical, and the count of deliberate bad rows is 167 with no store and 168 with negative units.

---

### User Story 4 - Fast tests on a small fixture dataset (Priority: P3)

As a developer, I want the tests to use a small fixed dataset (2 stores, 3 products, 120 days), so that the suite runs quickly on my machine and in the pipeline.

**Why this priority**: Speed keeps the checks usable, but the checks still work with a slower dataset.

**Independent Test**: Run the full test suite on a laptop. It finishes in under one minute.

**Acceptance Scenarios**:

1. **Given** the fixture dataset, **When** the test suite runs, **Then** it finishes in under 1 minute.

---

### Edge Cases

- A pull request from a fork or a contributor without access to the stored credentials: the configuration validation cannot authenticate. It must report clearly that it was skipped or could not run, and not leak credentials.
- Credentials expire or are revoked: the validation check fails with a message that points to the credential problem, not a vague error.
- The generator runs both as a Databricks notebook and as importable logic: the tests must cover the logic that the notebook uses, so notebook and tests cannot drift apart.
- A pull request changes only documentation: checks still run and pass, and are not skipped in a way that would block the merge.
- The SQL files use Databricks-specific syntax (streaming tables, materialized views, metric views): the style check must accept valid Databricks SQL and not report false failures.
- A flaky or slow run: a run that exceeds the time budget is reported as a failure, not left hanging.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST run an automated check suite on every pull request, on open and on each new push to it.
- **FR-002**: The check suite MUST include automated tests, a Python style check, a SQL style check for Databricks SQL, and a validation of the deployment configuration.
- **FR-003**: Each check MUST report its own pass or fail status on the pull request, so a developer can tell which one failed.
- **FR-004**: A failed check MUST show the failing file or test and the reason in its output.
- **FR-005**: Pull requests with any failing check MUST be blocked from merging into `main`.
- **FR-006**: The repository MUST contain automated tests for the forecasting library covering: no sales-derived feature looks back fewer than 28 days; `wape` and `bias` on known inputs; panel construction fills missing days up to the last sale date with 0 and leaves forecast days empty.
- **FR-007**: The repository MUST contain automated tests for the data generator covering: expected row counts; the 335 deliberate bad rows (167 with no store, 168 with negative units); identical output for the same seed.
- **FR-008**: The data generator logic MUST be reachable by the tests without running a Databricks notebook, and the notebook MUST keep working with the same behaviour.
- **FR-009**: The tests MUST run on a small fixture dataset of 2 stores, 3 products and 120 days.
- **FR-010**: The deployment-configuration validation MUST authenticate with credentials held in the code host's encrypted secret store. Credentials MUST NOT appear in the repository, in logs or in check output.
- **FR-011**: The credential used for validation SHOULD have the narrowest permissions that still allow validation (read-only where possible).
- **FR-012**: The whole check suite MUST finish within 5 minutes on a typical pull request.
- **FR-013**: The feature MUST NOT change the runtime behaviour of the pipeline, the notebooks, the forecast or the Odoo extract, apart from the generator refactor needed by FR-008.
- **FR-014**: A developer MUST be able to run the same tests and style checks locally with documented commands.

### Key Entities

- **Check run**: One execution of the check suite for a pull request. It has a status per check (tests, Python style, SQL style, configuration validation), a duration and an output log.
- **Fixture dataset**: A small fixed sample of sales (2 stores, 3 products, 120 days) used by the tests, with known expected results.
- **Merge protection rule**: The setting on `main` that requires the checks to pass before a pull request can merge.
- **Validation credential**: The stored secret that lets the configuration validation talk to the workspace. It is held outside the repository.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of pull requests targeting `main` get all four checks run automatically, with no manual step.
- **SC-002**: The full check suite finishes in under 5 minutes, and the test suite alone finishes in under 1 minute.
- **SC-003**: A pull request with a deliberately failing test or style violation cannot be merged into `main`. This is shown by at least one blocked trial pull request.
- **SC-004**: Each of the 8 behaviours listed in FR-006 and FR-007 has at least one test that fails when that behaviour is broken on purpose.
- **SC-005**: A search of the repository and of check logs finds no credentials.
- **SC-006**: A developer new to the repository can run the tests and style checks locally by following the documented commands, in under 10 minutes including setup.

## Assumptions

- The repository is hosted on GitHub and the checks run in its built-in automation, as stated in `docs/plan.md`.
- The repository admin can set branch protection on `main`. This is a one-time repository setting, not code, and is verified manually.
- Databricks Free Edition might not offer the credential type needed for configuration validation (`docs/plan.md` asks to confirm this before starting F1). If it does not, the validation check is limited to what can run without a workspace, and this is documented. This is a risk to confirm during planning.
- Tests cover the forecasting library and the data generator only. Odoo extractor tests belong to F2, and SQL checks against pipeline tables need a workspace and are out of scope.
- Running the pipeline, deploying the bundle or running the forecast in CI is out of scope. Only validation runs.
- The style rules start from sensible defaults. Existing code is fixed or given documented exceptions so the first run is green.
- The 5-minute budget covers a standard hosted runner with dependencies installed or cached.
