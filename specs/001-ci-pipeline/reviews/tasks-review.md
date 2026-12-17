# Review — tasks — 2026-12-17

verdict: PASS

## Summary
tasks.md covers every F1 scope item, acceptance criterion and spec requirement with ordered, testable tasks; only warn-level gaps remain, none that block implementation.

## Findings
- category: gaps
  severity: warn
  detail: The plan review asked for an early task confirming that personal access tokens exist on Free Edition (docs/plan.md "Free Edition check" says to confirm before starting F1; research.md R8 leaves it open). tasks.md only touches this in T028 (Phase 9, "Confirm PAT availability"), after T011/T014 already depend on it. Move the check ahead of Phase 3, or add a Phase 1 task, with a fallback if PATs are not available.
- category: gaps
  severity: warn
  detail: No task creates the branch `feature/F1-ci-pipeline`. The header says "Branch is `feature/F1-ci-pipeline`", but plan.md and the git state (`main`) use a different name or none. Add a T000 or a note in Phase 1.
- category: coherence
  severity: warn
  detail: The plan review's naming mismatch is not closed. data-model.md "Generator module state" still says the returned key is `promos`, while T004, T023 and contracts/generator-module.md use `promotions`. tasks.md uses the right name, but no task fixes data-model.md. Update data-model.md to avoid implementers following the wrong key.
- category: gaps
  severity: warn
  detail: T001 says to split `requirements-dev.txt` "by comment" into test and lint groups, and T009/T010 say to install "only" ruff and sqlfluff (or only the test libraries) "from `requirements-dev.txt`". `pip install -r` installs the whole file, so the mechanism is undefined. Use two files (e.g. `requirements-lint.txt` and `requirements-test.txt`) or pin versions inline in the workflow. This affects the 5-minute budget (FR-012) and the contract in ci-workflow.md.
- category: gaps
  severity: warn
  detail: T022 and T021 run the full-size generation (335,520 rows) once in the module-scoped fixture, then twice more with `out_dir` for determinism, plus a different-seed run, all writing CSVs. T025 measures the time only at the end. The plan review raised this budget risk (FR-011 under 60 s). Consider running the determinism test on in-memory DataFrames, or on a reduced size if `generate` allows, and decide early.
- category: gaps
  severity: warn
  detail: T007 requires "no deliberate bad rows" and exactly 720 rows in `sales.csv`, but the generator injects the bad rows into the full output. The task does not say how to build the fixture (filter out null `store_id` and negative `units_sold`, then select 2 stores x 3 products x 120 days). Add that step, and say which 120-day window to use, so that T024 and the `add_features` tests (which need lags up to 49 days plus the 28-day rolling mean) stay valid.
- category: gaps
  severity: warn
  detail: Lint is made green on the current code in T012/T013, but later tasks add new files (`generate_data_lib.py`, `tests/*.py`) that also need to pass. The only final check is T030. Add "run ruff and sqlfluff again" at the end of Phase 8, or state it in the T030 check list. T030 should also state that the `bundle-validate` job runs on the PR itself, since it needs the secrets from T028 to exist.
- category: gaps
  severity: warn
  detail: SC-003 (under 5 minutes on 95% of runs) and SC-004 have no measurable task beyond a single run in T030. This is acceptable for a demo repo, but the PR description should note it is a single-run measurement.

## Checklist
- Coverage of F1 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
