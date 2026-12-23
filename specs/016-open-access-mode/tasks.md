---

description: "Task list for F7b: Open access mode (workspaces without account groups)"
---

# Tasks: Open access mode (F7b)

**Input**: Design documents in `specs/016-open-access-mode/`: spec.md, plan.md, research.md (R1 to R8), data-model.md,
contracts/ (access-modes.md, deployment.md), quickstart.md, gates.md, reviews/plan-review.md

**Tests**: Included (plan "Testing"). In each phase, write the tests first and see them fail.

**Layout**: follows the F14 and F15 `tasks.md`. `.specify/` has no scripts or templates; do not reinitialise it.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/016-open-access-mode`.

Rules for every task:

- Code, comments, messages and test names in English. Python stays 3.9 compatible.
- The enforced files are **not edited**: `src/05_access_control.sql`, `src/05c_apply_access.sql`, `src/pipeline/retail_pipeline.sql`,
  `src/pipeline/crm_pipeline.sql` (the two `.sql` files only; not `retail_stream_pipeline.py`). A deliberate change to one of them
  is out of scope for F7b.
- CI tests need no workspace, Spark or `databricks-sdk`.
- No command, script or example uses the `DEFAULT` Databricks profile; none is named for this work.
- A workspace step that was not run is listed in `FEATURE/gates.md` as `NOT RUN`, and its task is ticked `[X] NOT RUN` with a
  pointer to that line. Ticking it never means it passed. A refusal by the workspace (G7 and others) is recorded as a failure with
  its evidence, never worked around (FR-014).
- No new table, column or file format (data-model.md). No group or principal is named in any new task of the main bundle.
- Do not commit unless the owner asks.

## Decisions taken here (plan review warnings)

| # | Point | Decision | Tasks |
| --- | --- | --- | --- |
| D1 | The enforced-unchanged test must name its exact file set (review: gaps) | Four blobs: the two enforced notebooks and the two pipeline `.sql` files. `retail_stream_pipeline.py` is not covered and the test says so | T003 |
| D2 | `open` to `enforced` and `enforced` to `open` both need documenting (review: coverage, coherence) | The README task writes both directions in the spec's words: after `open` to `enforced` the filtered tables show the `account users` no rows and chain-wide objects stay readable until revoked by hand; `enforced` to `open` widens access | T023 |
| D3 | The checks `05c` drops in `open` mode (review: coherence) | Settled by research R4 (D4): drop the store-count and no-region checks, keep the revenue check (message without a group name) and the F15 checks | T012, T013 |
| D4 | FR-012 needs one place that lists every `retail-hq` behaviour | One sentence in `FEATURE/plan.md` Design item 6 pointing to research R5 and gates U8 | T002 |
| D5 | The graph mechanism is unverified (U2, U7) | Keep it as designed; if the workspace refuses it, rework as a job-level split and record that in `gates.md`, not in code now | T025 |

---

## Phase 1: Setup

- [X] T001 Confirm `FEATURE/gates.md` lists U1 to U9 and O1 to O6 as `NOT RUN`, with no profile named (it exists; edit only if a
  line is missing).
- [X] T002 [P] Amend `FEATURE/plan.md` Design item 6: add one sentence that the serving behaviours (`refresh_serving` does nothing
  without the `serving/` bundle, the invoke grant to `retail-hq`, `f14_smoke_test.py` and `f14_setup.py` stay out of scope and
  unverified in `open` mode) are in research R5 and gates U8 (D4).

## Phase 2: Foundational (blocks all stories)

**Purpose**: prove enforced mode stays as it is before anything else changes.

- [X] T003 Create `tests/test_enforced_unchanged.py` (D1, research R3): constants with the git blob hash, taken from `origin/dbianco` (commit `1b90a1e`; F7 to F15 are not on `main`, which lacks
  `05_access_control.sql` and `05c_apply_access.sql`) with `git rev-parse origin/dbianco:<path>` and checked equal to the working tree on
  2026-12-24: bdd526507b148f1680438ad7e48f723012ecc5e4 (05_access_control.sql), cb8f5c75af33fa47483ab1ea4f9f17b0e55cd972 (05c_apply_access.sql), a4ce7023f880b163f32208e09c904674090d1a58 (retail_pipeline.sql), 4ddaae6a7c2c1007b636841b392d17b16ae524ae (crm_pipeline.sql), of `src/05_access_control.sql`, `src/05c_apply_access.sql`, `src/pipeline/retail_pipeline.sql` and
  `src/pipeline/crm_pipeline.sql`; a test that recomputes each blob hash (`git hash-object`, or the same SHA-1 over
  `blob <len>\0` plus the bytes, so no git is needed in CI); a test that the `WITH ROW FILTER` and `MASK` clauses extracted from
  the two pipeline files equal a stored list (FR-006); a test that `databricks.yml` declares `access_mode` with default
  `enforced` (this one fails until T014 adds the variable). Docstring says `retail_stream_pipeline.py` is not covered. It must pass for the four hashes
  now and after every later task.

## Phase 3: User Story 1 - Deploy and run the whole demo without groups (P1) - MVP

**Goal**: a workspace with no account groups runs `retail_daily` end to end with `access_mode=open`.

**Independent test**: `pytest tests/test_open_access_sql.py tests/test_open_access_bundle.py`, then gates O1 to O5 (NOT RUN).

### Tests (write first)

- [X] T004 [P] [US1] `tests/test_open_access_sql.py`, functions part, running `src/05_access_control_open.sql` in DuckDB through
  `tests/sql_harness.py` the way `tests/test_access_control_sql.py` runs the enforced file: `retail_can_see_region` is true for
  any region, a null region and the empty string; `retail_can_see_any_region` is true for any array, null and empty included;
  `retail_mask_email` returns its input, null stays null; the file contains no `is_account_group_member` and no `assert_true`;
  the same three names and parameter lists as the enforced file (FR-003 to FR-005, `contracts/access-modes.md`).
- [X] T005 [P] [US1] `tests/test_open_access_sql.py`, apply part: the open file grants `SELECT` object by object only to
  `` `account users` ``, to exactly the objects of `data-model.md` "Grant set" (the 14 filtered objects and the chain-wide ones);
  no grant on the schema or volume; no `retail-` string anywhere in the file; every filter is applied before the first grant;
  the file is safe to repeat (same check as `test_apply_access_holds_only_repeatable_statements`) (FR-007).
- [X] T006 [P] [US1] `tests/test_open_access_sql.py`, shared part (research R2): split `05c_apply_access.sql` and
  `05c_apply_access_open.sql` at `-- COMMAND ----------`; every cell outside the two swapped sections (group completeness checks,
  grant list) and the markdown header cell (it describes who gets the grants, which differs by design) is identical; a cell added to
  one file and not the other fails the test with the cell's first line in the message. The completeness cell holds all five assertions,
  so the test also splits it statement by statement and compares the kept ones between the files (the two F15 checks exactly; the revenue check without its message, which names no group in the open file): an
  assertion added to one file only fails the test.
- [X] T007 [P] [US1] `tests/test_open_access_sql.py`, checks part (research R4, FR-008): the open file keeps the revenue check of
  `gold_store_b2b_monthly` against `gold_daily_sales` and the two F15 coverage checks, passing on complete tables and failing on
  broken ones, as `test_completeness_checks_*` and `test_catalog_checks_*` do; it has no assertion mentioning `retail-hq`; the
  store-count and no-region checks are absent.
- [X] T008 [P] [US1] `tests/test_access_control_sql.py`: extend `test_job_order` (the `needs` and `paths` lines only) to the new
  graph of `contracts/deployment.md`, and `test_dashboard_runs_as_the_viewer_and_is_readable_by_the_seven_groups` so that it resolves
  `${var.dashboard_readers}` to the variable's default and still asserts the seven groups; no assertion about a function body, grant or check message changes (SC-004). Also extend
  `test_the_main_bundle_names_no_service_principal...` only if the new variables trip it.
- [X] T009 [P] [US1] `tests/test_open_access_bundle.py`: `access_mode` default `enforced`; the graph of `contracts/deployment.md`
  (nine points) including dependencies; `access_is_open` and `access_is_open_apply` are condition tasks comparing
  `${var.access_mode}` with `open`; `access_functions` and `apply_access` depend on outcome `false`, the open ones on `true`;
  `seed_data`, `seed_odoo` and `build_feature_table` carry `run_if: AT_LEAST_ONE_SUCCESS` and depend on both branches;
  notebook paths; `access_mode_check` receives `access_mode`; no `retail-*` string in any new task; `dashboard_readers` is a
  complex variable whose default equals the former seven entries (compare with `GROUPS` in `tests/test_access_control_sql.py`).
- [X] T010 [P] [US1] `tests/test_open_access_bundle.py`, validation part (FR-002): the text of `src/05_access_mode_check.sql` fails for
  `Open`, `OPEN`, `''`, ` open`, `none` and passes for `enforced` and `open`, run in DuckDB; the message is exactly
  `access_mode must be 'enforced' or 'open'`.

### Implementation

- [X] T011 [US1] Create `src/05_access_control_open.sql` (FR-003 to FR-005): `-- Databricks notebook source` header (the SQL form: a `#` line fails sqlfluff) with a warning
  comment (no regional access control, demos only), then `CREATE OR REPLACE FUNCTION` for the three names and signatures with
  the bodies of `data-model.md` "Access functions". No assertion, no `is_account_group_member`. T004 passes.
