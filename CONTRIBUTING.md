# Contributing

Every pull request to `main` runs three independent checks in GitHub Actions
(`.github/workflows/ci.yml`): `lint`, `test` and `bundle-validate`.

## Local checks

Run the same checks before you push (Python 3.11 matches CI; 3.9+ works locally):

```bash
pip install -r requirements-dev.txt   # pytest, ruff, sqlfluff, numpy, pandas, scikit-learn
ruff check .                          # Python lint
sqlfluff lint src                     # SQL lint (Databricks dialect)
pytest                                # tests, about 10 seconds (includes the DuckDB SQL tests)
databricks bundle validate            # needs `databricks auth login`
```

Configuration for all three tools is in `pyproject.toml`. CI installs only what each job needs:
`requirements-lint.txt` for `lint`, `requirements-test.txt` for `test`.

Notes:

- SQL tests: `tests/sql_harness.py` runs `src/pipeline/crm_pipeline.sql` in DuckDB (it rewrites the few Databricks-only
  constructs and reads JSON Lines fixtures from `tests/fixtures/sql/odoo/`, which mirror the raw volume). Use
  `build_database(fixtures_dir)` in a test; copy the fixtures to a temp folder to build a scenario (see `tests/test_deletes_sql.py`).
  Avoid `--` and `;` inside SQL string literals: the harness splits statements naively.
- `tests/fixtures/` is a small committed slice of the sample data (2 stores, 3 products, 120 days);
  `python tests/fixtures/build_fixtures.py` rebuilds it. Never edit `data/`: it holds deliberately bad rows.
- The generator lives in `src/generate_data_lib.py`; `src/01_generate_data.py` is a thin notebook wrapper.
- sqlfluff excludes a list of style rules (see the comment in `pyproject.toml`); syntax errors still fail the job.

## Branch protection (maintainer, one time)

Branch protection is a repository setting, so it cannot be committed. Turn it on only after the first
green run of the workflow on `main`; otherwise every PR is blocked by a check that never passed.

1. GitHub: Settings, Branches, Add branch protection rule, branch name pattern `main`.
2. Tick "Require status checks to pass before merging" and "Require branches to be up to date before merging".
3. Add the checks `lint`, `test` and `bundle-validate`. The names must match the job names in `ci.yml`.

Or with the CLI (adjust `OWNER/REPO`):

```bash
gh api -X PUT repos/OWNER/REPO/branches/main/protection --input - <<'JSON'
{
  "required_status_checks": {"strict": true, "contexts": ["lint", "test", "bundle-validate"]},
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null
}
JSON
```

Pull requests from forks cannot read repository secrets, so `bundle-validate` reports a skip on them
and GitHub treats a skipped job as passing. Lint and tests still run on forks.

## Workspace token (`bundle-validate`)

`bundle-validate` authenticates to your Databricks workspace from two repository secrets. Nothing is
committed and nothing is deployed: the job only runs `databricks bundle validate`.

1. In the workspace, create a dedicated personal access token (user menu, Settings, Developer,
   Access tokens). Give it a short lifetime (for example 90 days) and a comment such as `github-ci`.
2. In GitHub: Settings, Secrets and variables, Actions, New repository secret:
   - `DATABRICKS_HOST`: the workspace URL, for example `https://dbc-xxxx.cloud.databricks.com`
   - `DATABRICKS_TOKEN`: the token
3. Rotate before expiry: create a new token, update the secret, then revoke the old token.

Caveats:

- Whether Databricks Free Edition lets you create personal access tokens is not confirmed in its
  [documented limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations).
  Check Settings, Developer, Access tokens in your workspace. If the option is missing, `bundle-validate`
  cannot authenticate and needs another method (for example OAuth).
- Tokens carry the full permissions of the user; Free Edition has no fine-grained scopes or service
  principals that we can assume. Treat the token as sensitive and keep its lifetime short.
- An expired token fails the step "Check workspace credentials", not "Validate bundle", so you can tell
  an authentication problem from a bundle definition error.

## Mutation proof: the guards bite

The tests should fail when the thing they guard is broken. Each change below must make `pytest` fail;
revert it afterwards (`git checkout -- src/`).

| Break this | Expect failure in |
| --- | --- |
| `LAGS = [27, 35, 42, 49, 364]` in `src/forecast_lib.py` | `test_forecast_features.py` |
| Drop `np.abs` in `wape` | `test_forecast_metrics.py` |
| Remove the zero-fill line in `build_panel` | `test_forecast_panel.py`, `test_forecast_features.py` |
| Change `int(n * 0.001)` or `SEED` in `src/generate_data_lib.py` | `test_generator.py` |
