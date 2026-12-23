# Research: CI pipeline — tests, linting and bundle validation

**Feature**: `001-ci-pipeline` | **Date**: 2026-12-23 | **Plan**: [plan.md](./plan.md)

There are no open NEEDS CLARIFICATION items in the Technical Context. This file records the decisions behind it, including the four warnings in `reviews/specify-review.md`.

Starting point: commit `caf26d8` on this branch already holds a first version of F1 (`.github/workflows/ci.yml`, `pyproject.toml`, `requirements-*.txt`, `tests/test_forecast.py`, `tests/test_generator.py`, and a one-line whitespace fix in `src/pipeline/retail_pipeline.sql`). Each decision below says whether that version is kept or changed.

---

## R1. CI platform and check layout

- **Decision**: GitHub Actions, one workflow `.github/workflows/ci.yml` with three jobs whose names are the required checks: `lint`, `test`, `bundle-validate`. Triggers: `pull_request` targeting `main` (types `opened`, `synchronize`, `reopened`), plus `workflow_dispatch` for manual re-runs. A `concurrency` group per PR with `cancel-in-progress: true`. Workflow-level `permissions: contents: read`.
- **Rationale**: FR-001 and FR-011. The repository is on GitHub, and branch protection can require jobs by name. Separate jobs run in parallel, so total time is about the slowest job, not the sum (SC-002).
- **Change from `caf26d8`**: the triggers currently list extra branches (`dbianco`, `nsandrin-clean`, `feature/F1-nsandrin-ci`) and `push` events. Cut these down to PRs into `main` plus `workflow_dispatch`, so check results stay unambiguous.
- **Alternatives considered**: one job with three steps (rejected because a developer can't see which check failed: FR-011); a reusable workflow per check (more indirection than three small jobs need).

## R2. Python version

- **Decision**: Python 3.11 in CI, with `target-version = "py311"` in ruff.
- **Rationale**: the spec's assumption is that 3.11 matches Databricks serverless. The review asked for this to be confirmed, not taken as fixed. Serverless environment versions 1 and 2 use Python 3.10/3.11. Newer environment versions use 3.12, and the code uses no syntax that differs between them. Pinning 3.11 is the conservative choice.
- **Follow-up**: if the demo workspace's serverless environment version moves on, change `python-version` and `target-version` together. This is a one-line change and doesn't affect the design.
- **Alternatives considered**: a 3.11/3.12 matrix (doubles CI minutes for no demo benefit).

## R3. Test runner and dependency pins

- **Decision**: pytest, with `pythonpath = ["src"]` and `testpaths = ["tests"]` in `pyproject.toml`. Test dependencies are pinned exactly in `requirements-test.txt` (numpy, pandas, scikit-learn, pytest), and lint dependencies in `requirements-lint.txt` (ruff, sqlfluff). The pip cache is keyed on each requirements file.
- **Rationale**: F1 names pytest. Exact pins make local and CI results match (FR-014), and the cache keeps installs at a few seconds (SC-002).
- **Kept from `caf26d8`**.

## R4. Fixture dataset (FR-007)

- **Decision**: commit CSVs under `tests/fixtures/`: `stores.csv` (2 rows), `products.csv` (3 rows), `sales.csv` (fixed dates 2025-01-01 to 2025-04-30, 120 days), and an empty `promotions.csv` with headers. Deliberate gaps:
  - one store-product pair (`S2`/`P3`) has no sales at all;
  - other pairs are missing scattered days, including a whole day with no sales in any pair;
  - the last sale date is 2025-04-30 for at least one pair, and some pairs stop earlier, so "up to the last sale date" means the global last date, which is what `build_panel` does.

  A `tests/conftest.py` fixture loads them and builds the panel. Expected values (grid size, zero-filled cells, lag values) are worked out by hand in `data-model.md`.
- **Rationale**: the `caf26d8` test builds an in-memory frame with one pair and one gap. That doesn't meet "committed fixture dataset" (FR-007) and only weakly exercises zero-fill. CSVs are reviewable, deterministic (fixed dates, no `today()`), and keep the test well under a second.
- **Alternatives considered**: deriving the fixture by subsetting the generator output (couples forecast tests to generator changes); parquet (not human-readable in a PR diff).

## R5. 28-day look-back test (FR-002)

- **Decision**: a perturbation test. For every day `D` in a chosen set (including a forecast-horizon day and the first day where `lag_28` is defined), replace every target value in `(D − 28, D]` with a sentinel (for example 999 or NaN), recompute `add_features`, and assert that all of `FEATURES` for day `D` are unchanged. Also assert that `HORIZON == 28` and `min(LAGS) >= 28`, and check one hand-computed `lag_28` value against the fixture.
- **Rationale**: this catches a leak from any feature, including rolling means and future feature columns, not just the named lags. That is what "fails when the rule is broken" requires (SC-006).
- **Kept in substance from `caf26d8`**. Change it to use the committed fixture and several days.

## R6. WAPE and bias (FR-003)

- **Decision**: parametrised cases on small inputs with hand-computed results:
  - over-forecast, bias > 0;
  - under-forecast, bias < 0;
  - perfect forecast, WAPE = 0 and bias = 0;
  - **zero actuals**: lock in the current behaviour without changing runtime code. When the sum of actuals is 0 and the forecast is non-zero, the result is `inf`. When both are all zeros, it is `nan`. In both cases numpy raises a `RuntimeWarning`, asserted with `pytest.warns`.
- **Rationale**: FR-003 asks for sign and the zero-actuals case. FR-013 forbids changing runtime behaviour, so the test documents today's result. That way, any future change to divide-by-zero handling is a deliberate and visible test change.
- **Change from `caf26d8`**: add the perfect-forecast and zero-actuals cases.

## R7. Running the generator outside Databricks (FR-005, FR-006) and the one-minute budget

- **Decision**: run `src/01_generate_data.py` as a script with `subprocess`, passing a `tmp_path` output directory, twice. Compare all 26 CSV files byte for byte. Check the row counts: 12 stores, 40 products, 192 promotions, 23 monthly sales files, 335,520 sales rows. Check the bad rows: 167 missing `store_id`, 168 negative `units_sold`, 335 in total, with no overlap. This all runs in the single `test` job.
- **Rationale**: the script already has `output_dir()` fallback to `sys.argv[1]` and a fixed `SEED = 42`, so no refactor is needed (FR-013). The workload is vectorised numpy over 699 × 12 × 40 cells plus 23 CSV writes, estimated at about 3–6 s per run on a GitHub runner. Two runs come to roughly 15 s, well inside SC-003. The review asked for a measured number: the quickstart has a timing step (`pytest --durations=5`), and the first CI run records it in the PR description.
- **Fallback (only if the measured test suite exceeds 45 s)**: mark the generator test `@pytest.mark.slow` and run it in a fourth required job, `test-generator`. The fallback is written down here so it doesn't need a new decision later.
- **Alternatives considered**: importing the module (it calls `main()` at import time, and changing that touches runtime code); a scaled-down generator (wouldn't produce the 335 figure the spec names).

## R8. Python lint

- **Decision**: `ruff check .` with `select = ["E4", "E7", "E9", "F"]` (ruff's default set), `builtins = ["spark", "dbutils", "display"]` for notebook globals, and these per-file ignores for existing findings: `01_generate_data.py` F841, `04_demand_forecast.py` F401/E402, `forecast_lib.py` E741. Each ignore has a comment explaining it is kept to avoid touching runtime code.
- **Rationale**: a default rule set catches unused and undefined names (US2) without a style rewrite. Per-file ignores give a green first run with no behaviour change (FR-013) and are documented as the spec asks.
- **Kept from `caf26d8`**. Add the "why" comment for each ignore entry.
- **Alternatives considered**: `ruff format --check` (would reformat every runtime file, which breaks the no-runtime-change constraint).

## R9. SQL lint

- **Decision**: `sqlfluff lint src` with `dialect = "databricks"`, `templater = "raw"` (the SQL has no Jinja or `${}` placeholders), `rules = "LT01,LT02"` and `large_file_skip_byte_limit = 0`. Parse failures (`PRS`) are always reported whatever the rule selection, so an unparseable statement fails the check (US2 scenario 3).
- **Rationale**: the important guarantee is "parses in the Databricks dialect". A small layout rule set keeps the first run green after the existing one-line whitespace fix. That fix is in a SQL comment/whitespace only, so there's no behaviour change.
- **Kept from `caf26d8`**. Add `templater = "raw"` explicitly so behaviour doesn't depend on sqlfluff defaults.
- **Alternatives considered**: the full sqlfluff rule set (hundreds of style findings in runtime SQL, which goes against FR-013).

## R10. Bundle validation and credentials (FR-009, FR-010)

- **Decision**:
  - Install the Databricks CLI with `databricks/setup-cli`, pinned by commit SHA and CLI version.
  - Read `DATABRICKS_HOST` and `DATABRICKS_TOKEN` from **repository secrets** into step `env` only.
  - Use `actions/checkout` with `persist-credentials: false`.
  - Before validating, a guard step fails with `::error::Bundle validation credentials are missing: set repository secrets DATABRICKS_HOST and DATABRICKS_TOKEN` if either is empty.
  - Run `databricks bundle validate --target dev`. A rejected token makes the CLI exit non-zero with an auth error, which fails the check.
  - GitHub masks secret values in logs. No `set -x`, and secret values are never echoed.
- **Token scope**: a personal access token (or a service principal's OAuth M2M secret, where the workspace offers it) for a dedicated, least-privileged user. `bundle validate` only reads workspace metadata. Workspace PATs can't be scoped to read-only, so least privilege comes from the identity's permissions (no admin; `CAN_VIEW` on the workspace folder). Rotate every 90 days. `CONTRIBUTING.md` documents this.
- **Change from `caf26d8`**: drop `environment: databricks-validate` (the spec says repository secrets, and an environment with protection rules would add a manual wait); replace the bare `exit 1` with the explicit error message; add `--target dev`; pin `setup-cli` with a version comment.
- **Alternatives considered**: GitHub OIDC to Databricks workload identity federation (best practice on full workspaces, but needs account-console access that Free Edition doesn't have); committing a `.databrickscfg` (forbidden).

## R11. Databricks Free Edition and token auth (review warning 2)

- **Decision**: the bundle is compatible with Free Edition: it uses only serverless compute (`serverless: true` pipeline and a notebook task without a cluster). The Free Edition limitations page ([docs.databricks.com](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)) lists serverless-only compute, no account console and restricted outbound access. It does not list workspace personal access tokens as unavailable, so PAT auth for `bundle validate` is expected to work. Calls from GitHub-hosted runners go *into* the workspace, so the outbound restriction doesn't apply.
- **Precondition, not verifiable from a branch**: before marking `bundle-validate` as required, a maintainer generates a PAT in the Free Edition workspace (User Settings → Developer → Access tokens). If that option is missing, the workspace admin setting for PATs is off or unsupported, and the check targets a full (trial or paid) workspace instead. The workflow doesn't change, only the two secret values. The outcome is recorded in the PR description.
- **Rationale**: docs/plan.md asks for this to be settled up front. The design is the same either way, so the remaining uncertainty is a setup step, not a design risk.
- **Alternatives considered**: OAuth M2M with a service principal (needs the account console, which Free Edition doesn't have).

## R12. Fork and bot PRs vs a required check (review warning 3)

- **Decision**: `bundle-validate` **always runs**; it is never skipped with a job-level `if`. Its first step works out whether the PR is trusted: `github.event.pull_request.head.repo.full_name == github.repository` and the actor isn't a bot.
  - Trusted: continue to the credential guard and validation.
  - Untrusted (fork or bot): write a step summary and an `::error::` annotation saying "Bundle validation needs repository secrets, which are not available to pull requests from forks or bots. A maintainer must push this branch to the repository and open the PR from there," then exit 1.
- **Rationale**: GitHub treats a job skipped by `if` as **passing** for required status checks, so skipping would let fork PRs bypass the gate (violates FR-012). Failing with a clear message keeps the gate closed. Re-opening from a trusted branch is the documented path to green, so the PR isn't stuck forever. No secrets are exposed to untrusted code, because the trigger stays `pull_request`, never `pull_request_target`.
- **Change from `caf26d8`**: it currently uses a job-level `if`, which is the bypass described above.
- **Alternatives considered**: `pull_request_target` (runs fork code with secrets, a known supply-chain risk, rejected); skipping and relying on reviewers (advisory only, rejected).

## R13. Branch protection and documentation (FR-012, FR-014)

- **Decision**: add `CONTRIBUTING.md` with:
  - local setup (`python3.11 -m venv .venv`, `pip install -r requirements-lint.txt -r requirements-test.txt`);
  - the exact commands CI runs;
  - the secrets to create and the token guidance from R10/R11;
  - the branch protection rule for `main`: require a PR, require status checks `lint`, `test`, `bundle-validate`, require branches to be up to date, and include administrators.

  Add a short README pointer as well. A maintainer applies these settings by hand. The quickstart includes a deliberate failing PR to verify SC-004.
- **Rationale**: these are admin settings that can't be committed (spec assumption). Writing them down exactly makes them repeatable.
- **Alternatives considered**: managing protection with a GitHub ruleset JSON via `gh api` (an option for maintainers, and the command is noted in CONTRIBUTING, but it isn't required).

## R14. Supply-chain hygiene

- **Decision**: pin all third-party actions by full commit SHA with a `# vX.Y.Z` comment, pin Python dependencies exactly, and give each job `timeout-minutes: 5` (with `test` running pytest under a 1-minute step timeout). No new runtime dependencies.
- **Rationale**: the security notes in docs/plan.md, plus the SC-002/SC-003 budgets, enforced by the runner rather than just measured.
- **Kept from `caf26d8`**. Add the missing version comments on the `test` and `bundle-validate` steps.
