# PRD: F1. CI pipeline: tests, linting and bundle validation

**Product Owner:** Daniel
**Engineering Manager:** Daniel
**Client:** Internal
**Status:** Draft v0.1
**Date:** 2026-12-16
**Version:** 1.0
**Target Release:** TBD (sized M, 3 to 5 days for one developer, per `docs/plan.md`)

> **Context:** Nothing in retailForecast runs automatically today: the forecast library, the data generator and the Odoo scripts were tested by hand. F1 adds a GitHub Actions workflow that lints Python and SQL, runs pytest on a small fixture dataset and validates the Databricks bundle on every pull request, with branch protection on `main`. Features F2 to F10 depend on this safety net.

---

## 1. Problem Statement

### 1.1 Core Gaps

- There is no `tests/` folder, no `pyproject.toml`, no linter configuration and no `.github/` directory.
- `src/forecast_lib.py` (features, `build_panel`, `wape`, `bias`) is plain pandas and scikit-learn but has no automated tests. Its main invariant, that every sales-based feature looks back at least `HORIZON` (28) days, is checked by nobody.
- `src/01_generate_data.py` is a Databricks notebook (`# COMMAND ----------` cells, a `dbutils`-aware `output_dir()`), so its logic cannot be imported by a test. Its output contract (335,520 rows, 335 deliberate bad rows, deterministic for `SEED = 42`) is unchecked.
- The Odoo scripts and the SQL files (`src/pipeline/*.sql`, `src/0*.sql`) are only checked by hand. `databricks.yml` is never validated before merge.
- `main` has no branch protection.

### 1.2 Business Impact

There is no revenue effect: this is a synthetic demo. The cost is engineering risk. Each later feature (F2 to F10) changes code that has no regression check, so a break in the forecast features or the generator is found late, by hand, or not at all. A silent change to the generator also invalidates the figures quoted in `README.md`.

### 1.3 Who Experiences This Problem

- **Developers** (the maintainer and any contributor): they cannot tell whether a change broke the demo before it is merged.
- **Reviewers**: they must run the code by hand to trust a PR.
- **People reproducing the demo** from the README: they get a broken `main` if a regression slips in.

### 1.4 Scope

In this PRD: pytest tests for `forecast_lib.py` and the generator, a small fixture dataset, a refactor that makes the generator importable, ruff and sqlfluff configuration, a GitHub Actions workflow and branch protection on `main`. Deferred: tests for the Odoo scripts (F2), a real Databricks pipeline run in CI, and deploying the bundle.

---

## 2. Business Case

### 2.1 Revenue Opportunity

Not applicable. F1 is internal tooling for a demo with synthetic data and no customers. Value is avoided rework, not revenue. TBD: the maintainer may estimate hours saved per feature.

### 2.2 Customer Pipeline

| Customer | Stage | Estimated Deal Impact | Notes |
| --- | --- | --- | --- |
| None (internal) | n/a | n/a | Consumers are the features F2, F4, F6, F8 and F10, which list F1 as a dependency in `docs/plan.md` |

### 2.3 New Market / Segment Unlock

None. F1 is an enabler for the other nine features.

### 2.4 Cost of Inaction

- Each of the nine later features has to be verified by hand, with no check that the forecast or the generator still behave.
- Regressions in `forecast_lib.py` or in the generator's bad-row counts would reach `main` unnoticed and make the README's documented numbers wrong.
- The planned SDLC cycle (PR review with test results) has nothing to show as "test results".

---

## 3. Goals

| # | Goal | Type | Target | OKR Reference |
| --- | --- | --- | --- | --- |
| G-1 | Every PR is checked automatically by lint, tests and bundle validation | Technical | 100% of PRs to `main` trigger the workflow | — |
| G-2 | A failing check blocks merge | Technical | Branch protection on `main` requires the CI checks; 0 merges with a red check | — |
| G-3 | CI is fast enough to be used | User | Workflow wall time under 5 minutes; test suite under 1 minute | — |
| G-4 | The core logic is covered by tests | Technical | Tests for the 3 `forecast_lib.py` behaviours and 3 generator behaviours listed in REQ-04 and REQ-05, all passing | — |
| G-5 | No secret is stored in the repository | Technical | 0 credentials in the repo; the Databricks token lives only in GitHub encrypted secrets | — |