- [X] T012 [US1] Create `src/05_access_mode_check.sql`: a notebook (same `-- Databricks notebook source` header) with a parameter `access_mode` that fails with
  `access_mode must be 'enforced' or 'open'` for anything else, an empty value included, with no fallback (FR-002). T010 passes.
- [X] T013 [US1] Create `src/05c_apply_access_open.sql` (research R2 and R4, `contracts/access-modes.md`): copy `05c_apply_access.sql`;
  drop the two group-bound checks (store count of `gold_store_b2b_monthly`, rows with a store and no region); keep the revenue check
  with a message that names no group; keep the F15 checks; replace the grant list so that every object, chain-wide ones included, is
  granted `SELECT` to `` `account users` `` and nothing to a `retail-*` group; keep `USE CATALOG` and `USE SCHEMA`. Mark the two swapped
  sections with comments in the open file only (the enforced file must not be edited) so T006 can find them. T005, T006 and T007 pass.
- [X] T014 [US1] `databricks.yml`: add variable `access_mode` (default `enforced`) and the complex variable `dashboard_readers` (default
  the seven current entries); make `retail_dashboard.permissions` use it (research R6). Add tasks and rewire dependencies per
  `contracts/deployment.md`: `access_mode_check` after `setup_schema`; condition task `access_is_open` after it;
  `access_functions` (outcome `false`) and `access_functions_open` (outcome `true`); `seed_data` and `seed_odoo` after both with
  `run_if: AT_LEAST_ONE_SUCCESS`; `access_is_open_apply` after `stock_cover` and `metric_view`; `apply_access` (`false`) and
  `apply_access_open` (`true`); `build_feature_table` after both with `run_if: AT_LEAST_ONE_SUCCESS`. Update the header comment.
  T003 (default), T008 and T009 pass.
