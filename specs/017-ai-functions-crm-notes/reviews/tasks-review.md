# Review — tasks — 2026-12-23

verdict: PASS

## Summary
The tasks implement the spec, plan and F16 entry (with the deviations already stated) and handle both `enforced` and `open` access modes in setup, grants, job graph, fill guard, tests and documents, with only non-blocking weaknesses.

## Findings
- category: coverage
  severity: warn
  detail: No task performs the enforced-mode gates on a workspace that has the account groups. T034 records "G2 to G5, G8 and G10 (open mode)", and T035 says only "G6 and G12 need enforced mode: record them `NOT RUN` without account groups". Neither says what to do when the groups exist (a one-region user check for G6/SC-005; for G12, the seven groups reading `crm_ai_run_log` and the fill stopping outside `retail-hq`). quickstart B step 7 describes G6 only. The only available workspace has no groups (spec Assumptions), so these stay NOT RUN today.
- category: coherence
  severity: warn
  detail: T027 asks that "a one-region reader gets the same `input_hash` for that region as HQ". `tests/sql_harness.py` applies a table's row filter only through `filtered_rows`; a DuckDB view reads its base tables unfiltered. Unless the test replaces `gold_customer_health` with its any-region-filtered rows before querying `v_crm_digest_input`, it passes whatever the filter does and does not test the enforced-mode behaviour. The task should say so.
- category: coherence
  severity: warn
  detail: The fill guard has no single home. T024 puts it in the notebook `09b_crm_ai_fill.py`, T013 does not list it for `crm_ai_lib.py`, T033 says "Keep the guard where the test can reach it (in `src/crm_ai_lib.py`)", and T042 (Phase 2) already tests "the guard expression of T024", which is written only in Phase 3. T013 should define the expression in the library and T024 and T042 should use it.
- category: coverage
  severity: warn
  detail: contracts/job.md says the task "fails only when calls were attempted and all failed", and T024 repeats it, but no test task (T020, T026, T033) asserts this rule, neither the failing case nor the partial-failure case that must succeed (FR-016).
- category: coverage
  severity: warn
  detail: `docs/plan.md` "Track B pattern" asks every Track B feature for "a committed local-runnable demo in the F9 style". The tasks give only pytest (quickstart A) and state no reason for leaving the demo out. Already raised in the plan review and not settled since.
- category: coherence
  severity: warn
  detail: Ordering labels are slightly off. T042 is marked `[P]` although it is "after T008" and sits between T013 and the checkpoint, out of number order. T012 ("Tests first") is listed after T011, which it must precede; only "Dependencies" gives "T012 → T011".

## Checklist
- Coverage of F16 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