---

## 4. Non-Goals

| # | Non-Goal | Rationale |
| --- | --- | --- |
| NG-1 | Unit tests for `odoo/odoo_client.py`, `odoo_extract.py` and `seed_odoo_crm.py` | Covered by F2 |
| NG-2 | Running the Lakeflow pipeline, the forecast notebook or the dashboard on Databricks in CI | Needs a workspace run and compute; out of scope for a fast PR check |
| NG-3 | Deploying the bundle (`databricks bundle deploy`) from CI | F1 only validates; deploy is a separate decision |
| NG-4 | Changing runtime behaviour or output of the generator or the forecast code | `docs/plan.md` states F1 makes no change to runtime code; the generator refactor must be output-identical |
| NG-5 | Code coverage thresholds | No agreed target; can follow once tests exist |
| NG-6 | Fixing existing lint findings by changing logic | Findings are fixed mechanically or suppressed with justification, not by redesign |

---

## 5. User Stories

**Persona: Developer**
> Maintains the demo or contributes a feature. Works on a branch, opens a PR to `main`, and wants fast feedback without running a Databricks workspace.

**Persona: Reviewer**
> Reviews a PR before merge and wants to see test results instead of re-running the code.

### Automated checks

**US-01. Automatic checks on every PR**
As a developer, I want every pull request to run tests and checks automatically, so that I know a change did not break the demo before it is merged.

- Given a PR is opened or updated against `main`, when the workflow runs, then it executes lint, tests and bundle validation and reports each as a separate check.
- Given any of those steps fails, when the run ends, then the PR shows a failed check.

**US-02. Merge blocked on failure**
As a reviewer, I want a failing test or lint error to block merging, so that `main` always stays green.

- Given a PR with a failing test or a lint error, when someone tries to merge, then GitHub refuses because the required checks have not passed.

**US-03. Fast local run**
As a developer, I want to run the same lint and tests locally with a few commands, so that I can fix problems before pushing.

- Given a fresh clone and the documented install command, when I run ruff, sqlfluff and pytest, then I get the same results as CI.

### Test coverage

**US-04. Forecast library is protected by tests**
As a developer, I want tests for `forecast_lib.py`, so that I can change features or the model without silently breaking the forecast.

- Given the fixture dataset, when the tests run, then they assert the lag, metric and panel behaviours in REQ-04.

**US-05. Generator output is protected by tests**
As a developer, I want tests for the data generator, so that the sample data and the README figures stay reproducible.

- Given the generator module and its seed, when the tests run, then they assert the counts and determinism in REQ-05.

### Secrets

**US-06. Bundle validation without leaking credentials**
As a developer, I want `databricks bundle validate` to run in CI with credentials from GitHub secrets, so that no token is ever committed.

- Given the secrets are configured, when a same-repo PR runs, then validation authenticates and succeeds on a valid bundle.
- Given a PR from a fork, when the workflow runs, then no secret is exposed and the bundle step is skipped with a clear message.

### User Story Traceability

| Story | Description | Requirements |
| --- | --- | --- |
| US-01 | Automatic checks on every PR | REQ-01, REQ-03, REQ-06 |
| US-02 | Merge blocked on failure | REQ-07 |
| US-03 | Fast local run | REQ-02, REQ-09 |
| US-04 | Forecast library tests | REQ-04, REQ-08 |
| US-05 | Generator tests | REQ-05, REQ-10 |
| US-06 | Bundle validation with secrets | REQ-06 |

---

## 6. Prototype / Design Reference

