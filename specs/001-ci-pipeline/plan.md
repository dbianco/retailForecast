# Implementation Plan: CI pipeline — tests, linting and bundle validation

**Branch**: `nsandrin-clean` (spec directory `001-ci-pipeline`; the setup script reports `001-ci-pipeline`) | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: This file is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Every pull request into `main` runs three separate GitHub Actions checks, `lint`, `test` and `bundle-validate`, and branch protection requires all three. `test` runs pytest against a small committed fixture (2 stores × 3 products × 120 fixed days) for `forecast_lib`, and runs the real generator script twice into a temp directory to check row counts, the 335 bad rows and reproducibility. `lint` runs ruff and sqlfluff (Databricks dialect). `bundle-validate` runs `databricks bundle validate` using repository secrets. It always runs and fails with an explanation for fork and bot PRs, so a skipped job can never satisfy the gate.

Commit `caf26d8` already contains a first version of this. The plan keeps its structure and fixes the gaps against the spec:
- no committed fixture;
- no zero-actuals case for WAPE and bias;
- a job-level `if` that lets fork PRs bypass the required check;
- credential errors with no message;
- extra trigger branches;
- no `CONTRIBUTING.md`.

No runtime code changes (FR-013). See [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.11 (CI and ruff target, research R2); Databricks SQL dialect for `src/**/*.sql`

**Primary Dependencies**: pytest 9.2, numpy 2.0, pandas 2.3, scikit-learn 1.6 (test); ruff 0.17, sqlfluff 4.6 (lint); Databricks CLI (pinned, through `databricks/setup-cli`); GitHub Actions (`actions/checkout`, `actions/setup-python`, pinned by SHA)

**Storage**: Files only: committed CSV fixtures in `tests/fixtures/`, and generator output in pytest `tmp_path`

**Testing**: pytest; deliberate mutation checks (quickstart §3) to show each test fails when its rule is broken

**Target Platform**: GitHub-hosted `ubuntu-latest` runners; a Databricks workspace (Free Edition, or a full workspace if PATs are unavailable, research R11) for validation only

**Project Type**: CI/developer tooling around an existing data and ML demo (notebooks, a pandas library, SQL pipelines, a bundle)

**Performance Goals**: full workflow under 5 min (SC-002); test suite under 1 min (SC-003), enforced by step and job timeouts

**Constraints**:
- no runtime behaviour change (FR-013);
- no credentials in the repository or logs (FR-009);
- `pull_request` trigger only, never `pull_request_target`;
- third-party actions pinned by SHA;
- tests never write to `data/`.

**Scale/Scope**: 3 jobs; 2 test modules, about 8–10 test cases; 4 fixture CSVs (under 700 rows); 5 SQL files and 6 Python files linted

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is still the unfilled template, with no ratified principles, so there are no constitution gates to evaluate. **Result: PASS (no gates defined).** In their place, the plan is checked against the hard constraints of the spec and docs/plan.md:

| Gate (source) | Pre-design | Post-design |
| --- | --- | --- |
| No runtime behaviour change (FR-013, "Touches") | PASS: only tests, CI, config and docs are added; existing lint findings are handled with per-file ignores | PASS: generator is run as a script, no refactor; the zero-actuals result is locked in by tests, not changed |
| Credentials only in encrypted secrets, never in logs (FR-009, security notes) | PASS | PASS: step-scoped `env`, `persist-credentials: false`, no `pull_request_target`, fork PRs never reach secrets |
| Failing checks block merge (FR-012) | PASS | PASS: `bundle-validate` is never skipped (R12), so it can't pass by being skipped |
| Under 5 minutes, tests under 1 minute (SC-002, SC-003) | PASS (estimate) | PASS: parallel jobs, pip cache, enforced timeouts; R7 fallback is defined |
| Free Edition check (docs/plan.md) | Open | Resolved as a documented precondition with a fallback (R11) |

No violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/001-ci-pipeline/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R14
├── data-model.md        # Phase 1: fixture, generator expectations, check, credential
├── quickstart.md        # Phase 1: validation scenarios
├── contracts/
│   └── ci-checks.md     # Phase 1: check names, commands, branch protection
├── checklists/requirements.md
├── reviews/specify-review.md
└── tasks.md             # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
.github/workflows/
└── ci.yml                 # EDIT: triggers → PR into main + workflow_dispatch; concurrency;
                           #   bundle-validate always runs, with trust gate + credential guard;
                           #   drop `environment`; `--target dev`; SHA version comments
pyproject.toml             # EDIT: sqlfluff templater = "raw"; comments on per-file ignores
requirements-lint.txt      # keep (ruff, sqlfluff pinned)
requirements-test.txt      # keep (numpy, pandas, scikit-learn, pytest pinned)
CONTRIBUTING.md            # NEW: local setup/commands, secrets & token guidance, branch protection rule
README.md                  # EDIT: one-line pointer to CONTRIBUTING.md / CI
tests/
├── conftest.py            # NEW: load tests/fixtures/*.csv, build the panel fixture
├── fixtures/              # NEW: stores.csv, products.csv, promotions.csv (header only), sales.csv
├── test_forecast.py       # EDIT: use the committed fixture; grid/zero-fill/horizon-NaN counts;
                           #   multi-day perturbation look-back test; WAPE/bias incl. perfect + zero actuals
└── test_generator.py      # keep, plus explicit no-overlap check for bad rows
src/                       # UNCHANGED apart from the already-committed whitespace fix in
                           #   src/pipeline/retail_pipeline.sql
```

**Structure Decision**: a single-project layout. Tests live in a top-level `tests/` with `src/` on the pytest path, so there's no packaging. CI configuration lives in the existing `.github/workflows/ci.yml` and `pyproject.toml` that F1's "Touches" names.

## Phase 0 → Phase 1 outputs

- [research.md](./research.md): all decisions, including the four warnings from the specify review: Python version (R2), Free Edition token auth (R11), fork PRs against the required check (R12), and the generator runtime budget (R7).
- [data-model.md](./data-model.md): exact fixture contents and the hand-computed expected values the tests assert.
- [contracts/ci-checks.md](./contracts/ci-checks.md): the published check names and behaviour that branch protection relies on.
- [quickstart.md](./quickstart.md): local and on-GitHub validation, including mutation checks and the deliberate failing PR.

## Risks and follow-ups

- **PATs unavailable on Free Edition**: switch the secrets to a full workspace; the workflow doesn't change (R11).
- **Generator test slower than expected on runners**: apply the R7 fallback (a separate required `test-generator` job).
- **Required checks need maintainer action**: the secrets and the branch protection rule can't be verified from a branch alone. Quickstart steps 6–8 are the acceptance evidence and go in the PR description.

## Complexity Tracking

No constitution violations, so no entries.
