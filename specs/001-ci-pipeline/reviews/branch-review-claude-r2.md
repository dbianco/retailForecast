# Preliminary branch review, round 2 — claude — 2026-12-23

**This is not an official implement review.** It is an independent, preliminary recheck. It uses `.sdlc-bot/implement-reviewer.md` only as a rubric (drift, correctness, security, test-coverage). It does not replace `implement-review-<reviewer>.md`, it does not change any task markers, and it leaves the first-round reports (`branch-review-claude.md`, `branch-review-codex.md`) unchanged.

preliminary verdict: PASS (warn-only findings; T029, T031, T032 and T037 still open)

## Scope

- Branch: `nsandrin-clean`
- Commit reviewed: `05258be662b68389f4302a59c0322eb1f2b3263a` (`05258be`, HEAD)
- Diff: `git diff 514e06c...05258be`. 27 files, +2238/−1. Since the first round (`ccb4eb5`), the changes are `.github/workflows/ci.yml` (+9/−2), `contracts/ci-checks.md`, `tasks.md` (Branch verification notes), `tests/test_generator.py` (+2/−1) and the two first-round review files.
- Spec inputs read: `tasks.md`, `contracts/ci-checks.md`, `research.md` (token scope), `spec.md` (FR-009, FR-013, US3), plus `CONTRIBUTING.md:50`.

## Summary

The corrections since `ccb4eb5` resolve the one blocking finding from the Codex report and three of the five warnings from my first report. The contract now documents the `workspace/mkdirs` side effect instead of forbidding all workspace writes. The trust gate also checks the PR author type. The sqlfluff step no longer runs after a failed install. The `data/` snapshot now compares content hashes. I independently reproduced the T036 baseline comparison, and all 26 CSV digests match. Two warnings remain open and I add two new ones. All four are warn-only. The remaining work is GitHub-side and maintainer evidence (T029, T031, T032, T037).

## Recheck of first-round findings

| First-round finding | Status at `05258be` | Evidence |
| --- | --- | --- |
| Codex, drift, **blocking**: contract forbids workspace writes but the CLI calls `workspace/mkdirs` (T027–T029) | **Resolved** | `contracts/ci-checks.md:49` now reads "`bundle deploy`, `bundle run`, or execution of jobs or pipelines". `ci-checks.md:50` adds a "Validation side effect" row that names `POST /api/2.0/workspace/mkdirs`, says it needs directory-create permission, and says a pass does not prove a directory was created. This matches `research.md:88` and `CONTRIBUTING.md:50`. `spec.md` makes no claim that the workspace is never written. The workflow still runs only `databricks bundle validate --target dev` (`ci.yml:114`). |
| Codex, test-coverage, warn: T036 lacks a pre-change output comparison | **Resolved** | `tasks.md:245` records a 514e06c vs ccb4eb5 comparison. I re-ran it myself against `05258be` (see Checks). All 26 paths and SHA-256 digests match. |
| Claude, security, warn: `push` on `nsandrin-clean` is trusted for `bundle-validate` | **Open (accepted)** | `ci.yml:16` is unchanged. `tasks.md:243` now states that the direct push trigger is intentional for this exercise. It should still be removed, or kept on purpose, when F1 merges. With an open PR into `main`, the branch will run CI twice. |
| Claude, correctness, warn: trust gate uses only `github.actor` | **Resolved** | `ci.yml:85,92-94` adds `PR_AUTHOR_TYPE: ${{ github.event.pull_request.user.type }}`, which is untrusted when it equals `Bot`. It reaches the script through `env`. Contract Step 1 (`ci-checks.md:45`) now says "the actor or PR author is a bot". |
| Claude, correctness, warn: sqlfluff runs after a failed `pip install` | **Resolved** | `ci.yml:42-48`: the install step has `id: install_lint`, and the sqlfluff step has `if: ${{ !cancelled() && steps.install_lint.outcome == 'success' }}`. If ruff fails, sqlfluff still runs, so T021's intent is kept. |
| Claude, test-coverage, warn: `data/` snapshot uses size and mtime only | **Resolved** | `tests/test_generator.py:17-22` now snapshots `(st_mtime_ns, sha256(bytes))`. That detects content changes whatever the size and mtime resolution are. `data/` is tracked (34 files, about 14 MB), so hashing it twice adds about a second locally (setup 7.39 s against a 1-minute step budget). |
| Claude, drift, warn: CI evidence was for `ffcbcc2`, not HEAD | **Superseded** | `tasks.md:243` cites run 51325364561 on `ccb4eb5`. See new finding 1: HEAD has moved again. |

## Findings

- category: drift
  severity: warn
  detail: The newest recorded Actions run (`tasks.md:243`, run 51325364561) is on `ccb4eb5`. `git diff ccb4eb5 05258be` changes `.github/workflows/ci.yml` (trust gate and lint step) and `tests/test_generator.py`. So no recorded run covers the reviewed workflow. Locally, lint and tests pass at `05258be`. The new `PR_AUTHOR_TYPE` and `install_lint` logic has not been seen running on GitHub. The T037 PR run will close this gap.