- [X] T015 [US1] `src/06_sync_approvals.py` and `src/approval_sync_lib.py` (research D5b): add widget `access_mode` (default
  `enforced`) and a parameter of `sync` that skips `GUARD_SQL` only when it is `open`; the `GUARD_SQL` string and the default path
  stay byte for byte; any value other than `enforced` or `open` raises with a message naming both. Update the notebook's header comment.
- [X] T016 [P] [US1] Tests first for T015 in `tests/test_approval_sync_sql.py` (extend, do not rewrite): default still runs the
  guard with the same string; `open` does not run it; any other value raises. Then T015 passes them.
- [X] T017 [US1] `odoo/odoo_writeback.py` (research D5c): add `--access-mode` (choices `enforced`, `open`, default `enforced`) passed
  to `read_scores`, which skips only the `is_account_group_member('retail-hq')` query when `open`. Tests first in `tests/odoo/`
  (extend the write-back tests): default aborts when not a member; `open` reads without the membership query; the dry run behaves
  the same in both.
- [X] T018 [US1] Run `pytest tests/test_enforced_unchanged.py tests/test_open_access_sql.py tests/test_open_access_bundle.py
  tests/test_access_control_sql.py tests/test_approval_sync_sql.py tests/odoo` and `ruff check .`, `sqlfluff lint src`
  (add the new notebooks to any sqlfluff config the F7 notebooks use). All pass.
