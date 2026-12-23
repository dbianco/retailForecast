# Review — plan — 2026-12-23

verdict: PASS

## Summary
The plan and its Phase 1 artifacts cover every F1 scope item, acceptance criterion, touch constraint and security note, resolve all four specify-review warnings with concrete decisions, and leave only warn-level inconsistencies for the tasks stage.

## Findings
- category: coherence
  severity: warn
  detail: The plan changes how fork and bot PRs are handled compared with the spec. Spec Edge Cases says bundle validation "is skipped with a visible note", and Assumptions says "fork and bot pull requests skip it visibly". plan.md Summary and research R12 say instead that `bundle-validate` "always runs and fails with an explanation for fork and bot PRs". The plan's choice is the right one for FR-012, since GitHub counts a skipped required check as passing. But the spec text now contradicts the design. Update the spec's Edge Cases and Assumptions wording, or note the override in tasks.md, so the implementer and the PR reviewer don't treat the failure as a defect.
- category: coherence
  severity: warn
  detail: research R1 and contracts/ci-checks.md add a `workflow_dispatch` trigger "for manual re-runs". The R12 trust gate tests `github.event.pull_request.head.repo.full_name == github.repository`, and that field is empty on `workflow_dispatch`. So every manual run fails `bundle-validate` at the trust gate, and its results aren't attached to a PR check. The tasks stage should either make the trust gate treat `workflow_dispatch` as trusted (only users with write access can trigger it) or drop `workflow_dispatch` and use "Re-run jobs" on the PR run instead.
- category: gaps
  severity: warn
  detail: docs/plan.md requires: "Before starting F1 (workspace token) ... confirm in the PRD that the feature is available there. If not, state that it needs a full workspace." Research R11 concludes PATs are "expected to work" because the Free Edition limitations page does not list them as unavailable. That is an inference, not a confirmation, and R11 leaves it as a "Precondition, not verifiable from a branch". This doesn't block tasks, since the workflow is the same either way. tasks.md should still include an explicit maintainer task to generate the PAT on Free Edition and record the outcome, as quickstart step 6.1 and the R11 PR-description note describe.
- category: coherence
  severity: warn
  detail: plan.md's Source Code tree adds `CONTRIBUTING.md` (NEW) and edits `README.md`. F1's "Touches" lists only "New `tests/`, `.github/workflows/ci.yml`, `pyproject.toml`". These are documentation, so they are consistent with FR-013 (no runtime change), FR-014 (documented local setup) and SDLC step 7. It's still worth listing them in the PR description as intentional additions beyond "Touches". The same applies to the already-committed whitespace fix in `src/pipeline/retail_pipeline.sql`. The plan states it is whitespace only, and tasks should verify that.
- category: gaps
  severity: warn
  detail: research R7 estimates the generator test at "about 3–6 s per run", but that number hasn't been measured. The fallback is defined: a separate required `test-generator` job if the total exceeds 45 s. Adopting it would add a fourth required check, which contracts/ci-checks.md ("Branch protection ... `lint`, `test`, `bundle-validate`") and the data-model Check `name` enum don't list. If the fallback is triggered, tasks should update the contract, CONTRIBUTING and the branch protection rule together, as the contract's "renaming a job is a breaking change" note requires.

## Checklist
- Coverage of F1 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