Design pending: not applicable to a CI workflow. No UI. The input is `docs/plan.md`, section F1.

---

Section 7 (Validation Rules) omitted — no user-facing input validation required.

---

## 8. Requirements

### P0 — Must Have (MVP)

**REQ-01. GitHub Actions workflow**
A workflow `.github/workflows/ci.yml` runs on `pull_request` to `main` (and on push to `main`) with separate jobs or steps for lint, tests and bundle validation.
- [ ] Workflow file exists and triggers on PRs to `main`
- [ ] Lint, tests and bundle validation appear as separate named checks
- [ ] Python is pinned to 3.11; dependencies are cached
- [ ] The workflow declares least-privilege `permissions` (`contents: read`)

**REQ-02. Project configuration**
A `pyproject.toml` holds ruff, sqlfluff (or `.sqlfluff`) and pytest settings, and the dev dependencies with pinned versions.
- [ ] ruff, sqlfluff and pytest are configured in the repo
- [ ] Tool versions are pinned so CI and local runs match
- [ ] Notebook cell markers (`# COMMAND ----------`, `# MAGIC`) do not cause lint errors

**REQ-03. Linting**
Ruff lints and checks formatting for Python files (`src/`, `odoo/`, `tests/`). Sqlfluff with the Databricks dialect lints every `.sql` file under `src/`.
- [ ] `ruff check` passes on the whole repository
- [ ] `sqlfluff lint` passes with the Databricks dialect on all SQL files
- [ ] Any rule disabled has a one-line justification in the config
- [ ] The metric view and pipeline syntax (`CREATE OR REFRESH STREAMING TABLE`, `MEASURE`) parses, or the exact exclusions are documented

**REQ-04. Tests for `forecast_lib.py`**
- [ ] Every `lag_*` and rolling feature produced by `add_features` uses a shift of at least 28 days (`HORIZON`)
- [ ] `wape` and `bias` return the expected values on small hand-computed inputs, including the sign convention (positive = over-forecast)
- [ ] `build_panel` fills missing days up to the last sale date with 0 units and leaves the days after it as NaN
- [ ] Tests use the fixture dataset and never read from `data/`

**REQ-05. Tests for the generator**
- [ ] Generator logic is moved out of the notebook into an importable module (for example `src/retail_data.py`), and `01_generate_data.py` calls it, with identical output
- [ ] Row counts match: 335,520 rows over the full range, and the expected counts for the fixture range
- [ ] Exactly 335 deliberate bad rows (167 without store, 168 with negative units) at the default settings
- [ ] Same seed produces identical output; a different seed produces different output
- [ ] The generated files under `data/` are byte-identical before and after the refactor

**REQ-06. Bundle validation with secrets**
- [ ] `databricks bundle validate` runs in CI using `DATABRICKS_HOST` and `DATABRICKS_TOKEN` from GitHub secrets
- [ ] No credential appears in the repository, workflow logs or `databricks.yml`
- [ ] On PRs from forks (no secrets available), the step is skipped without failing the run, and the skip is visible in the log
- [ ] The token's scope is the minimum that allows validation

**REQ-07. Branch protection**
- [ ] `main` requires the lint, tests and bundle-validation checks to pass before merge
- [ ] Direct pushes to `main` that skip checks are disallowed, or the exception is documented
- [ ] The setting is documented in the README or `docs/` so it can be reproduced

**REQ-08. Fixture dataset**
- [ ] A fixture of 2 stores, 3 products and 120 days with a few promotions is stored under `tests/fixtures/` or built by a helper
- [ ] The fixture includes at least one day without sales, to exercise zero filling
- [ ] The whole test suite runs in under 1 minute on a CI runner

### P1 — Should Have

**REQ-09. Documented local commands**
- [ ] README lists the install, lint, test and format commands
- [ ] `CLAUDE.md` is updated with the commands, including how to run a single test

