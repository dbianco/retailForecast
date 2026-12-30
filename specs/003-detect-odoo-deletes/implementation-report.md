# Implementation report: F3 Detect records deleted in Odoo

**Status: offline-verified, Databricks verification pending.**

T044 (manual Databricks verification V1–V8) has not been run. It is reserved for the operator on live systems. `verification/databricks-run.md` is an empty template marked "pending operator". The feature is not complete until every V-check there records `PASS`. This report's final sign-off (T045) waits for that.

Branch `nsandrin-clean`, base commit `00f619b`. Nothing is committed: every F3 change is uncommitted work in the tree.

## 1. Tasks

| Phase | Tasks | State |
|---|---|---|
| 1 Setup | T001–T003 | done |
| 2 Foundational | T004–T012 | done |
| 3 US1: deleted opportunities disappear | T013–T020 | done |
| 4 US2: a bad snapshot never wipes the pipeline | T021–T032 | done |
| 5 US3: audit trail | T033–T036 | done |
| 6 US4: run and schedule reconciliation | T037–T039 | done |
| 7 Polish | T040, T041, T043 | done |
| 7 Polish | T042 offline checks | **open**: every criterion passes except "new tests add under 10 s" (§2.3) |
| 7 Polish | T044 Databricks verification | **open, operator**: not run |
| 7 Polish | T045 this report | written; sign-off waits for T044 |

That is 42 of 45 tasks ticked.

The task text of T004 and T038 and the stale T042 progress note were brought in line with the implementation in repair round 1 (§1a); no tick changed.

Where the code differs from the task text: T004 asks for the DuckDB harness in `tests/pipeline/conftest.py`. It lives in `tests/pipeline/pipeline_harness.py` instead, and `conftest.py` holds only the fixtures. The reason is that several `conftest.py` files share the module name `conftest`, so tests could not import helpers from one of them unambiguously. The behaviour T004 asks for is unchanged.

Files changed by F3:

- Runtime code:
  - `odoo/odoo_extract.py`
  - `src/pipeline/crm_pipeline.sql`
  - `src/01_generate_data.py`
- Docs and test pins:
  - `README.md`
  - `requirements-test.txt`
- Tests:
  - `tests/odoo/conftest.py`
  - `tests/odoo/test_reconcile.py` (new)
  - `tests/pipeline/` (new: `conftest.py`, `pipeline_harness.py`, `test_crm_deletes.py`, `fixtures/crm_pipeline_pre_f3.sql`)
  - `tests/test_generator.py`
- Design docs: files under `specs/003-detect-odoo-deletes/`.

`odoo/odoo_client.py` is unchanged (research R1).

## 1a. Repair round 1 (preliminary offline reviews, 2026-12-28)

Findings from `reviews/history/offline-round-1/offline-codex.md` (3 blocking, 2 warn) and `offline-claude.md` (6 warn). Each blocking finding got a failing test first (all seen failing against the previous code), then the fix.

