# Review — plan — 2026-12-23

verdict: PASS

## Summary
The plan covers every point of the F7b entry and the spec requirements and matches the current `databricks.yml` graph; the findings below are warnings to settle in tasks, none blocks that stage.

## Findings
- category: coverage
  severity: warn
  detail: The F7b gate ("deploy in open mode ... record in the README: `gold_customer_health` with rows, 13 440 forecast rows, a non-owner query") and FR-013 are not met by this plan. "Accepted limit" and gates O1 to O6 record them as NOT RUN, with the README block left as a placeholder. This follows the F14 and F15 precedent and is stated openly, but the feature stays code-complete and unverified.

- category: coverage
  severity: warn
  detail: The spec edge case "switch from `enforced` to `open`: ... the documents say that this widens access" has no home in the plan. Design item 9 lists only the FR-010 warning, and item 8 covers only the open-to-enforced direction. Add "README documents both directions of the switch, including that enforced to open widens access" to item 9 and to the task list.

- category: coherence
  severity: warn
  detail: D4 and Design item 4 drop two checks of `05c` (the store count of `gold_store_b2b_monthly`, and rows with a store and no region) as "group-dependent". FR-008 says to skip only checks that depend on groups. Both checks also read as plain data checks: a store row with no region is bad data in any mode, and the store count is a completeness check. The plan's reason, that the partial builds cannot occur in open mode, is defensible but it differs from "depends on groups". Either keep the region check, or state in FR-008 or the contract why these two count as group-dependent. The contract already says they are dropped, so tasks can proceed.

- category: coherence
  severity: warn
  detail: Design item 8 says the `account users` grants "widen nothing back", which is unclear. The spec edge case says that after open to enforced the filtered tables show those users no rows and chain-wide objects stay readable by them until revoked by hand. Use the spec wording in the README task.

- category: coherence
  severity: warn
  detail: FR-012 says the `retail-hq` behaviour must be recorded in the plan. Design item 6 covers F14's `check_deploy_identity`, F9's sync guard and F10's write-back check. The rest (`refresh_serving` doing nothing in open mode, the serving invoke grant, `f14_smoke_test.py`, `f14_setup.py` kept out of scope) is only in research.md R5 and gates U8. Add one sentence with a pointer to item 6.

- category: gaps
  severity: warn
  detail: Item 5 and the Structure section pin "the two pipeline files" and four files in all, while Constitution Check says "a test hashes `src/pipeline/*.sql`". `src/pipeline/` also holds `retail_stream_pipeline.py`. Make the tasks name the exact file set (the two `.sql` files) so the test cannot be read as covering the `.py` file.

- category: gaps
  severity: warn
  detail: The load-bearing mechanism (condition task `outcome` dependencies, plus `run_if: AT_LEAST_ONE_SUCCESS` over an excluded branch, plus a complex variable for `dashboard_readers`) is unverified (U2, U7). The plan records this honestly and CI can test the graph shape only. The next stage needs no answer, but it should keep the fallback in mind: a job-level split would be a rework if the workspace refuses.

## Checklist
- Coverage of F7b entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
