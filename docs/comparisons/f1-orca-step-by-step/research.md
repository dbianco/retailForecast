# Research: F1 CI Pipeline

## D1. Generator extraction
- **Decision**: Move constants and `build_*` functions into `src/retail_datagen.py`; keep `01_generate_data.py` as the notebook that imports it and calls `main()`. Expose `generate(seed=SEED) -> (stores, products, promos, sales)` and `write_all(out_dir, ...)`.
- **Rationale**: The notebook calls `main()` at import and reads `dbutils`, so it cannot be imported by tests. A sibling module follows the `forecast_lib.py` pattern, which the notebook already imports.
- **Alternatives**: run the script via subprocess in tests (slow, hard to assert on frames); `runpy` (fragile with `sys.argv`).
- **Check**: Regenerate into a temp dir and diff against `data/` (must be identical), plus a test on a stable hash.

## D2. Notebook import path in Databricks
- **Decision**: Import with the same approach `04_demand_forecast.py` uses for `forecast_lib` (to be read during tasks; a bundle-deployed notebook has `src/` as its working dir).
- **Risk**: if the import differs, the notebook breaks only in a workspace, where CI cannot see it. Mitigation: mirror the existing import line exactly and note it in the PR.

## D3. Bad-row count and the fixture
- **Finding**: bad rows are `int(n * 0.001)` split in half. The 2x3x120 fixture has 720 rows, so 0 bad rows. 335 (167 + 168) only occurs on the full dataset.
- **Decision**: Forecast tests use the small fixture. The generator test runs the full generation once (session-scoped fixture, about 336k rows; expected a few seconds) to assert 167, 168 and 335. Measure its time during implementation; if it threatens SC-004, parametrize the generator window (START/END) and assert the proportional rule on a mid-size run plus the full count in CI only.
- **Alternatives**: assert only the formula on the fixture (would not catch a changed seed or count, which SC-006 requires).

## D4. Fixture dataset
- **Decision**: Build it in `conftest.py` from code (2 stores, 3 products, 120 days of seeded random units, one promotion), not committed CSVs.
- **Rationale**: No binary or data files to maintain; spec says "small, fixed"; a fixed seed keeps it fixed.
- **Alternative**: committed CSVs (more reviewable data, more files).

## D5. Bundle validation credentials (NEEDS CLARIFICATION in spec)
- **Open**: whether Databricks Free Edition issues a personal access token or OAuth client usable from CI. Not verifiable from the repo.
- **Decision**: Implement the job with `DATABRICKS_HOST` and `DATABRICKS_TOKEN` read from GitHub secrets, in an environment named `databricks-validate`. Add a pre-step that fails clearly if secrets are missing on non-fork PRs, and a fallback: if the maintainer confirms Free Edition has no token, the job runs `databricks bundle validate` only when secrets exist and is not a required check (documented), while lint and tests stay required.
- **Needs from maintainer**: confirm token availability before tasks for the validate job.

## D6. Fork PRs
- **Decision**: Trigger on `pull_request` (not `pull_request_target`). The validate job has `if: github.event.pull_request.head.repo.full_name == github.repository`. Fork PRs get a skipped job with a summary note. A required check that is skipped counts as passing in GitHub, so lint and tests carry the protection for forks.

## D7. Lint scope and introduction
- **Decision**: ruff (check only, no formatter, to avoid mass diffs) with a conservative rule set (`E`, `F`, `I` optional) and per-file ignores where notebooks need them (`# COMMAND ----------`, `dbutils` as `F821`, E402 after notebook cells). sqlfluff with `dialect = databricks`; exclude rules that clash with `MEASURE(...)`, `CREATE OR REFRESH STREAMING TABLE`, `${}`; fix with `sqlfluff fix` only where it cannot change semantics, otherwise disable the rule in `.sqlfluff`.
- **Risk**: sqlfluff's Databricks dialect may not parse metric view YAML syntax in `02_metric_view.sql` or Lakeflow statements. If parsing fails, exclude those files with a comment, and record it as a known gap.
- **Constraint**: first run on `main` must pass (spec edge case). Run both tools on the whole repo and tune before enabling.

## D8. Dependencies and caching
- **Decision**: `requirements-dev.txt` pins ruff, sqlfluff, pytest plus the runtime libs the tests need (pandas, numpy, scikit-learn). `actions/setup-python` with pip cache. Pin actions to major versions. Job `permissions: contents: read`.

## D9. Branch naming mismatch
- **Finding**: Spec Kit created `001-ci-pipeline`; the spec header and CLAUDE.md say `feature/F1-ci-pipeline`.
- **Decision**: Not changed here. Pick one before opening the PR; branch protection applies to `main` only, so either works.

## D10. Branch protection
- **Decision**: Configure through repository settings or `gh api` once, documented in the quickstart. It is a manual, maintainer-side step and is outside the repo's files. Required checks: `lint`, `test`, and (if D5 allows) `bundle-validate`. Require branches up to date: off, to keep the demo simple.
