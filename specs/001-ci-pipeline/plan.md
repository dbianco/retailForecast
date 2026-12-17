# Implementation Plan: CI Pipeline: Tests, Linting and Bundle Validation

**Branch**: `001-ci-pipeline` (spec header names `feature/F1-ci-pipeline`; git is still on `main`) | **Date**: 2026-12-17 | **Spec**: [spec.md](./spec.md)

## Summary

Add a GitHub Actions workflow that runs three independent jobs on every pull request to `main`: `lint` (ruff for Python, sqlfluff Databricks dialect for SQL), `test` (pytest over `tests/`) and `bundle-validate` (`databricks bundle validate` with host and token from repository secrets). Tests cover `src/forecast_lib.py` and the data generator. The generator is a notebook that calls `main()` at import time, so its logic moves into a new importable module `src/generate_data_lib.py`; the notebook becomes a thin wrapper and output stays byte-identical. Tooling config lives in one `pyproject.toml`. Branch protection and secrets are maintainer settings, documented rather than committed.

## Technical Context

**Language/Version**: Python 3.11 (CI pinned; local 3.10+ works)

**Primary Dependencies**: runtime libs already used (numpy, pandas, scikit-learn); dev tools pytest, ruff, sqlfluff; Databricks CLI (installed by the official `databricks/setup-cli` action)

**Storage**: Files only. Fixture CSVs in `tests/fixtures/`

**Testing**: pytest, with `pytest-timeout` not required; suite budget under 60 s

**Target Platform**: GitHub Actions `ubuntu-latest`

**Project Type**: Data/ML notebooks repo with a small Python library (single project)

**Performance Goals**: Test suite under 1 min; whole workflow under 5 min (jobs run in parallel, pip cache on)

**Constraints**: No runtime behavior change (FR-016); no credential in repo or logs; `data/` untouched; Free Edition (PAT, no service principal assumed)

**Scale/Scope**: About 4 test modules, 1 workflow file, 1 config file, 1 refactored module, docs section

No NEEDS CLARIFICATION items remain; see [research.md](./research.md).

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template (placeholders only), so there are no ratified principles to gate against. Result: no gates apply, no violations. Recommendation: run `/speckit-constitution` before F2. Self-imposed checks used instead: FR-016 (no runtime change), FR-014 (no secrets), simplicity (no new framework beyond pytest/ruff/sqlfluff). Re-check after design: still no violations.

## Project Structure

### Documentation (this feature)

```text
specs/001-ci-pipeline/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── ci-workflow.md
│   └── generator-module.md
└── tasks.md             # created later by /speckit-tasks
```

### Source Code (repository root)

```text
.github/workflows/ci.yml        # new: lint, test, bundle-validate jobs
pyproject.toml                  # new: ruff, sqlfluff, pytest config
requirements-dev.txt            # new: pinned dev/test dependencies
.sqlfluff                       # only if sqlfluff cannot read pyproject.toml
src/
├── generate_data_lib.py        # new: logic moved from 01_generate_data.py
├── 01_generate_data.py         # thin notebook wrapper, same output
└── forecast_lib.py             # unchanged
tests/
├── conftest.py                 # puts src/ on sys.path, fixture loaders
├── fixtures/                   # 2 stores, 3 products, 120 days (+ promotions)
├── test_forecast_features.py
├── test_forecast_metrics.py
├── test_forecast_panel.py
└── test_generator.py
README.md / CONTRIBUTING section # local commands, secret setup, branch protection
```

**Structure Decision**: Single project. `src/` stays flat (the forecast notebook imports `forecast_lib` side by side); tests add `src/` to `sys.path` through `pyproject.toml` (`pythonpath = ["src"]`).

## Complexity Tracking

No violations to justify.
