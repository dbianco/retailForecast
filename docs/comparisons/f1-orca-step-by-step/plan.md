# Implementation Plan: CI Pipeline: Tests, Linting and Bundle Validation

**Branch**: `001-ci-pipeline` (spec names `feature/F1-ci-pipeline`; see research D9) | **Date**: 2026-12-17 | **Spec**: [spec.md](./spec.md)

## Summary

Add a GitHub Actions workflow that runs ruff, sqlfluff (Databricks dialect), pytest and `databricks bundle validate` on every pull request to `main`, and protect `main` with those checks. Tests cover `src/forecast_lib.py` and the sales generator. The generator is a notebook that runs `main()` on import, so its logic moves into an importable module `src/retail_datagen.py`, and the notebook becomes a thin wrapper with identical output. Bundle validation uses a Databricks token stored as a GitHub encrypted secret and is skipped for fork PRs.

## Technical Context

**Language/Version**: Python 3.11 (pinned in CI; local 3.10+), SQL (Databricks dialect)

**Primary Dependencies**: pandas, numpy, scikit-learn (already used); dev only: pytest, ruff, sqlfluff, Databricks CLI (`databricks/setup-cli` action)

**Storage**: Files only. Fixture CSVs or in-memory fixture built by a test helper

**Testing**: pytest, `tests/` at repo root, `pythonpath = ["src"]`

**Target Platform**: GitHub Actions `ubuntu-latest`; developer laptops

**Project Type**: Data/notebook repository with no packaging; CI and tooling only

**Performance Goals**: all checks under 5 min (SC-003); local tests under 1 min (SC-004)

**Constraints**: no runtime behaviour change (FR-013); generator output byte-identical (FR-007); no credential in repo or logs (FR-010); Databricks Free Edition token availability is unconfirmed (see research D5)

**Scale/Scope**: about 4 test files, 1 workflow, 1 `pyproject.toml`, 1 `.sqlfluff`, 1 module extracted from a notebook

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template, so there are no ratified gates. Result: nothing to violate. Applied instead: the project CLAUDE.md rules (English source, no runtime change, do not "fix" the 335 bad rows in `data/`). Re-check after Phase 1: still no violations. Recommend running `/speckit-constitution` before F2.

## Project Structure

### Documentation (this feature)

```text
specs/001-ci-pipeline/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── ci-checks.md
└── tasks.md             # created by /speckit-tasks
```

### Source Code (repository root)

```text
.github/workflows/ci.yml        # new: lint, test, bundle-validate jobs
pyproject.toml                  # new: ruff + pytest config, dev dependency group
requirements-dev.txt            # new: pinned dev tools
.sqlfluff                       # new: dialect = databricks
src/
├── retail_datagen.py           # new: importable generator logic (moved, not rewritten)
├── 01_generate_data.py         # changed: thin notebook/CLI wrapper calling retail_datagen
└── forecast_lib.py             # unchanged
tests/
├── conftest.py                 # fixture dataset: 2 stores, 3 products, 120 days
├── test_forecast_features.py   # 28-day lookback
├── test_forecast_metrics.py    # wape, bias
├── test_forecast_panel.py      # build_panel fill and forecast days
└── test_datagen.py             # determinism, row counts, 335 bad rows
```

**Structure Decision**: flat `tests/` beside `src/`; no packaging. `src/` is put on `pythonpath` so `import forecast_lib` works the same as in the notebook. `retail_datagen.py` sits next to `forecast_lib.py`, following the same "module beside the notebook" pattern already in the repo.

## Complexity Tracking

No violations to justify.
