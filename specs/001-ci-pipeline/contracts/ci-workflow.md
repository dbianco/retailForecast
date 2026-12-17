# Contract: CI workflow (`.github/workflows/ci.yml`)

## Trigger
- `pull_request` with `branches: [main]`, types opened, synchronize, reopened.
- `push` to `main` (so the baseline stays green, SC-007).

## Jobs (names are the required status checks)

- `lint`: checkout, setup-python 3.11 with pip cache, `pip install ruff sqlfluff` (pinned in `requirements-dev.txt`), `ruff check .`, `sqlfluff lint src`. Fails with file and line output.
- `test`: checkout, setup-python 3.11 with pip cache, install numpy, pandas, scikit-learn, pytest, run `pytest`. Fails naming the failing test.
- `bundle-validate`: checkout, `databricks/setup-cli` (pinned tag), run `databricks current-user me` (auth check, own step), run `databricks bundle validate`. Env `DATABRICKS_HOST` and `DATABRICKS_TOKEN` from secrets on those two steps only. Skipped with a notice on fork PRs.

## Guarantees
- Jobs run in parallel and independently; total under 5 minutes.
- No secret is echoed, written to a file, or passed on the command line.
- Workflow `permissions: contents: read` only.
- No step deploys or runs anything in the workspace.

## Maintainer settings (outside the repo)
- Repository secrets `DATABRICKS_HOST`, `DATABRICKS_TOKEN`.
- Branch protection on `main` requiring `lint`, `test`, `bundle-validate`.
