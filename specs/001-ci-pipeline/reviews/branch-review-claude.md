# Preliminary branch review — claude — 2026-12-23

**This is not an official implement review.** It is an independent, preliminary review. It uses `.sdlc-bot/implement-reviewer.md` only as a rubric (drift, correctness, security, test-coverage). It does not replace `implement-review-<reviewer>.md` and it does not change any task markers.

preliminary verdict: PASS (warn-only findings; four tasks still open, see below)

## Scope

- Branch: `nsandrin-clean`
- Commit reviewed: `ccb4eb572bff80d9fa29b10d3a8f8a8f79e2189d` (`ccb4eb5`, HEAD)
- Diff: `git diff 514e06c...ccb4eb5`. 25 files, +2113/−1. Outside `specs/`, the changed files are `.github/workflows/ci.yml`, `CONTRIBUTING.md`, `README.md`, `pyproject.toml`, `requirements-lint.txt`, `requirements-test.txt`, `src/pipeline/retail_pipeline.sql` (one whitespace change), `tests/conftest.py`, `tests/fixtures/*.csv`, `tests/test_forecast.py` and `tests/test_generator.py`.
- Spec inputs read: `specs/001-ci-pipeline/tasks.md`, `plan.md`, `contracts/ci-checks.md`, and the FR/SC list in `spec.md`.

## Summary

The branch implements the three checks (`lint`, `test`, `bundle-validate`) the way `contracts/ci-checks.md` describes them. The tests assert the hand-computed values from `data-model.md`, and they pass locally. I found no blocking drift, correctness or security problem. What remains is maintainer and GitHub-side evidence: T029 (partial), T031, T032 and T037.

## Findings

- category: security
  severity: warn
  detail: `.github/workflows/ci.yml:15-16` runs the workflow on `push` to `nsandrin-clean`, and the trust gate (`ci.yml:85-97`) treats every non-bot `push` as trusted. So any push to that feature branch runs `bundle-validate` with `DATABRICKS_HOST`/`DATABRICKS_TOKEN`. This matches the documented coordinator override (T004, contract "Workflow" row), and only users with write access can push. Still, a feature-branch name hard-coded in the trigger should be removed, or deliberately kept, once F1 merges. It also makes a branch that has an open PR into `main` run CI twice (once for the push and once for the PR, in separate concurrency groups).

- category: correctness
  severity: warn
  detail: The trust gate in `ci.yml:84,90` tests `github.actor`, which is whoever triggered the event, not the PR author. Two cases follow. If a human pushes to a bot-opened PR branch, the gate passes. GitHub then withholds secrets for Dependabot-triggered runs, so the job fails at the credential guard (`ci.yml:103-105`) with the "credentials are missing" message rather than the fork/bot message. Neither case lets the check pass without secrets, so FR-010 holds. Only the explanation can be the wrong one. If the contract's intent is "bot PRs", `github.event.pull_request.user.login` would match it more closely (T025).

- category: correctness
  severity: warn
  detail: In `ci.yml:45-48`, `if: ${{ !cancelled() }}` on the sqlfluff step also runs it when `pip install -r requirements-lint.txt` (`ci.yml:42`) failed. That adds a second `sqlfluff: command not found` error. The job still fails correctly. This is cosmetic noise in the log (T021).

- category: test-coverage
  severity: warn
  detail: `tests/test_generator.py:12-24,72-74` detects writes to `data/` by comparing file size and `st_mtime_ns` before and after. When `data/` does not exist it uses `{}` on both sides. That catches new or modified files. It would miss a file that is rewritten with the same size inside the filesystem's mtime resolution, which is unlikely on CI. Acceptable for T015. `git status --porcelain data/` (the alternative T015 allows) would be stricter for tracked files.

- category: drift
  severity: warn
  detail: The "Branch verification" section in `tasks.md:241-247` cites Actions run 51323679743 on `ffcbcc2`, not on `ccb4eb5`. `git diff --stat ffcbcc2 ccb4eb5` touches only `CONTRIBUTING.md` and `specs/` files, and `ci.yml`, `src/` and `tests/` are unchanged. So that evidence still applies to the reviewed code. It is still not a run on the HEAD commit.

## Checks actually performed

All checks were local and read-only. Nothing was committed or pushed, and no remote state was changed or queried.