- category: drift
  severity: warn
  detail: The T025 task text (`tasks.md:135`) still describes the gate as `github.event_name == 'pull_request'` and (fork or `github.actor` ends with `[bot]`). The code (`ci.yml:89-95`) and the contract (`ci-checks.md:45`) now also treat `pull_request.user.type == 'Bot'` as untrusted. The `[bot]` actor check applies to every event, which is what the last sentence of T025 already says. The code is a stricter superset of the task. Only the task wording lags, and the contract is authoritative.

- category: security
  severity: warn
  detail: Carried over: `ci.yml:16` (`push: branches: [main, nsandrin-clean]`) gives any push to the feature branch access to `DATABRICKS_HOST`/`DATABRICKS_TOKEN` in `bundle-validate`. This is documented as intentional (T004, `ci-checks.md:13`, `tasks.md:243`), and only users with write access can push. Decide whether to keep `nsandrin-clean` in the trigger before merging.

- category: correctness
  severity: warn
  detail: Carried over, narrowed: for Dependabot-triggered `pull_request` runs, GitHub withholds Actions secrets. The new `PR_AUTHOR_TYPE == Bot` and `[bot]` actor checks now fail these at the trust gate with the fork/bot message. That fixes the wrong-message case from round 1. One case remains: a human `workflow_dispatch` or `push` on a bot-created branch is treated as trusted. That is intended (write access). It is not exercised by any recorded run (T029, quickstart §7).

## Checks actually performed

All checks were local and read-only. Nothing was committed, pushed, or changed remotely. No GitHub, Actions log or Databricks endpoint was queried, and no secrets were read.

- `git rev-parse HEAD` → `05258be662b68389f4302a59c0322eb1f2b3263a`. `git status --short` (before and after all runs) → only untracked `.claude/` and `.specify/`.
- Read `git diff --stat 514e06c...05258be` and the full `git diff ccb4eb5 05258be` outside `reviews/`. Read `ci.yml` and `contracts/ci-checks.md` in full, and `tests/test_generator.py:1-80`.
- `grep` for workspace-write and `mkdirs` wording across the spec docs, `CONTRIBUTING.md` and `README.md`. The only mentions are `research.md:88`, `CONTRIBUTING.md:50`, `ci-checks.md:50` and the `tasks.md:249` evidence line, and they are consistent. No leftover "no workspace write" claim remains.
- `../work/ci311/Scripts/python.exe` (Python 3.11.18) `-m pytest -q --durations=5 -p no:cacheprovider` → `29 passed in 8.19s`. The slowest item is the generator setup at 7.39 s (within the 1-minute step budget, SC-003).
- `ruff check --no-cache .` → `All checks passed!` (exit 0). `sqlfluff lint src` → `All Finished!` (exit 0).
- **T036 baseline reproduced independently**:
  - `git show 514e06c:src/01_generate_data.py` and `git show 05258be:src/01_generate_data.py` are byte-identical (`cmp`).
  - I ran each copy with `python -I` into separate output folders in a temporary directory outside the repo, then `sha256sum` over every `*.csv`.
  - 26 files, 23 of them `sales_*`, and the two digest lists are identical. The temp directory was deleted afterwards.
- `tests/fixtures/sales.csv` → 583 lines (582 rows plus the header, T010). I did not reconstruct the rows this round. Codex's round-1 reconstruction found an exact match, and the fixture is unchanged since `ccb4eb5`.
- **Not performed:** the quickstart §3/§5 mutation and lint demos (I relied on the recorded T018/T023 evidence), any view of Actions runs 51323679743 or 51325364561, any branch-protection query, and any Databricks call.

## Outstanding tasks (unchecked `[ ]` in tasks.md)

- **T029** (`tasks.md:141`, maintainer, partial): validation passed on Free Edition with secrets on push runs (`ffcbcc2` after the token-scope fix, and `ccb4eb5`). Still open on a trusted PR: pass, broken-path fail and recovery, invalid-token fail, missing-secret fail, log masking, and the fork/bot gate (quickstart §6 steps 2–5 and §7). The 403 scope failure does not count as invalid-token evidence.
- **T031** (`tasks.md:156`, maintainer, admin rights): branch protection on `main` (1 approval; `lint`, `test`, `bundle-validate` required; strict; admins included) has not been applied. The last observation (`tasks.md:251`) found no required checks.
- **T032** (`tasks.md:157`): after T031, a throwaway PR with a failing test must show the merge blocked, with `test` required and failing, and then be closed unmerged (SC-004).
- **T037** (`tasks.md:171`): a no-op PR into `main` must show all three checks automatically, finishing in under 5 minutes (SC-001, SC-002). This run will also give the first GitHub evidence for the `05258be` workflow changes. It also covers the PR-description roll-up (T017, T018, T029, T032) and the list of intentional additions (`CONTRIBUTING.md`, the `README.md` pointer, the whitespace-only SQL fix).

## Checklist (rubric, preliminary)

- Tasks completed match tasks.md ticks: PASS (every `[X]` task has matching code or evidence; T025 wording lags the stricter code; T029/T031/T032/T037 are correctly `[ ]`)
- Contracts honoured (CLI, events, data): PASS (corrected `bundle-validate` contract matches `ci.yml`; mkdirs side effect documented)
- No secret leakage in code or logs: PASS for code (logs not inspected)
- Blocking tasks have corresponding tests: PASS