**REQ-10. Fast, reliable runs**
- [ ] The full workflow finishes in under 5 minutes
- [ ] Pip dependencies are cached between runs
- [ ] A flaky test is not accepted: tests have no network access and no time dependence

### P2 — Future Consideration

**REQ-11. Extended checks**
- [ ] Coverage reporting with a threshold
- [ ] A scheduled run of the Odoo scripts against a containerised Odoo (after F2)
- [ ] SQL checks against DuckDB with the fixture data, as done manually today
- [ ] A dependency and secret scan step (the security review in `docs/plan.md` step 6 is currently manual)

---

## 9. Success Metrics

### Leading Indicators

| Metric | Target | Measurement |
| --- | --- | --- |
| Workflow duration (1 week) | Under 5 minutes | GitHub Actions run history |
| Test suite duration (1 week) | Under 1 minute | pytest `--durations` output in CI |
| PRs with all three checks reported (1 month) | 100% | GitHub PR checks list |
| Failing checks that blocked a merge (1 month) | At least one demonstrated with a test PR | Test PR with a deliberately failing test |

### Lagging Indicators

| Metric | Target | Measurement |
| --- | --- | --- |
| Merges to `main` with a red check (60 days) | 0 | GitHub branch protection and merge history |
| Regressions in forecast or generator found after merge (90 days) | 0 | Issue tracker / manual review of F2 to F10 PRs |
| Flaky run rate (90 days) | Under 2% of runs rerun without code change | GitHub Actions run history |

---

## 10. Open Questions

| # | Question | Owner | Blocking? |
| --- | --- | --- | --- |
| OQ-1 | Does Databricks Free Edition allow a personal access token usable by `databricks bundle validate`, and can it be read-only? If not, the bundle step needs a full workspace. `docs/plan.md` asks for this check in the PRD | Engineering | Yes — needed before REQ-06 is implemented |
| OQ-2 | Does `sqlfluff` Databricks dialect parse streaming tables, materialized views, `CREATE METRIC VIEW` and `MEASURE()`? If not, which files are excluded or which rules are relaxed? | Engineering | No — can default to excluding unparsable files with a documented reason for v1 |
| OQ-3 | Is the repository public or private, and does the plan support branch protection (private repos on the free plan do not enforce it)? | Product | Yes — needed before REQ-07 |
| OQ-4 | Where should the generator module live and be named (for example `src/retail_data.py`), given that Databricks Git folders import modules from the notebook's folder? | Engineering | No — can default to `src/retail_data.py` next to `forecast_lib.py` |
| OQ-5 | Should bundle validation also run for PRs from forks, using a non-secret mode (`bundle validate` needs auth)? | Engineering | No — can default to skipping it for forks |
| OQ-6 | Which Python and dependency versions does the Databricks serverless runtime use, so CI matches it? | Engineering | No — can default to Python 3.11 |

---

## 11. Timeline Considerations

### Hard Deadlines

None. No external or contractual deadline. F1 should finish before F2, F4, F6, F8 and F10 start, because they depend on it.

### Proposed Phasing

| Phase | Scope | Duration | Dependencies |
| --- | --- | --- | --- |
| Phase 1: Tooling | `pyproject.toml`, ruff and sqlfluff config, fix or justify existing findings (REQ-02, REQ-03) | 1 day | OQ-2 |
| Phase 2: Testability | Extract the generator into a module, build the fixture (REQ-05 refactor, REQ-08) | 1 day | OQ-4 |
| Phase 3: Tests | `forecast_lib.py` and generator tests (REQ-04, REQ-05) | 1 to 2 days | Phase 2 |
| Phase 4: CI and protection | Workflow, secrets, branch protection, docs (REQ-01, REQ-06, REQ-07, REQ-09) | 1 day | OQ-1, OQ-3 |

### Key Dependencies

- OQ-1: Free Edition token support for bundle validation.
- OQ-3: repository visibility and branch protection availability.
- No dependency on other features; F2, F4, F6, F8 and F10 depend on F1.
