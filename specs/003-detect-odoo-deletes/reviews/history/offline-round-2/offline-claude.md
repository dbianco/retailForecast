# Offline implement review (round 2) — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
This review covers the uncommitted F3 work on `nsandrin-clean` against `HEAD` (`00f619b`) after repair round 1. There are 7 modified files (`README.md`, `odoo/odoo_extract.py`, `requirements-test.txt`, `src/01_generate_data.py`, `src/pipeline/crm_pipeline.sql`, `tests/odoo/conftest.py`, `tests/test_generator.py`) and the new tests `tests/odoo/test_reconcile.py` and `tests/pipeline/`. All 11 round-1 findings (codex: 3 blocking, 2 warn; claude: 6 warn) are fixed and pinned by tests. I found no blocking defect and no failing check. There are two new warn-level findings, both about guarantees the repair now relies on.

Offline checks I ran myself (Windows, `../work/f3-dev`, Python 3.11.18):
- `python -m ruff check .`: All checks passed (exit 0).
- `python -m sqlfluff lint src`: All Finished, no violations (exit 0).
- `python -m pytest -q --durations=5 --cov`: 296 passed in 34.75 s. Coverage is 100% for `odoo/odoo_client.py` (173 statements) and `odoo/odoo_extract.py` (375 statements).
- `python -m pytest -q tests/odoo/test_reconcile.py tests/pipeline`: 103 passed in 20.19 s. This matches the 20.17 s / 20.63 s in implementation-report.md §2.3.

### Round-1 findings re-checked

| Round-1 finding | State | Evidence |
|---|---|---|
| codex blocking 1 / claude warn 2: snapshot publication could overwrite | Fixed | `odoo/odoo_extract.py:367-401`: a per-writer `tempfile.mkstemp` file is fsynced, then published with `os.link`, which fails if the name exists, and the temporary name is always removed. `run_reconcile` uses `make_uploader(args.volume, overwrite=False)` (`:409`), and F2 keeps `overwrite=True` (`:164`). Tests: `test_never_overwrite_file_appearing_after_check`, `test_concurrent_writers_use_separate_temp_files`, `test_second_writer_of_same_name_fails`, `test_snapshot_upload_never_overwrites`, `test_f2_uploads_still_overwrite` |
| codex blocking 2: completeness accepted two different end rows and any castable `started_at` | Fixed | `crm_pipeline.sql` `crm_snapshot_checks`: `COUNT(DISTINCT … end … COALESCE(CAST(id AS STRING), '-'))` gives `'more than one end row'`, and the `TRANSLATE(…) <> '0000-00-00 00:00:00'` and `TRY_CAST` checks give `'invalid started_at'`. Both run per file and over all files. Tests: `test_us2_2_incomplete_snapshot_ignored[two_end_rows, two_end_rows_across_files, date_only_started_at, iso_started_at]` and `test_edge_identical_duplicate_rows_in_one_file` |
| codex blocking 3: a late approval of a bypassed snapshot turned it superseded and backdated detections | Fixed | The `approvals` and `approval_order` CTEs (earliest valid `approved_at`, compared with the `MIN` over later `seq`) feed `is_approved` and `is_approved_too_late` in `measured`. I traced the sticky-hold chain: a too-late approval leaves the snapshot `bypassed`, because the later approval sets `deciding_seq` beyond it. `test_f10_approval_bypasses_earlier_hold` asserts the full decision rows and unchanged detection dates after the second approval. `test_f10_approvals_in_snapshot_order` and `test_f10_approval_with_invalid_time_has_no_effect` cover the control and invalid-time cases |
| codex warn / claude warn 3: reconcile `run_start` skipped when the client cannot be built | Fixed | `odoo/odoo_extract.py:479-486`: `run_start` is logged in a `finally` around `OdooClient()`, with `retry` null. `test_reconcile_missing_config_exit_1` expects `["run_start", "run_summary"]` |
| claude warn 1: approve `run_summary.error` double prefix | Fixed | `_main_approve` reuses `results[-1]["error"]`. `test_fr016_approve_upload_fails` asserts that the two values are equal |
| codex warn: intermediate states checked only by status | Fixed | `decisions()` and `DECISION_FIELDS` in `tests/pipeline/test_crm_deletes.py:158-164` are used by `test_f10_*` and `test_us2_6_approval_applies` |
| claude warns 4-6: T004 location, T038 `mode`, stale T042 note | Fixed | tasks.md:56 names `pipeline_harness.py`. tasks.md:172 says that `run_start` keeps the F2 fields, including `mode`. The stale T042 progress note is gone, and only the open task line remains (tasks.md:188) |

