# Contract: CI checks and developer commands

## Workflow `.github/workflows/ci.yml`
- Trigger: `pull_request` targeting `main` (opened, synchronize, reopened). Optional `push` to `main` for the first green run.
- Permissions: `contents: read` only.
- Jobs (names are the required status checks):

| Job | Runs | Fails when |
| --- | --- | --- |
| `lint` | `ruff check .` and `sqlfluff lint src pipeline-sql paths` | any violation; output has file:line |
| `test` | `pytest` | any failing test; output has test id |
| `bundle-validate` | `databricks bundle validate -t dev` | invalid config, or workspace unreachable (message distinguishes the two) |

- `bundle-validate` is skipped on fork PRs. It reads `DATABRICKS_HOST` and `DATABRICKS_TOKEN` from the `databricks-validate` environment; it must not use `set -x` or echo them.

## Local commands (documented in README)
- `pip install -r requirements-dev.txt`
- `ruff check .`
- `sqlfluff lint src`
- `pytest`
- `databricks bundle validate` (needs `databricks auth login`)

## Generator module contract
- `python src/01_generate_data.py <out_dir>` keeps working and writes identical files.
- `retail_datagen.generate(seed=42)` is deterministic: two calls return equal frames.
