# Review — tasks — 2026-12-28

verdict: PASS

## Summary
tasks.md covers every F6 point and every FR, SC and quickstart check, keeps the plan-review warnings (R16 early gate with the no-direct-columns rule, the required §6.7 Phase A check, 0-based "day 0" wording), and its documented move of T031/T032 ahead of the R16 gate is sound; only non-blocking warnings remain.

## Findings
- category: coherence
  severity: warn
  detail: The ordering choice is a justified deviation, recorded here as checked. plan.md "Phase notes for `/speckit-tasks`" (plan.md:202) lists "`00_setup.sql` placeholder and the `databricks.yml` third task" after the early gate and the alert query. But quickstart §6.3 step 2 (quickstart.md:114), which is the gate itself, requires "run `retail_daily`: all three tasks succeed", and research R10 point 4 / contracts/job-and-setup.md:42 describe the upgrade sequence through `refresh_stock_cover`. So the plan contradicts itself, and the gate cannot run as written unless the third task exists. tasks.md resolves this in favour of the gate (T031, T032 in US2; T037 deploys them; section "Ordering decision on `00_setup.sql` and `databricks.yml`", tasks.md:400-402). This is the right reading. The hard constraint from plan-review.md ("keep that gate before the alert, dashboard, README and Genie tasks") still holds: Phase 7 blocks T039–T049 (tasks.md:289). Moving T031/T032 earlier adds no risk. The placeholder is `CREATE TABLE IF NOT EXISTS` and does not touch a pre-F4 table, so T038's precondition stays valid. If R16 fails, `refresh_pipeline` fails whether the job has two tasks or three, and T038 stops in either case. The gate also correctly comes after US3 (T035), because §6.3 step 1 expects `no_p90_forecast`, which T035 adds. One wording point: T037 lists T031 among the changes to "deploy". `00_setup.sql` is run by hand, not deployed by the bundle, and T038 says not to re-run it. An implementer should read T031 as "committed" for T037, not "executed". This does not block.
- category: coherence
  severity: warn
  detail: The scope guard T053 says "The only paths changed are those in plan.md 'Project Structure'". That list (plan.md:170-188) names `tests/test_inventory.py`, `tests/pipeline/retail_harness.py`, `test_stock_cover.py` and `test_stock_cover_alert.py`. Tasks also create `tests/pipeline/test_retail_harness_smoke.py` (T006) and a pre-F6 text fixture under `tests/pipeline/fixtures/` (T043), and may extend `tests/pipeline/conftest.py` (T005). These are reasonable test-only additions, but T053 as written would report them as out-of-scope changes. During implementation, T053 should accept these test paths explicitly or record them as justified. The cleaner option is to put the T043 fixture text in `test_stock_cover_alert.py` or `retail_harness.py`.
- category: gaps
  severity: warn
  detail: T023 (quickstart §6.7) applies "When Phase A is first deployed to a workspace that already runs `retail_daily`", and T024 blocks Phase B until "T023 is recorded". If no existing workspace is used, the note under "Execution notes" should say that §6.7 did not apply, so the T024 gate is not left open. plan-review.md asked for §6.7 to be a required Phase A task, and tasks.md does that correctly. This only clarifies what counts as "recorded" in that case.
- category: coverage
  severity: warn
  detail: No gap; this item records the check. Every F6 scope point and acceptance criterion maps to tasks:
  - kept mask with stock derived from it: T014–T016;
  - Poisson zero-sales days are not stock-outs: T009 and T012 case 12;
  - `silver_inventory`: T019, T013;
  - `gold_stock_cover` with stock ÷ 7-day forecast: T030, T026;
  - order quantity with F4 p90 safety stock: T035, T034;
  - SQL alert below 3 days: T040, T039, T025, T049;
  - flagged days have zero stock and zero sales, and no stock is negative: T008 (V3/V4);
  - one row per pair for the latest date: T026, T048;
  - the alert fires when one product's stock is set low: T039 case 2;
  - new dashboard dataset: T044, T042;
  - README data model: T046.

  The FR→task, SC→task, quickstart→task and data-model field tables are complete. The seeded figures cited in T008–T010 and T026 match quickstart §2/§3, research.md:21-35 and data-model.md:58, 71, 133:
  - 335,520 rows; 3,342 flagged days; 3,323 tail days = 3,306 + 17;
  - 10 skips; 92,561 deliveries; day 0 pairs 134 / 343 / 3, opening stock positive on 477 pairs;
  - sold units equal the sales files on 335,185 rows;
  - 214 × 7 / 500 → 3.00.

  The draw form `integers(2, 8, size=(12, 40))` then `integers(0, cycle_days)` matches R4 (research.md:134). The Phase B prerequisite on F4 (T024) follows plan.md "Build order". T029 keeps R16's `get_json_object(to_json(struct(f.*)))` read and forbids direct column references. T038 keeps the stop-and-report rule. F1 tests, F3's harness, the F4/F5 contracts and the existing `data/` files are preserved by the invariants and by T020, T050 and T053. The placeholder constitution is correctly treated as giving no gates. There are no `[NEEDS CLARIFICATION]` or `TBD` markers.

## Checklist
- Coverage of F6 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