- `git rev-parse HEAD` returned `ccb4eb5…`. `git status --short` showed only untracked `.claude/` and `.specify/`.
- Read `git diff --stat 514e06c...ccb4eb5` and the full `src/` and `README.md` hunks. The only `src/` change is `FROM STREAM(bronze_sales);` → `FROM STREAM (bronze_sales);`. `git diff --stat caf26d8 ccb4eb5 -- src databricks.yml` is empty (FR-013, T036).
- Read in full: `ci.yml`, `pyproject.toml`, both requirements files, `tests/conftest.py`, `tests/test_forecast.py`, `tests/test_generator.py`, the stores, products and promotions fixtures, and the `sales.csv` header plus line count. `sales.csv` has 583 lines, which is 582 data rows plus the header and matches T010.
- `../work/ci311/Scripts/python.exe -m pytest -q --durations=5 -p no:cacheprovider` → `29 passed in 4.66s`. The slowest item is the generator setup at 4.17 s (T017 and SC-003 budget OK).
- `ruff check --no-cache .` → `All checks passed!` (exit 0). `sqlfluff lint src` → `All Finished!` (exit 0) (T022).
- `git status --porcelain` after the runs is unchanged, so nothing was written to `data/` or the tree.
- Contract cross-check of `ci.yml`:
  - triggers, `permissions: contents: read`, concurrency group and job names `lint`/`test`/`bundle-validate` match;
  - timeouts are 5 min per job and 1 min on the pytest step;
  - actions are pinned by SHA with `# vX.Y.Z` comments;
  - `persist-credentials: false` is set on all checkouts;
  - `bundle-validate` has no job-level `if`;
  - the trust-gate message and the credential-guard message match the contract text exactly;
  - event values reach the trust-gate script through step `env`;
  - secrets appear only in step `env` (`ci.yml:100-101,112-113`);
  - the job runs only `databricks bundle validate --target dev`, with no deploy or run.
- `databricks.yml:47-50` defines a `dev` target (T027).
- `git grep -n dapi ccb4eb5` matches only the two `tasks.md` T035 lines. `git grep -nE "pull_request_target|set -x" ccb4eb5 -- .github` matches nothing (T035, SC-005).
- `CONTRIBUTING.md` has the four sections T006 requires. Its `gh api` protection payload sets `contexts: [lint, test, bundle-validate]`, `strict: true`, `enforce_admins: true` and 1 approval, matching the contract (T030).
- The test assertions match the tasks:
  - grid of 888 rows, 720 history rows, 138 zeros, 168 NaN forecast rows, and the deliberate gaps (T012);
  - `HORIZON == 28`, `min(LAGS) >= 28`, `lag_28` 92/120, and a 3-day perturbation (T013);
  - 5 WAPE/bias cases, with `pytest.warns(RuntimeWarning)` on the zero-actuals rows and a sign assertion (T014);
  - 26 byte-identical files, 12/40/192 rows, per-month row counts, 335,520 rows in total, 167 + 168 = 335 bad rows with no overlap, and a `data/` snapshot (T015).
- **Not performed by me:** the quickstart §3 mutation runs (T018) and the §5 lint-failure demo (T023), for which I relied on the recorded evidence in `tasks.md`; no GitHub Actions run was viewed or triggered; no Databricks access; no secrets read.

## Outstanding tasks (unchecked in tasks.md)

- **T029** (maintainer, partial): run 51323679743 showed bundle validation passing on Free Edition after a token-scope fix (the first attempt got a 403 on `workspace/mkdirs`). Still open: broken-path fail, invalid-token fail, missing-secret fail, confirmation that logs are masked, and the fork/bot gate on a real PR (quickstart §6 steps 2–5 and §7).
- **T031** (maintainer, admin rights): branch protection on `main` is not applied. According to `tasks.md:247`, the repository reported no required checks on `main` at verification time.
- **T032**: no throwaway failing PR yet to prove the merge is blocked (SC-004). It depends on T031.
- **T037**: no no-op PR into `main` yet to show all three checks appear automatically and finish in under 5 minutes (SC-001, SC-002). The PR-description evidence roll-up (T017, T018, T029, T032) and the list of intentional additions (`CONTRIBUTING.md`, the `README.md` pointer, the whitespace SQL fix) are also still to do.

## Checklist (rubric, preliminary)

- Tasks completed match tasks.md ticks: PASS (every `[X]` task has matching code or recorded evidence; T029/T031/T032/T037 are correctly left `[ ]`)
- Contracts honoured (CLI, events, data): PASS (see the warns on the push trigger and the actor-based bot detection)
- No secret leakage in code or logs: PASS for code (logs not inspected)
- Blocking tasks have corresponding tests: PASS