- [X] T019 [US1] NOT RUN (gates.md U1, U2, U3, U4, U5, U7, U10; no profile or second user was named) Deploy and run in `open` mode: ask the owner for a profile (never
  `DEFAULT`) and a second workspace user. If given, run `databricks bundle validate`, `deploy` and `bundle run retail_daily` with the
  command of `contracts/deployment.md`, check `gold_customer_health` rows above 0, `gold_demand_forecast` 13 440 rows and a non-owner
  query above 0, and record command, output, verdict and date per gate in `FEATURE/gates.md`. If the workspace refuses a row filter
  or mask (G7 = O3), record the error text as a failure and stop; do not edit the pipeline SQL. If every check passes, also fill the README block of T022 with the result (date, command, the three figures, verdict) as FR-013
  asks. Otherwise record U1 to U5 and U7 as `NOT RUN` and leave the README block of T022 a placeholder.

## Phase 4: User Story 2 - Be told plainly that nothing is restricted (P1)

**Goal**: README and CLAUDE.md each carry the warning without needing another page.

**Independent test**: read both documents; each states the three facts (FR-010).

- [X] T020 [P] [US2] Test first, `tests/test_open_access_bundle.py`: README.md and CLAUDE.md each contain, within the access-mode text,
  the phrases "no regional access control", "demos and tutorials only" and "every table" readable by "every workspace user" (exact
  wording fixed by T021 and T022; the test reads the same strings from `contracts/access-modes.md` "Warning text").
- [X] T021 [US2] `CLAUDE.md`: in the F7 bullet add the warning of `contracts/access-modes.md`, plus: later work must not assume
  enforcement while `access_mode` is `open`, and the F9 app then shows every store. Name the two switches (`access_mode` widget of `06_sync_approvals.py`, `--access-mode open` of `odoo_writeback.py`). Add the F7b layout line (two new notebooks, check
  notebook, five tasks, two variables) and the new test files to the Commands or Architecture text; update the job task list in the
  Bundle command. T020 passes for CLAUDE.md.
- [X] T022 [US2] `README.md`, "Access control": a subsection "Open access mode" stating the default (`enforced`), the `open` value, no
  regional access control, demo and tutorial use only, every table readable by every workspace user, the open deploy command with both
  variables (never `DEFAULT`), and a gate-result block for FR-013 left as a placeholder marked NOT RUN with a pointer to `gates.md`
  O1 to O5 (plan "Accepted limit"). Update the step-3 and step-13 text so the groups are required only in `enforced` mode; reword "The seven groups must exist before `databricks bundle deploy`" (Access control, Requirements) and the section "F7, F9, F10 — not deployed on Free Edition" (a redeploy no longer stops at `access_functions` in `open` mode), keeping the platform-unverified statement until T019 has run; and name the two switches of the F9 sync notebook (widget `access_mode`) and of the F10 write-back (`--access-mode open`), including the F10 "Run it" step that still says the identity must be in `retail-hq`.
  T020 passes for README.md.

## Phase 5: User Story 3 - Switch an open deployment to enforced later (P2)

**Goal**: the same bundle moves between modes without data change, and the README says what each direction does.

**Independent test**: read the README text; `pytest tests/test_open_access_sql.py` shows no `CREATE TABLE` or `DROP` in either function
notebook.