I found no regression from the repair: every earlier test still passes, and coverage is still 100%.

## Findings
- category: correctness
  severity: warn
  detail: `odoo/odoo_extract.py:392` (`write_snapshot`, T019, contracts/snapshot-files.md:34). Publication now depends on `os.link`. A hard link fails with `OSError` (`EPERM`/`ENOTSUP`), not `FileExistsError`, on file systems without hard links. Examples are FAT/exFAT, many SMB and cloud-synced folders, and FUSE mounts such as `/Volumes/...` or `/dbfs` on a Databricks driver. On such an `--out`, every `--reconcile` run fails at the first model with exit 1, and there is no fallback. The README's "Schedule the extract" future-work item proposes running reconcile as a Lakeflow Job task, so this can happen. Neither the contract nor the README states that `--out` must support hard links. Suggested fix: document the requirement, or fall back to an `O_CREAT|O_EXCL` create of the final name. This is not a defect on local NTFS or ext4. The tests pass on NTFS.
- category: correctness
  severity: warn
  detail: `odoo/odoo_extract.py:462` (`run_approve` calls `make_uploader(args.volume)`, so `overwrite=True`) and `:459` (local `open("w")`). These conflict with the approval-order rule that repair round 1 introduced (`crm_pipeline.sql`, `approvals` CTE: "An approval counts from its earliest approved_at"). The rule is also stated in contracts/snapshot-files.md:64, which describes approvals as append-only and says "an approval is never withdrawn". Approving the same snapshot a second time replaces `approve_<snapshot_id>.jsonl` in the volume with a later `approved_at`. The streaming table keeps the first row as long as Auto Loader skips the modified file. After a full refresh of `bronze_odoo_snapshot_approvals`, only the later time remains. That time can then fall after a later snapshot's approval, and the earlier `superseded` snapshot flips to `bypassed`. That re-dates its detections, which is the effect FR-020 forbids. I did not run this on Databricks. The SQL ordering depends on an approval file that the CLI itself can overwrite. Suggested fix: upload approvals with `overwrite=False`, or tell operators never to re-approve the same snapshot.

## Checklist
- Tasks completed match tasks.md ticks: PASS. 42 of 45 are ticked. T042, T044 and T045 are open as the report states, and the task text now matches the code.
- Contracts honoured (CLI, events, data): PASS. The completeness rules, approval ordering, `run_start` once per run, snapshot `overwrite=False` and the approve error format all match the updated contracts. Two warns are above.
- No secret leakage in code or logs: PASS. Every error goes through `redact()`. Approve mode reads no `ODOO_*` setting. No credential reaches file names, URLs or the subprocess.
- Blocking tasks have corresponding tests: PASS. Each round-1 blocker has a regression test, and every quickstart §3 scenario named in T010–T038 has a test. 296 tests pass with 100% extractor coverage.

## Pending work
- **T042 timing:** the "new tests add under 10 s" criterion is not met. The 103 new tests take 20.19 s in my run, against 20.17–20.63 s in the report. Every other T042 criterion passes: ruff, sqlfluff, 296 tests, 100% coverage, and no network calls per report §2.4 (I did not rerun the netguard check). The project owner must accept about 20 s or adopt parallel execution (`pytest-xdist`), which changes the T042 command.
- **T044 (operator, live Databricks):** V1–V8 in quickstart §4 are not run, and `verification/databricks-run.md` is still the pending template. V6 must also record a refresh started during a concurrent snapshot upload (the R17 residual risk). T044 is also the first run of the Databricks-only syntax: `CREATE TEMPORARY VIEW`, `INTERVAL` arithmetic, `TRANSLATE`/`TRY_CAST` under ANSI mode, the column list on `deleted_crm_records`, and temporary views reading materialized views.
- **T045 sign-off:** the report status is "offline-verified, Databricks verification pending". The status change and the tick wait for T044 to be all `PASS`.
- **The two warns above:** the hard-link requirement for `--out`, and re-approval overwriting the approval file. Each needs a code change or a documented operator rule.
- **Not committed:** every F3 change is uncommitted in the working tree. Commit and deploy are the operator's decision.
- **Out-of-scope follow-up:** `specs/002-reliable-odoo-extractor/contracts/` still do not mention `--reconcile` or `--approve-snapshot` (report §6).
