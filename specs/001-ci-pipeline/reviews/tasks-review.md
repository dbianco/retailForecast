# Review — tasks — 2026-12-23

verdict: PASS

## Summary
tasks.md covers every F1 scope item, acceptance criterion, touch constraint and security note. It follows the plan, research, data model and contract, and resolves two of the five plan-review warnings (`workflow_dispatch` vs trust gate in T025, the Free Edition PAT check in T029). The other warnings below are non-blocking.

## Findings
- category: coherence
  severity: warn
  detail: The spec still contradicts the fork/bot design. Spec Edge Cases says bundle validation "is skipped with a visible note", and Assumptions says "fork and bot pull requests skip it visibly". tasks.md Phase 5 Goal ("fails with a clear message on fork/bot PRs ... never skipped") and T025 (`exit 1`) follow plan/research R12 instead. That is the right choice for FR-012, but plan-review warning 1 asked to update the spec wording or note the override in tasks.md, and neither happened. Add a task to fix spec.md Edge Cases and Assumptions, or add a line in Notes, so the PR reviewer doesn't read the failure as a defect.
- category: gaps
  severity: warn
  detail: The T017 fallback ("add a `test-generator` job in `.github/workflows/ci.yml`") creates a fourth required check. No task updates what depends on that list: contracts/ci-checks.md "Branch protection ... `lint`, `test`, `bundle-validate`", the data-model §3 `Check.name` enum, the T030 CONTRIBUTING text, the T031 protection rule, and T037 ("all three checks appear"). The contract says "renaming a job is a breaking change". Plan-review warning 5 asked tasks to handle this. Extend T017 so that, if the fallback is used, it also updates the contract, data-model, CONTRIBUTING (T030) and the protection rule (T031).
- category: coverage
  severity: warn
  detail: FR-005 requires verifying "the data generator's row count per output file". T015 checks the number of files (26 CSVs, 23 monthly sales files) and the total ("335,520 sales rows"), but not the row count of each `sales/sales_YYYY_MM.csv`. A change that moves rows between months would pass. data-model §2 also gives only the total. It would be enough to assert days-in-month × 12 × 40 rows per monthly file, or to explicitly accept the total as the per-file check.
- category: coherence
  severity: warn
  detail: T001 says "`git diff caf26d8 -- src/` is empty apart from the whitespace fix in `src/pipeline/retail_pipeline.sql` already in that commit". A diff against `caf26d8` can't show a change made in `caf26d8`, so no task checks that the fix really is whitespace-only, which plan-review warning 4 asked for. I checked it for this review: `git show caf26d8 -- src/` changes only `FROM STREAM(bronze_sales);` to `FROM STREAM (bronze_sales);`, which is semantically identical. Reword T001 to use `git diff caf26d8~1 caf26d8 -- src/` (or `git show`) so the evidence is reproducible.
- category: coherence
  severity: warn
  detail: Several tasks touch files outside F1 "Touches" ("New `tests/`, `.github/workflows/ci.yml`, `pyproject.toml`"): T006/T028/T030/T033 create `CONTRIBUTING.md`, T034 edits `README.md`, and T003 edits `.gitignore`. `.gitignore` is also missing from the plan.md "Source Code" tree. All are non-runtime and consistent with FR-013/FR-014, but no task lists them in the PR description as intentional additions, which plan-review warning 4 suggested. Add this to T037's evidence collection.

## Checklist
- Coverage of F1 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
