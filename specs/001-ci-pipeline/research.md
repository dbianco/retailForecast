# Research: F1 CI Pipeline

## R1. Making the generator testable
- **Decision**: Move all logic from `src/01_generate_data.py` into `src/generate_data_lib.py`. It exposes `generate(out_dir, seed=SEED)` and pure builders; `main()` is no longer called at import. The notebook keeps the markdown header, the `output_dir()` widget logic and one call. Local `python src/01_generate_data.py ./data` keeps working.
- **Rationale**: The current file runs `main()` on import and reads `dbutils`, so tests cannot import it. A sibling module mirrors how `forecast_lib.py` is already used by its notebook.
- **Alternatives**: Run the script via `subprocess` in tests (slower, no unit access to row counts); guard `main()` with `if __name__ == "__main__"` only (works for tests but leaves the notebook logic mixed with `dbutils`).
- **Check**: Generate before and after the refactor and compare checksums of every file in `data/`; they must match.

## R2. The 335 bad rows
- **Decision**: Test against a full default-size generation (699 days x 12 stores x 40 products = 335,520 rows, so `int(n*0.001)` = 335, split 167 null store and 168 negative units). Count via `isna` on `store_id` and `units_sold < 0`.
- **Rationale**: The count depends on the full row total, so the 2x3x120 fixture cannot reproduce it. Full generation is a few seconds in memory; do not write files for this test.
- **Alternatives**: Parameterize the bad-row rate (would change runtime code shape); assert on the committed `data/sales` CSVs (couples tests to sample data).

## R3. Determinism test
- **Decision**: Run `generate` twice with seed 42 into two `tmp_path` dirs and compare file bytes (or a hash per file); also assert a different seed gives different output.
- **Rationale**: Covers the "same seed, same output" criterion and detects accidental global RNG use.

## R4. Forecast library tests
- **Decision**: Small hand-built fixtures from `tests/fixtures/`. Lag test: after `add_features`, for each `lag_N` column assert `N >= HORIZON` for the sales-derived feature names (`lag_*`, `mean_*_lag28`) and verify values by shifting a known series (a value at day t appears at day t+N). Metrics: tiny arrays with hand-computed `wape` and `bias` (include a non-zero bias). Panel: sales with a gap, assert gap days are 0.0 and days after the last sale are NaN.
- **Rationale**: Name-based lag assertion alone could miss a wrong shift, so value-based checks back it.
- **Mutation proof (SC-005)**: documented manual step in quickstart: change a lag to 27, expect failure.

## R5. Fixture dataset
- **Decision**: Commit a derived fixture under `tests/fixtures/`: `stores.csv` (2), `products.csv` (3), `sales.csv` (120 days, 720 rows), `promotions.csv` (a few rows touching those products). Derive it from `generate_data_lib` with a small script kept in `tests/fixtures/README.md` (or build in a session fixture) so provenance is clear. Never edit `data/`.
- **Rationale**: Meets "2 stores, 3 products, 120 days". Committed files keep tests independent of generator changes.

## R6. Python lint
- **Decision**: ruff, configured in `pyproject.toml`. Start with rule sets `E,F,W,I,B` and line length matching the code (about 130; code has long lines). Per-file ignores for notebooks: `E402` (imports after `# COMMAND ----------`), and `F821` for `dbutils`/`spark`/`display` via `builtins` setting. Run `ruff check` and `ruff format --check` only if the code base is formatted; otherwise lint only (avoid mass reformat, SC-007).
- **Rationale**: Single config file (FR-008); narrow exceptions (FR-009).

## R7. SQL lint
- **Decision**: sqlfluff with `dialect = databricks`, config in `pyproject.toml` (`[tool.sqlfluff]`). Lint `src/**/*.sql`. Expect false positives on `CREATE OR REFRESH STREAMING TABLE`, `MEASURE()`, `${}`, `-- MAGIC` notebook headers; handle with narrow `exclude_rules` and a documented list, and fail explicitly (not skip) on parse errors. Also `03_dashboard_queries.sql` is not a runnable notebook: lint it as plain SQL.
- **Rationale**: The repo SQL "has not run in a workspace yet"; the linter's parse step is a free syntax check. Exact exclusions are found during implementation by running it on `main`.
- **Open risk**: if sqlfluff cannot parse some Databricks-only construct, exclude that file in `.sqlfluffignore` with a comment rather than silently dropping rules globally.

## R8. Bundle validation and credentials
- **Decision**: `databricks/setup-cli@main` (pin a released tag) installs the CLI; step env `DATABRICKS_HOST` and `DATABRICKS_TOKEN` from `secrets.*`; run `databricks bundle validate` (default target `dev`). Secrets are only exposed as env on that step, never echoed. GitHub masks secret values in logs.
- **Rationale**: FR-014; env-based auth means no `.databrickscfg` file written.
- **Fork PRs**: job condition `if: github.event.pull_request.head.repo.full_name == github.repository`; otherwise a one-line "skipped: no secrets on fork PRs" step. Note a skipped required check shows as passing on GitHub; acceptable per the spec assumption.
- **Auth vs definition errors**: a pre-step `databricks current-user me` fails with its own step name, so an expired token is distinguishable from a validation error (spec edge case).
- **Token scope**: Free Edition PATs have no fine-grained scopes; document creating a dedicated token with a short expiry and rotating it (FR-015). Confirm availability of PATs on Free Edition during implementation (docs/plan.md asks for this check).

## R9. Speed
- **Decision**: three parallel jobs; `actions/setup-python` with `cache: pip`; lint job installs only ruff and sqlfluff; test job installs numpy, pandas, scikit-learn, pytest. Target well under 5 min.

## R10. Branch protection
- **Decision**: Not committable. Document steps for a maintainer: Settings, Branches, rule for `main`, require status checks `lint`, `test`, `bundle-validate`, require branches to be up to date. Optionally a `gh api` command in the docs. Enable only after the first green run on `main` (SC-007). Required check names must match the job names in [contracts/ci-workflow.md](./contracts/ci-workflow.md).