- [X] T023 [P] [US3] `README.md`, in the T022 subsection, document both directions (D2, spec edge cases): `open` to `enforced` needs the
  seven groups, redeploys the bundle, runs the enforced notebooks (functions regain their bodies, group grants are added), recreates and
  reloads no table (row counts unchanged); the `account users` grants made in open mode stay, filtered tables then show those users
  no rows, and chain-wide objects stay readable by them until revoked by hand (give the `REVOKE` pattern for the object-by-object
  grants). `enforced` to `open`: the group grants stay and `account users` grants are added, which widens access. A workspace is
  never switched by inference.
- [X] T024 [P] [US3] Test in `tests/test_open_access_sql.py`: neither `05_access_control_open.sql` nor `05c_apply_access_open.sql`
  contains `DROP`, `TRUNCATE` or a statement that deletes or reloads rows; the open `05c` creates tables only with
  `CREATE TABLE IF NOT EXISTS` as the enforced file does (FR-011).
- [X] T025 [US3] NOT RUN (gates.md U6, O6; no workspace with groups) Switch back to `enforced` on a workspace that has the groups and compare row counts before and
  after (SC-006). Free Edition has none, so record U6 and O6 as `NOT RUN`. If U2 or U7 fail in T019, record in `gates.md` that
  the job-level split (two jobs, one per mode) is the fallback to evaluate, and stop for the owner's decision (D5).

## Phase 6: User Story 4 - Enforced mode is untouched (P1)

**Goal**: the default deployment behaves exactly as before F7b.

**Independent test**: `pytest tests/test_enforced_unchanged.py tests/test_access_control_sql.py`.

- [X] T026 [US4] Verify (no new code unless a test fails): the T003 hashes still match; the F7 tests of
  `tests/test_access_control_sql.py` pass with only the graph assertions of T008 changed, plus the readers lookup (compare with `git diff origin/dbianco --
  tests/test_access_control_sql.py`: only the `needs` dict, the `paths` lines and the readers lookup of `test_dashboard_runs_as_the_viewer...` differ; that test still asserts the seven default groups); with no `access_mode` value the graph resolves to `access_functions` and `apply_access` (SC-004, FR-009).
  Record the diff summary in the T028 report.

## Phase 7: Polish and cross-cutting

- [X] T027 [P] `docs/plan.md`: mark F7b as implemented, code-complete and unverified (gates O1 to O6 NOT RUN), keep the "platform-unverified" wording of the README section "F7, F9, F10 — not deployed on Free Edition" until T019 runs (`docs/plan.md` has no such lines), and link `specs/016-open-access-mode/`.
- [X] T028 Run the CI set: `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`; `quickstart.md` section A passes.
  Update `FEATURE/gates.md`: the "Enforced unchanged" row of the FR-013 table points to `tests/test_enforced_unchanged.py` as written.
  Do not run any `databricks` command without a named non-`DEFAULT` profile.

---

## Dependencies and order

- Phase 1 and 2 first; T003 passes before and after every other task (except its default-value test, which waits for T014).
- US1 tests (T004 to T010, T016) before their implementation (T011 to T015, T017); T013 needs T011 only for style, not code.
- T014 needs T011 to T013 (paths exist). T018 needs T011 to T017. T019 needs T018 and the owner's profile.
- US2 (T020 to T022) needs the exact text of `contracts/access-modes.md`; T021 and T022 can run beside T011 to T017 but T020 comes first.
- US3 (T023, T024) needs T022 (same README subsection). T025 needs T019's result.
- US4 (T026) needs T014 and T018. Polish last.

Story order: US1 (P1, MVP) → US2 (P1) → US4 (P1) → US3 (P2). US2 and US4 do not depend on each other.

## Parallel examples

- Tests: T004, T005, T006, T007, T008, T009, T010 touch two test files and the existing graph test; write them side by side, then run.
- Writers: T011, T012 and T015 (different files) in parallel; T013 and T014 after.
- Documents: T021, T022 (different files) in parallel after T020.

## Implementation strategy

MVP is US1 plus T003: the functions, check, apply notebooks and the bundle graph, proven locally. Then US2 so the mode is never
mistaken for a secure one, US4 as the regression proof, US3 last. Every workspace step stays `NOT RUN` unless the owner names a profile;
the feature is code-complete and unverified until T019 runs.
