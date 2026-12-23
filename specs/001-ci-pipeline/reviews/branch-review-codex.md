# Preliminary F1 branch review — Codex — 2026-12-23

verdict: ISSUES

## Summary

The 25-file change on `nsandrin-clean` implements the three checks, but the workspace write contract conflicts with the recorded validation behavior and merge enforcement remains unverified.

This independent assessment covers `514e06c7411f56f7393ce3e8bbf79a5379e05b54...ccb4eb572bff80d9fa29b10d3a8f8a8f79e2189d`. It does not constitute an official implement review. Feature document paths below are relative to `specs/001-ci-pipeline/`.

## Findings

- category: drift
  severity: blocking
  detail: T027–T029. `contracts/ci-checks.md:49` forbids any workspace write. The pinned CLI invoked at `.github/workflows/ci.yml:107–114` attempted `workspace/mkdirs` according to `tasks.md:245`, and `CONTRIBUTING.md:50` instructs maintainers to grant directory creation. The recorded 403 establishes an attempted write. The subsequent pass does not establish whether a directory was created. Reconcile the contract with the permitted side effects before acceptance. Either demonstrate validation without writes or explicitly approve and document the limited directory creation exception.
- category: test-coverage
  severity: warn
  detail: T036. `tests/test_generator.py:49–55` compares two runs of the same checkout. The evidence in `tasks.md` for T036 establishes repeatability and unchanged source, but lacks the requested pre-change output comparison. Compare the baseline and reviewed outputs under identical dependencies or qualify the evidence. The generator source is unchanged, so this is an evidence gap.

## Checks performed

- Inspected the local three-dot diff, task graph, plan, requirements, check contract, fixture rules and acceptance scenarios. Applied the T004 push override. Checked job names, triggers, timeouts, lint failure handling, trust and credential guard ordering, step-scoped secret references, action SHA format and the dev target at `databricks.yml:48`. No explicit credential echo or deploy/run command appeared in the workflow.
- Reconstructed the expected sales CSV in memory from the model and compared the header and all 582 ordered rows with the committed file. Exact match. Inspected the other three CSVs and the forecast and generator assertions.
- `git diff --check 514e06c...ccb4eb5` and `git diff -w --exit-code 514e06c...ccb4eb5 -- src databricks.yml` both exited 0. The sole runtime edit adds a space before the SQL stream argument.
- No pytest, lint, mutation, workflow or workspace runs were performed for this review. The 29 passing tests and mutation results are recorded evidence from T017–T018. No secrets, remote logs or repository settings were accessed.

## Outstanding acceptance work

- **T029** — `tasks.md:243–246` records a Free Edition push run on `ffcbcc2`. Confirm a trusted PR pass, broken-path failure and recovery, invalid and missing credentials in an isolated repository, masking and the fork gate. The scope error does not prove invalid-token handling.
- **T031** — Apply and verify protection on `main` with one approval, all three required checks, up-to-date branches and no bypass including administrators. The last recorded observation in `tasks.md:247` found no required checks.
- **T032** — After T031, prove a failing required test blocks a throwaway PR, verify eligibility after correction and approval, and close without merging.
- **T037** — Verify all three automatic results on a no-op PR into `main` in under five minutes from push. Collect timing, mutation, validation and merge evidence plus the documented scope additions in the PR description.
