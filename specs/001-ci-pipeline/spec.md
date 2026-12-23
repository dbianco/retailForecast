# Feature Specification: CI pipeline — tests, linting and bundle validation

**Feature Branch**: `nsandrin-clean` (spec directory `001-ci-pipeline`)

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "F1. CI pipeline: tests, linting and bundle validation. Every pull request runs tests and checks automatically, so a developer knows a change didn't break the demo before it is merged. Tests for the forecast library (28-day look-back floor, `wape` and `bias` on known inputs, `build_panel` zero-fills history and leaves forecast days empty) and for the data generator (row counts, the 335 deliberate bad rows, same output for the same seed); Python and SQL linting; bundle validation with credentials held as repository secrets; a small fixture dataset (2 stores, 3 products, 120 days); merge blocked on failure; workflow under 5 minutes; no change to runtime code."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Automatic correctness checks on every pull request (Priority: P1)

A developer opens or updates a pull request against `main`. Without doing anything else, they see a check that runs the automated tests for the forecast library and the sales data generator, and a pass or fail result on the pull request page that tells them which test failed.

**Why this priority**: The forecast library and generator are the core of the demo and have only ever been tested by hand. Every later feature (F2–F10) depends on a safety net that catches regressions in them.

**Independent Test**: Open a pull request that changes nothing in behaviour and confirm the test check goes green; then open one that breaks a forecast rule (for example, a feature that looks back fewer than 28 days) and confirm the check goes red and names the failing test.

**Acceptance Scenarios**:

1. **Given** a pull request whose code keeps current behaviour, **When** it is opened or a new commit is pushed, **Then** the test check runs automatically and passes.
2. **Given** a change that makes any forecast feature use data less than 28 days before the date being forecast, **When** the tests run, **Then** the test check fails.
3. **Given** a change to how forecast accuracy (WAPE) or bias is computed, **When** the tests run against inputs with known expected results, **Then** the test check fails if the results differ.
4. **Given** the fixture dataset with gaps in sales history, **When** the daily panel is built, **Then** every missing store-product-day up to the last sale date is filled with 0 units, and the days after the last sale date (the forecast horizon) are left empty rather than 0.
5. **Given** the sales data generator, **When** it is run twice with the same seed, **Then** both runs produce identical output files, the expected number of rows per file, and exactly 335 deliberately bad sales rows (rows with a missing store or a negative quantity).

---

### User Story 2 - Consistent code style and SQL hygiene (Priority: P2)

A developer's pull request is also checked for Python and SQL lint problems, so reviewers do not spend time on style and obvious mistakes, and SQL files that would not parse in the Databricks SQL dialect are caught before they reach the workspace.

**Why this priority**: Lint failures are cheap to fix and catch real errors (unused names, undefined variables, malformed SQL), but they matter less than behavioural correctness.

**Independent Test**: Push a commit that introduces an unused import in a Python file, or an unparseable statement in a SQL file under `src/`, and confirm the lint check fails and points to the file and line.

**Acceptance Scenarios**:

1. **Given** the repository's current Python and SQL sources, **When** the lint check runs, **Then** it passes (any existing issues are fixed or explicitly excluded as part of this feature).
2. **Given** a pull request that adds a Python lint violation, **When** the lint check runs, **Then** it fails and reports the file and line.
3. **Given** a pull request that adds a SQL file that does not parse in the Databricks dialect, **When** the lint check runs, **Then** it fails and reports the file and line.

---

### User Story 3 - Deployment configuration is validated before merge (Priority: P2)

A developer who changes the Databricks bundle definition (pipelines, jobs, file paths) sees on the pull request whether the bundle is still valid against the real workspace, without ever handling or committing a workspace credential.

**Why this priority**: A broken bundle only shows up at deploy time today. Validation prevents that, but it depends on a workspace credential being configured by a maintainer, so it is a separate slice from tests and lint.

**Independent Test**: With the workspace secrets configured, open a pull request that points a bundle resource at a non-existent file and confirm the validation check fails; restore the path and confirm it passes.

**Acceptance Scenarios**:

1. **Given** workspace host and token configured as encrypted repository secrets, **When** a pull request from a branch in this repository is opened, **Then** the bundle validation check runs and reports pass or fail.
2. **Given** the secrets are missing or invalid, **When** the bundle validation check runs, **Then** it fails with a message saying the credentials are missing or rejected, rather than silently passing.
3. **Given** any run of the workflow, **When** its logs are inspected, **Then** no credential value appears in them, and no credential is stored in any file in the repository.

---

### User Story 4 - Failing checks block merging (Priority: P1)

A maintainer relies on `main` only receiving changes that passed every check: a pull request with a failing test, a lint error or an invalid bundle cannot be merged.

**Why this priority**: Without enforcement the checks are advisory and the safety net has holes; this is the acceptance criterion that turns the checks into a gate.

**Independent Test**: Open a pull request with a deliberately failing test and confirm the merge button is disabled for it until the test is fixed.

**Acceptance Scenarios**:

1. **Given** branch protection on `main` requiring the lint, test and bundle-validation checks, **When** any of them fails on a pull request, **Then** the pull request cannot be merged.
2. **Given** all required checks pass, **When** the pull request has the required approvals, **Then** it can be merged.

---

### Edge Cases

