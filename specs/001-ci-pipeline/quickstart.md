# Quickstart: validating the CI pipeline

**Feature**: `001-ci-pipeline` | **Plan**: [plan.md](./plan.md) | **Contract**: [contracts/ci-checks.md](./contracts/ci-checks.md) | **Data**: [data-model.md](./data-model.md)

These scenarios show the feature works end to end. Steps 1–3 run locally. Steps 4–8 need the GitHub repository and, for bundle validation, a maintainer.

## Prerequisites

- Python 3.11 and git.
- For steps 4–8: push access to the repository. For steps 6–8: admin rights to set secrets and branch protection, and a Databricks workspace where you can create a personal access token (see research R11 for the Free Edition precondition).

## 1. Local lint is green

```sh
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements-lint.txt -r requirements-test.txt
ruff check .
sqlfluff lint src
```

**Expected**: both commands exit 0 (US2 scenario 1).

## 2. Local tests are green and fast

```sh
python -m pytest -q --durations=5
```

**Expected**: all tests pass, and the total time printed is under 60 s (SC-003). Record the `test_generator` duration in the PR description: this is the measurement research R7 asks for. If the total is over 45 s, apply the R7 fallback (a separate `test-generator` job).

Also confirm `git status` shows no changes under `data/` after the run.

## 3. Tests catch broken rules (SC-006). Mutate, run, revert

Make each change temporarily, run `python -m pytest -q`, confirm the named test fails, then `git checkout src/forecast_lib.py src/01_generate_data.py`.

| Mutation (temporary) | Expected failing test |
| --- | --- |
| In `forecast_lib.py`, add `21` to `LAGS` | 28-day look-back test |
| Change `shifted = g.shift(HORIZON)` to `g.shift(7)` | 28-day look-back test (perturbation) |
| In `wape`, divide by `len(actual)` instead of `actual.sum()` | metrics test |
| In `bias`, swap to `(actual - forecast)` | metrics test (bias sign) |
| In `build_panel`, delete the zero-fill line | panel test (zero-filled history) |
| In `build_panel`, zero-fill all rows (drop the `<= last_sale` condition) | panel test (forecast days empty) |
| In `01_generate_data.py`, change `SEED = 42` to `rng = np.random.default_rng()` (unseeded) | generator test (reproducibility) |
| Change `n * 0.001` to `n * 0.002` | generator test (335 bad rows) |

## 4. A clean PR goes green (US1 scenario 1, SC-001, SC-002)

Open a PR into `main` from a branch in this repository with a no-op change (for example, a README typo).

**Expected**: the checks `lint`, `test` and `bundle-validate` appear without any manual action. `lint` and `test` pass. The whole workflow finishes in under 5 minutes, from the push timestamp to the last check result.

## 5. Lint failures point at file and line (US2 scenarios 2 and 3)

On a scratch branch, push one commit adding `import os` (unused) to `src/forecast_lib.py`, and another adding `src/broken.sql` with `SELEC 1 FROM;`.

**Expected**: `lint` fails, and the log shows `src/forecast_lib.py:<line>:<col>: F401` and a sqlfluff parse error for `src/broken.sql` with its line. Delete the branch afterwards.

## 6. Bundle validation with secrets (US3)

1. Maintainer: create a token for a dedicated non-admin user (90-day lifetime). Add repository secrets `DATABRICKS_HOST` and `DATABRICKS_TOKEN` (Settings → Secrets and variables → Actions).
2. Re-run the step 4 PR. **Expected**: `bundle-validate` passes.
3. On a scratch branch, change `./src/pipeline/retail_pipeline.sql` in `databricks.yml` to a path that doesn't exist. **Expected**: `bundle-validate` fails. Restore it, and it passes again.
4. Temporarily set `DATABRICKS_TOKEN` to an invalid value and re-run. **Expected**: the check fails with the CLI's authentication error. Then delete the secret and re-run. **Expected**: the check fails with "Bundle validation credentials are missing". Restore the real secret.
5. Search the logs of these runs for the token value and the host. **Expected**: only `***` appears. `git grep -n "dapi"` finds nothing in the repository (SC-005).

## 7. Fork PRs can't bypass the gate (edge case, research R12)

Open a PR from a fork, or simulate one by reviewing the trust-gate step's condition in a dry run.

**Expected**: `bundle-validate` **fails** with the "needs repository secrets… push this branch to the repository" message. No secret is read. `lint` and `test` still report on their own.

## 8. Failing checks block merge (US4, SC-004)

1. Maintainer: apply the branch protection rule from [contracts/ci-checks.md](./contracts/ci-checks.md#branch-protection-on-main-applied-by-a-maintainer).
2. Open a PR with a deliberately failing test (for example, `assert False` in a new test).

**Expected**: the merge button is disabled and lists `test` as required and failing. After removing the failing test, with all three checks green and one approval, the PR can be merged. Close the PR without merging.
