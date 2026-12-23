# Preliminary F1 branch review — Codex, round 2 — 2026-12-23

verdict: PASS

## Summary

The 27-file change on `nsandrin-clean` resolves the previous blocker and the generator evidence gap. This preliminary verdict covers `514e06c...05258be662b68389f4302a59c0322eb1f2b3263a` only. It is not an official implement review or confirmation of merge enforcement.

## Findings

- category: test-coverage
  severity: warn
  detail: T021, T025, T029, T037. The latest pass cited in `tasks.md:243` (run 51325364561) covers `ccb4eb5`. The new SQLFluff condition, bot-author gate and generator snapshot all changed afterward. Capture results on the revised workflow, including a human update to a bot-authored PR and SQL lint after a Ruff failure.
- category: security
  severity: warn
  detail: T004. The intentional push trigger at `.github/workflows/ci.yml:12–23` still allows human pushes to `nsandrin-clean` to reach credentialed validation independently of PR checks. An open PR can trigger both runs because their concurrency keys differ. Reassess this branch-specific trigger after the exercise.

## Recheck of both first reports

- **T027–T029 resolved contract conflict.** `contracts/ci-checks.md:49–50` now permits CLI 1.32.0 to ensure the dev files directory exists via `workspace/mkdirs`. This agrees with `CONTRIBUTING.md:50` and the recorded 403 in `tasks.md:249`. The later pass does not establish whether a directory was created. The workflow invokes only validation against dev.
- **T036 resolved evidence gap.** `tasks.md:245` records matching paths and SHA-256 digests for all 26 generated CSVs, including 23 monthly files, under Python 3.11.18 at baseline and `ccb4eb5`. I verified the generator has the same Git blob at both revisions and `05258be`. The same-checkout repeatability test remains a separate check.
- **T021 and T025 corrected.** `.github/workflows/ci.yml:42–49,82–102` requires successful installation and no cancellation for SQLFluff, allowing it to run after Ruff fails. The trust gate checks PR author type independently of actor suffix and fork origin before the credential guard.
- **T015 corrected.** `tests/test_generator.py:17–22,29–40` snapshots modification time and content digest. A same-size content change with unchanged timestamp now changes the snapshot.

## Checks performed

- Compared the requested local diff and the changes since `ccb4eb5` with both preliminary reports, task markers, requirements, check contract and fixture rules. Inspected job names, permissions, timeouts, action pins, checkout settings, step-scoped secret references, test assertions and protection instructions. No explicit credential logging or deploy/run command found.
- Reconstructed the sales fixture in memory from the data model. The header and all 582 ordered rows matched the committed CSV. Inspected the other three fixtures.
- Both `git diff --check 514e06c...05258be` and `git diff -w --exit-code 514e06c...05258be -- src databricks.yml` returned 0. The runtime diff against `caf26d8` was empty.
- I did not rerun pytest, lint, mutations or CSV generation. CI results and output hashes are recorded evidence. I did not access secrets, logs, remote settings or Databricks.

## Outstanding acceptance work

- **T029** remains partial. Record a trusted PR pass, broken-path failure and recovery, isolated invalid-token and missing-secret failures, log masking and fork/bot rejection. The recorded Free Edition scope failure does not test an invalid token.
- **T031** requires applying and verifying protection on `main` with one approval, all three required checks, an up-to-date branch and no administrator bypass. The last observation in `tasks.md:251` found no required checks.
- **T032** depends on T031. Demonstrate a required failing test blocks a throwaway PR, verify eligibility after correction and approval, then close without merging.
- **T037** requires automatic results for all three checks on a no-op PR to `main` in under five minutes from push. Include timing and T017, T018, T029 and T032 evidence in the PR description alongside the contributing guide, README pointer and SQL whitespace fix.