- A pull request from a fork (or an automated dependency-update bot) does not get access to repository secrets: the bundle validation step must not leak or require secrets there; it is skipped with a visible note, and the pull request needs validation from a trusted branch before merge.
- The workspace is unreachable or the token has expired: bundle validation fails with a clear message and is re-runnable; tests and lint are unaffected and still report independently.
- The target workspace is on Databricks Free Edition, which may not support personal access tokens for automation: this is a precondition a maintainer must confirm (see Assumptions); if not supported, a compatible workspace is used.
- A test depends on the current date: the fixture and tests use fixed dates so results do not change from day to day.
- The generator writes files: tests write only to a temporary location and never overwrite the committed sample data under `data/`.
- Flaky or slow runs: the test suite on the fixture must stay well under the one-minute budget so the full workflow stays under five minutes even with dependency installation.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST run lint, tests and bundle validation automatically for every pull request targeting `main`, and on every new commit pushed to such a pull request.
- **FR-002**: The test suite MUST verify that no forecast feature for a given day uses sales from fewer than 28 days before that day.
- **FR-003**: The test suite MUST verify WAPE and bias against hand-computed expected values on small known inputs, including the sign of bias (over-forecast vs under-forecast) and the zero-actuals case.
- **FR-004**: The test suite MUST verify that building the daily panel fills every missing store-product-day up to the last sale date with 0 units and leaves every day after the last sale date (the forecast horizon) empty.
- **FR-005**: The test suite MUST verify the data generator's row count per output file, that it produces exactly 335 deliberately bad sales rows (167 with a missing store and 168 with a negative quantity), and that two runs with the same seed produce identical output.
- **FR-006**: The generator tests MUST exercise the generator logic outside the Databricks notebook environment, either by importing it as a module or by running it as a script with an output-directory argument, writing only to a temporary location.
- **FR-007**: Forecast library tests MUST use a small committed fixture dataset of 2 stores, 3 products and 120 days with fixed dates.
- **FR-008**: Python sources MUST be linted, and SQL files under `src/` MUST be linted using the Databricks SQL dialect; the lint configuration MUST be committed in the repository so a developer gets the same result locally.
- **FR-009**: Bundle validation MUST authenticate using workspace credentials stored only as encrypted repository secrets; no credential may appear in committed files or workflow logs.
- **FR-010**: Bundle validation MUST fail (not pass or be silently skipped) when it runs with missing or invalid credentials on a trusted pull request.
- **FR-011**: Lint, tests and bundle validation MUST report as separate checks so a developer can see which one failed.
- **FR-012**: Branch protection on `main` MUST require the lint, test and bundle-validation checks to pass before merging.
- **FR-013**: The feature MUST NOT change runtime behaviour of the forecast library, the generator, the SQL pipelines or the Odoo scripts; any edits to runtime files are limited to lint fixes that do not change behaviour, or to making the generator importable without changing its output.
- **FR-014**: A developer MUST be able to run the same lint and test commands locally with documented setup.

### Key Entities

- **Fixture dataset**: A small, committed set of stores (2), products (3) and daily sales (120 fixed days), with deliberate gaps, used only by tests.
- **Check**: A named pass/fail result on a pull request (lint, test, bundle validation); each is independently visible and required for merge.
- **Workspace credential**: The workspace host and an access token with the narrowest scope that allows bundle validation, held as encrypted repository secrets and managed by a maintainer.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of pull requests to `main` show lint, test and bundle-validation results without any manual action by the author.
- **SC-002**: The full set of checks completes in under 5 minutes from push to final result.
- **SC-003**: The test suite completes in under 1 minute.
- **SC-004**: A pull request containing a failing test or a lint error cannot be merged, verified by a deliberate failing pull request.
- **SC-005**: Zero workspace credentials are found in the repository contents or in workflow logs.
- **SC-006**: Each of the forecast rules named in the scope (28-day look-back, WAPE, bias, panel zero-fill and empty forecast days) and each generator property (row counts, 335 bad rows, reproducibility) is covered by at least one test that fails when the rule is broken.

## Assumptions

- Python 3.11 is the supported version for tests and lint, matching the Databricks serverless runtime used by the demo.
- The generator already accepts an output directory on the command line and uses a fixed seed (42); running it as a script is sufficient and no refactor into a separate module is needed unless tests require it.
- The expected 335 bad rows come from the current full-size generator configuration (0.1% of rows, split 167 missing store / 168 negative quantity); the generator test runs the full generator, which is acceptable within the one-minute test budget, otherwise the test is moved to a separate, still-required job.
- The fixture dataset is separate from the committed sample data under `data/` and is only used by forecast library tests.
- Configuring branch protection and repository secrets is a manual step done by a maintainer with admin rights; this feature documents the exact settings but cannot be fully verified from a branch alone.
- The target Databricks workspace supports token-based authentication for automation. Free Edition support must be confirmed before enabling the bundle-validation check (per the plan's Free Edition check); if unsupported, a compatible workspace is used for validation.
- Bundle validation runs only for pull requests from branches in this repository; fork and bot pull requests skip it visibly and require re-validation from a trusted branch.
- Existing lint findings in the current code are either fixed in behaviour-preserving ways or excluded with a documented rule, so the first run starts green.
- Out of scope: deployment (`bundle deploy`), running the pipelines or jobs in the workspace, testing the Odoo scripts (covered by F2), and coverage thresholds.
