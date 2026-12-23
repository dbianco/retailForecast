# Contract: CI checks and local commands

**Feature**: `001-ci-pipeline` | **Plan**: [../plan.md](../plan.md)

This feature's external interface is the set of named checks it publishes on pull requests, plus the commands a developer runs locally. Branch protection depends on the check names, so renaming a job is a breaking change. Update the rule in `CONTRIBUTING.md` and in the repository settings in the same PR.

## Workflow

| Item | Contract |
| --- | --- |
| File | `.github/workflows/ci.yml` |
| Triggers | `pull_request` with `branches: [main]` and `types: [opened, synchronize, reopened]`; `push` to `main` and `nsandrin-clean` (lint and test on direct pushes; trusted for `bundle-validate`); `workflow_dispatch` (trusted, write access only) |
| Permissions | `contents: read` (workflow level); no job asks for more |
| Concurrency | `group: ci-${{ github.event.pull_request.number \|\| github.ref }}`, `cancel-in-progress: true` |
| Runner | `ubuntu-latest`, Python `3.11` |
| Third-party actions | Pinned by full commit SHA with a `# vX.Y.Z` comment |

## Check `lint`

| Item | Contract |
| --- | --- |
| Commands | `ruff check .` then `sqlfluff lint src` (both run; the job fails if either fails) |
| Config source | `pyproject.toml` `[tool.ruff]`, `[tool.ruff.lint]`, `[tool.sqlfluff.*]` |
| Passes when | No ruff findings in the selected rules (`E4, E7, E9, F`, minus the documented per-file ignores) and no sqlfluff parse errors or `LT01`/`LT02` findings in `src/**/*.sql` (Databricks dialect) |
| Failure output | `path:line:col: CODE message` (ruff) and `L: line \| P: pos \| CODE \| message` under the file name (sqlfluff) |
| Timeout | 5 min |

## Check `test`

| Item | Contract |
| --- | --- |
| Command | `python -m pytest -q --durations=5` |
| Config source | `pyproject.toml` `[tool.pytest.ini_options]` (`pythonpath = ["src"]`, `testpaths = ["tests"]`) |
| Test files | `tests/test_forecast.py` (uses `tests/fixtures/*.csv` through `tests/conftest.py`); `tests/test_generator.py` (runs `src/01_generate_data.py` in `tmp_path`) |
| Passes when | All tests pass |
| Failure output | pytest's short summary naming each failing test (`FAILED tests/…::test_name - …`) |
| Timeouts | Job 5 min; pytest step 1 min (SC-003, enforced) |
| Side effects | None outside `tmp_path`; `data/` is never written |

## Check `bundle-validate`

| Item | Contract |
| --- | --- |
| Always runs | Yes, no job-level `if`. A skipped required check would count as passing |
| Step 1: trust gate | If `pull_request.head.repo.full_name != github.repository` or the actor or PR author is a bot, write `::error::` plus a step summary: *"Bundle validation needs repository secrets, which are not available to pull requests from forks or bots. A maintainer must push this branch to the repository and open the PR from there."* Exit 1 |
| Step 2: credential guard | If `DATABRICKS_HOST` or `DATABRICKS_TOKEN` is empty: `::error::Bundle validation credentials are missing: set repository secrets DATABRICKS_HOST and DATABRICKS_TOKEN`. Exit 1 |
| Step 3: validate | `databricks bundle validate --target dev` with the CLI pinned to a fixed version. A non-zero exit fails the check; a rejected token appears as the CLI's authentication error |
| Secrets | `secrets.DATABRICKS_HOST`, `secrets.DATABRICKS_TOKEN`, passed as step `env` only. `actions/checkout` uses `persist-credentials: false`. No `set -x` |
| Never does | `bundle deploy`, `bundle run`, or execution of jobs or pipelines |
| Validation side effect | CLI 1.32.0 may call POST /api/2.0/workspace/mkdirs to ensure the dev bundle files directory exists. This requires permission to create that directory. A successful check does not prove a new directory was created. |
| Timeout | 5 min |

## Branch protection on `main` (applied by a maintainer)

- Require a pull request before merging, with at least 1 approval.
- Require status checks to pass: `lint`, `test`, `bundle-validate`.
- Require branches to be up to date before merging.
- Do not allow bypassing the settings (include administrators).

## Local commands (FR-014)

```sh
python3.11 -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-lint.txt -r requirements-test.txt
ruff check .
sqlfluff lint src
python -m pytest -q
# optional, needs your own workspace login:
databricks bundle validate --target dev
```

Exit code 0 means the corresponding CI check would pass on the same commit.
