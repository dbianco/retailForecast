# Contributing

Every pull request to `main` runs independent checks in GitHub Actions
(`.github/workflows/ci.yml`): `lint`, `test`, `odoo`, `adapter` and `bundle-validate`.

`adapter` runs the point-of-sale adapter's JVM unit tests (`./gradlew :pos-adapter:test`, no broker or credentials),
including the check that `contracts/events/` stays backward compatible with the base commit; see
[the adapter README](adapters/pos-adapter/README.md) to run that comparison locally. Making `adapter` a required check is
a repository setting (below).

## Local checks

Run the same checks before you push (Python 3.11 matches CI; 3.9+ works locally):

```bash
pip install -r requirements-dev.txt   # pytest, ruff, sqlfluff, numpy, pandas, scikit-learn
ruff check .                          # Python lint
sqlfluff lint src                     # SQL lint (Databricks dialect)
pytest                                # tests, about 10 seconds (includes the DuckDB SQL tests)
databricks bundle validate            # needs `databricks auth login`
(cd stream && databricks bundle validate --var stream_service_principal=00000000-0000-0000-0000-000000000000)
(cd serving && databricks bundle validate --var publisher_service_principal=00000000-0000-0000-0000-000000000000 \
  --var scoring_service_principal=00000000-0000-0000-0000-000000000000)
```

There are three bundles: the daily demo (`databricks.yml`), the stream ingest (`stream/databricks.yml`, F12) and the
forecast serving jobs (`serving/databricks.yml`, F14). `bundle-validate` checks all three; the all-zero principals are
placeholders for validation and are never deployed.

The stream ingest's decoder, settings, lag and SQL tests (`tests/test_stream_*.py`) run with the rest; CI installs no
Spark. Its integration test (Spark, Docker Kafka and Schema Registry) is skipped unless `STREAM_IT=1`; run it by hand
after changing `src/stream_*.py` or `src/01b_stream_ingest.py`:

```bash
pip install -r requirements-stream.txt -r requirements-test.txt   # and a JDK 17, 21 or 25.0.3+ in JAVA_HOME
docker compose -f docker-compose.kafka.yml up -d --wait
make f12-it
```

The observability tests (`tests/observability/`, F13) run with the rest and need no broker, Docker or Spark; the adapter's
metrics endpoint is tested by `./gradlew :pos-adapter:test`. CI does not run the alert rule tests: run them after changing
`observability/local/prometheus/`, with `observability/local/.env` present:

```bash
docker compose -f observability/local/compose.yml run --rm --no-deps --entrypoint promtool prometheus test rules /etc/prometheus/rules_test.yml
```

The F13b tests are in the same folder and need nothing either. To check the Datadog Agent's configuration by hand,
with Docker and no account (nothing can leave the machine): `make f13b-agent-drill`.

`bundle-validate` also validates the dashboard resource (`src/dashboards/retail_sales_demand.lvdash.json`), and
`tests/test_dashboard_definition.py` runs in the `test` job: it checks the file and that its datasets match
`src/03_dashboard_queries.sql`.

The forecast review app's schema, lock and view tests (`tests/forecast_review/`) need a throwaway Postgres; without
`REVIEW_TEST_DSN` they are skipped. They drop the schema `forecast_review`, so never point them at a database you care about.
CI runs them against a `postgres:17` service container.

```bash
docker run -d --rm -p 55432:5432 -e POSTGRES_PASSWORD=test postgres:17
export REVIEW_TEST_DSN=postgresql://postgres:test@localhost:55432/postgres
pytest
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
- `data/inventory/` is the committed daily inventory sample (F6), written by the same generator; regenerate it with
  `python src/01_generate_data.py ./data` and `git status data/sales` must stay clean (sales are byte-identical for seed 42).
- The generator lives in `src/generate_data_lib.py`; `src/01_generate_data.py` is a thin notebook wrapper.
- sqlfluff excludes a list of style rules (see the comment in `pyproject.toml`); syntax errors still fail the job.

## Branch protection (maintainer, one time)

Branch protection is a repository setting, so it cannot be committed. Turn it on only after the first
green run of the workflow on `main`; otherwise every PR is blocked by a check that never passed.

1. GitHub: Settings, Branches, Add branch protection rule, branch name pattern `main`.
2. Tick "Require status checks to pass before merging" and "Require branches to be up to date before merging".
3. Add the checks `lint`, `test`, `adapter` and `bundle-validate`. The names must match the job names in `ci.yml`.

Or with the CLI (adjust `OWNER/REPO`):

```bash
gh api -X PUT repos/OWNER/REPO/branches/main/protection --input - <<'JSON'
{
  "required_status_checks": {"strict": true, "contexts": ["lint", "test", "adapter", "bundle-validate"]},
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null
}
JSON
```

Pull requests from forks cannot read repository secrets, so `bundle-validate` reports a skip on them
and GitHub treats a skipped job as passing. Lint and tests still run on forks.

## Workspace token (`bundle-validate`)

`bundle-validate` authenticates to your Databricks workspace from two secrets of the GitHub Environment
`databricks-validate`. Nothing is committed and nothing is deployed: the job only runs
`databricks bundle validate`.

Why an environment: a repository secret can be read by any workflow run in the repo, including one
from a same-repo pull request branch that edits `ci.yml` to print it. An environment secret is only
released to a job that targets the environment, and the environment's protection rules decide whether
the job may start.

Setup (maintainer, GitHub settings only, nothing here can be committed):

1. Settings, Environments, New environment, name it exactly `databricks-validate`.
2. Protection rules: tick "Required reviewers" and add yourself (each run of `bundle-validate` then waits
   for an approval, so check the workflow file changes in the PR before approving), and under
   "Deployment branches and tags" select "Selected branches and tags" and allow `main` only if you
   prefer that PRs never get the token (the job then fails on PRs; keep reviewers instead if you want it
   to validate PR code).
3. Add the two secrets below as *environment* secrets, and delete any repository-level secrets with the
   same names (a repository secret would still be readable by every workflow).

1. In the workspace, create a dedicated personal access token (user menu, Settings, Developer,
   Access tokens). Give it a short lifetime (for example 90 days) and a comment such as `github-ci`.
2. In the environment, Environment secrets, Add secret:
   - `DATABRICKS_HOST`: the workspace URL, for example `https://dbc-xxxx.cloud.databricks.com`
   - `DATABRICKS_TOKEN`: the token
3. Rotate before expiry: create a new token, update the secret, then revoke the old token.

Least privilege: use a token of a user (or service principal, where the plan has them) that can only
read what `bundle validate` needs; it never deploys or runs anything.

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