| Finding | Fix | Tests |
|---|---|---|
| Blocking 1 (codex) / warn 2 (claude): snapshot publication could overwrite (shared truncating `.tmp`, check-then-`os.replace`, volume upload with `overwrite=True`) | `write_snapshot` writes a per-writer `tempfile.mkstemp` file, fsyncs it and publishes it with `os.link` (atomic, fails if the name exists), then always removes the temporary name. `run_reconcile` uploads with `make_uploader(volume, overwrite=False)`; F2 extracts and approval files keep `overwrite=True`. | `test_never_overwrite_file_appearing_after_check`, `test_concurrent_writers_use_separate_temp_files`, `test_second_writer_of_same_name_fails`, `test_snapshot_upload_never_overwrites`, `test_f2_uploads_still_overwrite`; `test_reconcile_upload_paths` asserts `overwrite == [False]`; the two temp-cleanup tests now inject the failure at `os.link` (the rename step) instead of `os.replace` |
| Blocking 2 (codex): completeness accepted two different end rows and any castable `started_at` | `crm_snapshot_checks` counts distinct end rows (`more than one end row`) and requires `started_at` to be exactly `YYYY-MM-DD HH:MM:SS` (`TRANSLATE` digit mask plus `TRY_CAST`, portable to DuckDB and Databricks), per file and over all files. Identical copies still count once. | `test_us2_2_incomplete_snapshot_ignored[two_end_rows, two_end_rows_across_files, date_only_started_at, iso_started_at]` (the reviewer's DuckDB cases), `test_edge_identical_duplicate_rows_in_one_file`; `test_edge_duplicate_upload_identical` still passes |
| Blocking 3 (codex): a later approval of a bypassed snapshot turned it superseded and backdated detections | Approvals keep their order: a snapshot's approval time is its earliest valid `approved_at`, and an approval counts only if no later ordered complete snapshot of the model was approved earlier. A bypassed snapshot approved afterwards stays `bypassed` (`is_approved = false`, reason ends `; its own approval came later and has no effect`). An approval with an `approved_at` that is not `YYYY-MM-DD HH:MM:SS` cannot be ordered and has no effect. data-model §2, §4.2, §4.5 and contracts/snapshot-files.md updated. | `test_f10_approval_bypasses_earlier_hold` extended through the second approval with detection dates and full decision rows; `test_f10_approvals_in_snapshot_order` (control); `test_f10_approval_with_invalid_time_has_no_effect` |
| Warn (both): reconcile `run_start` skipped when the client cannot be built | `run_start` is logged in a `finally` around `OdooClient()`, so it is emitted once per run; `retry` is null when the configuration is missing or invalid. contracts/log-events.md states this. | `test_reconcile_missing_config_exit_1` now expects `["run_start", "run_summary"]` and `retry is None`, as the contract requires |
| Warn (claude): approve `run_summary.error` double prefix | `_main_approve` passes the already formatted `approval_result.error` through `redact` unchanged. | `test_fr016_approve_upload_fails` asserts `run_summary.error == approval_result.error == "RuntimeError: simulated upload failure"` |
| Warn (codex): intermediate states checked only by status | `decisions()` helper compares status, seq, predecessor, threshold basis/count/base, exceeds, approval and hold for every snapshot at each step. | `test_f10_*`, `test_us2_6_approval_applies` |
| Warn (claude): T004 location, T038 `mode`, stale T042 note | tasks.md text updated (T004 names `pipeline_harness.py`; T038 says `run_start` keeps the F2 fields including `mode`; T042 note remeasured). No tick changed. | — |

Files changed in repair round 1: `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, `README.md` (completeness rule, late approval of a bypassed snapshot), `tests/odoo/conftest.py` (FakeUploader records the `overwrite` flag), `tests/odoo/test_reconcile.py`, `tests/pipeline/test_crm_deletes.py`, and under `specs/003-detect-odoo-deletes/`: `contracts/snapshot-files.md`, `contracts/log-events.md`, `data-model.md`, `tasks.md` (text only) and this report. The archived reviews were not touched. Final checks: `ruff check .` passed, `sqlfluff lint src` passed, `pytest -q --durations=5 --cov` 296 passed with 100% coverage of both extractor files.

## 1b. Repair round 2 (final; preliminary offline reviews, 2026-12-28)

Findings from `reviews/history/offline-round-2/offline-codex.md` (2 blocking, 1 warn) and `offline-claude.md` (2 warn). Each blocking finding got a failing test first, reproducing the reviewer's DuckDB case (seen failing against the round-1 code: S2 came out `superseded` instead of `bypassed`, and the repeat approval returned exit 0), then the fix. No round-1 test was removed or relaxed.

| Finding | Fix | Tests |
|---|---|---|
| Blocking 1 (codex) / warn 2 (claude): a repeat approval rewrote `approve_<id>.jsonl` with a later `approved_at` (local `open("w")`, upload `overwrite=True`), so a full refresh could order S2's approval first, turn it `superseded` and move detections from Dec 24 to Dec 17 | Approval files are never overwritten. `run_approve` publishes the local file with the same never-overwrite helper as snapshots (`publish_new`) and uploads with `overwrite=False`. If `--out` already holds an approval of the snapshot (e.g. after a failed upload), that file is uploaded unchanged with its first `approved_at` (`approval_result.existing = true`). If the volume already holds one, the run fails (exit 1) and the first approval stays in force. `approval_result` gains `approved_at` and `existing` (contracts/log-events.md). Operator rule added: never overwrite, rename or delete an approval file in the volume. | `test_f10_replay_from_surviving_approval_files` (CLI approves S3 Dec 24, S2 Dec 26, S3 again Dec 27 from the same and another `--out`; a fresh pipeline built only from the surviving volume files keeps S2 `bypassed` and every detection on Dec 24); `test_approval_file_never_overwritten`; `test_fr009_sc008_log_events` now pins the two new fields |
| Blocking 2 (codex): equal `approved_at` (whole seconds) counted both approvals, so S3 then S2 in the same second turned S2 `superseded` and moved detections to Dec 17 | Tie rule (data-model §4.2): an approval counts only if every approval of a later ordered snapshot of the model comes strictly after it, by `approved_at` and, for equal times, by the upload time of the approval file (`bronze_odoo_snapshot_approvals.source_modified_at`, new column from `_metadata.file_modification_time`; fixed because approval files are never overwritten). On a full tie the later snapshot's approval wins, so a bypass is never undone. This keeps the decision each refresh showed in both arrival orders. With only "later wins on ties", S2-then-S3 in one second would have flipped S2 from `superseded` to `bypassed` and moved its dates the other way. The SQL compares approvals pairwise (`approvals`, `approval_order` CTEs) instead of a window `MIN`. | `test_f10_tied_approval_times_follow_upload_order[later_snapshot_first]` (the reviewer's case) and `[earlier_snapshot_first]`, with decision rows and unchanged detection dates after each refresh; `test_f10_fully_tied_approvals_later_snapshot_wins`. The harness `add_approval` gives each approval an upload time in call order (overridable), so existing scenarios keep their meaning |
| Warn (claude): `os.link` without fallback on file systems lacking hard links (FAT/exFAT, SMB, Databricks FUSE) | `publish_new` falls back to exclusive create (`open(path, "xb")`, `O_CREAT\|O_EXCL`) and copies the fsynced temporary file when `os.link` fails with `EPERM`, `ENOTSUP`/`EOPNOTSUPP`, `ENOSYS` or Windows `ERROR_INVALID_FUNCTION`/`ERROR_NOT_SUPPORTED`. It still never replaces an existing name, and removes its own partial file if the copy fails. Any other `os.link` error (e.g. disk full) still fails the model, as `test_write_snapshot_removes_temp_on_failure` requires. The requirement and the trade-off (final name visible while written; a crash can leave a truncated local file, rejected as incomplete) are documented in contracts/snapshot-files.md and the README. | `test_publish_without_hard_links[EPERM, ENOTSUP, winerror50]` (same bytes as the hard-link path, no temp file, a second writer refused), `test_publish_without_hard_links_never_overwrites_racing_file`, `test_publish_without_hard_links_removes_partial_file` |
| Warn (codex): intermediate decision checks only in selected scenarios | Full `decisions()` rows asserted at every step of F-2, F-9 (including the ignored incomplete and out-of-order snapshots and the no-effect approval of S1), F-5, US2-5 empty snapshot, the sticky hold and A-2, in addition to F-10 and US2-6 from round 1. | the tests named |

Round-1 fixes re-verified: every round-1 test still passes unchanged except where noted above (`test_fr009_sc008_log_events` extended with the two new fields). Files changed in repair round 2: `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, `README.md`, `tests/odoo/test_reconcile.py`, `tests/pipeline/test_crm_deletes.py`, `tests/pipeline/pipeline_harness.py`, and under `specs/003-detect-odoo-deletes/`: `contracts/snapshot-files.md`, `contracts/log-events.md`, `data-model.md` and this report. The archived reviews were not touched and no review file was written.

## 2. Offline checks (T042)

All commands were run from the repository root on 2026-12-28. They used the isolated environment `../work/f3-dev` (Python 3.11.18, Windows 11), which holds the `requirements-test.txt` pins: numpy 2.0.2, pandas 2.3.3, scikit-learn 1.6.1, pytest 9.2.0, requests 2.34.2, responses 0.26.3, pytest-cov 7.1.0, coverage 7.18.0 and duckdb 2.0.1. It also has ruff 0.17.8 and sqlfluff 4.6.1.

### 2.1 Lint and tests

| Command | Result |
|---|---|
| `python -m ruff check .` | `All checks passed!` (exit 0) |
| `python -m sqlfluff lint src` | `All Finished!` with no violations (exit 0) |
| `python -m pytest -q --durations=5 --cov` | **306 passed**, 0 failed, 0 skipped, in 34.95 s (after repair round 2, pytest-reported wall time, with coverage). After repair round 1: 296 passed in 33.53 s. Before it: 284 passed, 34.06 s before the harness change and 31.08 s after |

The slowest test is the pre-existing `tests/test_generator.py::test_runs_are_byte_identical`, whose setup takes 7.33 s. The two generator runs it measures are shared by every test in that file.

### 2.2 Coverage

| File | Statements | Missed | Coverage |
|---|---|---|---|
| `odoo/odoo_client.py` | 173 | 0 | 100% |
| `odoo/odoo_extract.py` | 404 | 0 | 100% |
| Total (`fail_under = 80`) | 577 | 0 | 100% |

### 2.3 Time added by the new tests (target: under 10 s) — not met

**After repair round 2:** 114 new tests (56 in `tests/odoo/test_reconcile.py`, 57 in `tests/pipeline/test_crm_deletes.py`, 1 generator). `python -m pytest -q tests/odoo/test_reconcile.py tests/pipeline` (113 tests) took **22.31 s / 21.23 s** in two runs. The 10 tests added by repair round 2 take about 1.8 s of call time (the four F-10 pipeline tests 0.36–0.52 s each; the six extractor tests about 0.01 s each). The target is still not met, so T042 stays open.

**After repair round 1:** 104 new tests (50 in `tests/odoo/test_reconcile.py`, 53 in `tests/pipeline/test_crm_deletes.py`, 1 generator). `python -m pytest -q tests/odoo/test_reconcile.py tests/pipeline` (103 tests) took **20.17 s / 20.63 s** in two runs. The 12 tests added by the repair take about 1.7 s of call time (`test_f10_approval_bypasses_earlier_hold` 0.62 s, the others 0.1–0.2 s each); the extractor tests stay under 1 s. The rest of the rise from 17.3 s is run-to-run variance and the slightly larger status view. The analysis below, from before the repair, still applies.

There are 92 new tests:

- 45 in `tests/odoo/test_reconcile.py`
- 46 in `tests/pipeline/test_crm_deletes.py`
- 1 in `tests/test_generator.py`

| Measurement | Before | After |
|---|---|---|
| `tests/odoo/test_reconcile.py` (45 tests) | 0.86 s | 0.75 s |
| `tests/pipeline` (46 tests) | 20.08 s | 16.68 s |
| Both together (91 tests), pytest wall time | 20.61 s (20.86 s in an earlier run) | **17.32 s / 17.37 s** (two runs) |
| Fixture setup and teardown across those 91 tests (`--durations=0`) | 2.86 s + 0.46 s | 0.94 s + about 0 s |
| `test_reconcile_folders_created` (generator) | below pytest's 0.005 s reporting floor: it reuses the cached `runs` fixture | same |

**What was profiled.** The run was instrumented with `Pipeline.run` wrappers and `EXPLAIN`/execute micro-benchmarks:

- The pipeline tests refresh the translated pipeline 123 times, and those refreshes take 14.1 s. That is about 107 ms per refresh for 15 views, on fixture tables of a few dozen rows.
- Most of that time is spent planning, not executing:
  - `EXPLAIN` of `crm_reconcile_snapshot_status` alone takes about 67 ms. Executing it takes about 38 ms per refresh, and it accounts for 4.7 s of the 14.1 s.
  - Next come `crm_snapshot_checks` (1.5 s), `crm_lead_latest` (1.5 s) and `deleted_crm_records` (1.3 s).
- Opening and closing a DuckDB connection costs about 32 ms per `Pipeline`. Each insert also read the column types from `information_schema`, which cost about 2.3 ms per fixture table per test.

**What was changed** (`tests/pipeline/pipeline_harness.py`, `tests/pipeline/conftest.py`, `tests/pipeline/test_crm_deletes.py`):

1. One DuckDB instance per test session. Each `Pipeline` attaches a new, empty `:memory:` database under a unique name (about 1 ms). It works through its own cursor with `USE` on that database, and `Pipeline.close()` detaches the database. Every test still starts from an empty database with freshly created fixture tables, and nothing is shared between tests. The tests that built a second pipeline now call `close()` instead of `con.close()`.
2. The column types of the fixture tables are read once per session. The schema is fixed by `FIXTURE_TABLES`. The lookup for any other table is now limited to the current database (`table_catalog = current_database()`).

No test, assertion or parameter changed. The test count is unchanged: 284 in total, 91 in the two new suites.

**What was tried and not adopted:**

| Option | Result | Why not adopted |
|---|---|---|
| `PRAGMA disable_optimizer` | 91 tests in 14.81 s | Still above 10 s, and it weakens how faithfully the harness runs the SQL |
| Disabling single optimizer passes | 89–95 ms per refresh against 95–107 ms | Within noise |
| `MATERIALIZED` / `NOT MATERIALIZED` CTEs in the status view | 40 and 52 ms against 37 ms | No gain |
| `threads = 4` | about 89 ms per refresh against about 95 ms | No meaningful gain |
| Caching refresh outputs across tests with the same inputs | — | Rejected without trying: it would stop running the pipeline in the tests that check repeated refreshes (A-1 stability, F-series frozen verdicts) |

**What is left.** The remaining cost is DuckDB's fixed cost of planning 15 views on every refresh: about 14 s across 123 refreshes. Getting under 10 s would mean either:

- fewer refreshes, which needs fewer or merged tests (not allowed: same tests, same assertions); or
- running tests in parallel, e.g. `pytest-xdist -n auto`. That adds a test dependency and changes the T042 command, so it is a decision for the project owner.

### 2.4 No network calls

The full suite was run with a throwaway pytest plugin outside the repository (`-p netguard`). The plugin replaces `socket.socket.connect`, `connect_ex`, `socket.getaddrinfo` and `socket.create_connection` with functions that record the call and raise. Result: `NETGUARD blocked calls: 0` and 284 passed.

Extractor tests use the `responses`-backed `FakeOdoo` and `FakeUploader` (`tests/odoo/conftest.py`). Pipeline tests use in-memory DuckDB.

### 2.5 Tasks-review warning: reconcile-mode exit codes

These are covered by tests in `tests/odoo/test_reconcile.py`:

- `test_reconcile_missing_config_exit_1`: missing `ODOO_*` setting in `--reconcile`, exit 1.
- `test_reconcile_interrupt_writes_summary`: `KeyboardInterrupt` during `--reconcile`. The `run_summary` line with `result = "interrupted"` is written, then the interrupt is re-raised.
- `test_fr016_approve_interrupted`: the same behaviour for `--approve-snapshot`.

All three pass.

## 3. T002 Python 3.11 check

T002 is ticked from the earlier session. It was re-checked on 2026-12-28 in the isolated Python 3.11.18 environment: `python -c "import duckdb; duckdb.sql('select 1').fetchall()"` returns `[(1,)]` with duckdb 2.0.1. All 284 tests pass there with every `requirements-test.txt` pin. The pin holds on 3.11, and `requirements-test.txt` and `contracts/cli.md` did not need changing.

## 4. Plan-review warnings

| Warning (reviews/plan-review.md) | Handling | Evidence |
|---|---|---|
| A truncated first copy could set `uploaded_at` and let a later full copy jump ahead | Completeness is judged per `source_file`. `uploaded_at(S)` is the earliest `source_modified_at` among files that are complete on their own (T030). | `test_f7b_truncated_first_copy`; data-model.md §4.1 and contracts/snapshot-files.md updated (T040) |
| "Settings changes never release it" holds only if new rows have a later `effective_from` | Guarantee qualified in contracts/pipeline-tables.md (T040) and stated in the README with its consequence (T041). No pipeline check is possible: a backdated row cannot be told from a legitimate one. | `test_f8b_backdated_settings_row_documented` pins the documented behaviour |
| pipeline-tables.md cites data-model §4.3 for columns instead of §4.4 | Corrected (T040) | contracts/pipeline-tables.md |
| R17 residual risk: Auto Loader ingests an earlier-uploaded file in a later refresh | Not testable offline. Accepted as a residual risk until T044 V6 records one refresh started while a second snapshot is being uploaded. | `verification/databricks-run.md` V6 has a field for it (pending operator) |

## 5. R17 residual risk: Auto Loader listing order

Out-of-order detection orders snapshots by upload time (`source_modified_at` from `_metadata.file_modification_time`), not by when a refresh ingests them.

The risk is this: if a refresh lists and ingests a later-uploaded file before an earlier-uploaded one, a snapshot could be applied and later be found to be out of order. That would happen in a refresh that starts while a second snapshot is still uploading.

Offline, `test_f6_late_snapshot_file_out_of_order` covers the ordering rule. It cannot show how Auto Loader lists files during a concurrent upload.

**Status: accepted residual risk**, pending the extra V6 record in T044. If V6 shows a wrong status, it becomes a defect to fix before the feature is reported complete. The README and contracts/snapshot-files.md tell operators never to re-upload, rename or delete snapshot files.

## 6. Out of scope

- **F2 contracts.** `specs/002-reliable-odoo-extractor/contracts/cli.md` and its log-events contract do not mention `--reconcile` or `--approve-snapshot`. They were left untouched under the operator constraint. F3's `contracts/cli.md` and `contracts/log-events.md` extend them. Updating the F2 contracts is a follow-up for the project owner.
- **`res.partner` removals.** These cannot tell a deleted company from one turned into a contact. They are labelled `deleted_or_left_scope` (R11).

## 7. Remaining for the operator

1. Deploy the uncommitted F3 code: commit and push are the operator's call.
2. Run quickstart §4 checks V1–V8 on Databricks, including the extra V6 record of a refresh during a concurrent upload. Fill in `specs/003-detect-odoo-deletes/verification/databricks-run.md`, then tick T044.
3. Decide on the T042 timing target. Either accept about 22 s for the 114 new tests, or adopt parallel test execution and update the T042 command. Then tick T042.
4. Once T044 is all `PASS`, change this report's status to complete and tick T045.
