# Offline implement review (round 3) — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
This review covers the uncommitted F3 work on `nsandrin-clean` against `HEAD` (`00f619b`) after repair round 2, the final repair round. There are 7 modified files (`README.md`, `odoo/odoo_extract.py`, `requirements-test.txt`, `src/01_generate_data.py`, `src/pipeline/crm_pipeline.sql`, `tests/odoo/conftest.py`, `tests/test_generator.py`) and the new tests `tests/odoo/test_reconcile.py` and `tests/pipeline/`. All 5 round-2 findings are fixed as reported, and every check passes. However, the round-2 fix for repeat approvals introduced one new blocking regression. A retried approval re-uploads the old `approved_at` kept in `--out`, and that can turn a `bypassed` snapshot `superseded` and backdate detections (FR-020). I reproduced this in DuckDB.

Offline checks I ran myself (Windows, `../work/f3-dev`, Python 3.11.18):
- `python -m ruff check .`: All checks passed (exit 0).
- `python -m sqlfluff lint src`: All Finished, no violations (exit 0).
- `python -m pytest -q --durations=5 --cov`: 306 passed in 38.02 s. Coverage is 100% for `odoo/odoo_client.py` (173 statements) and `odoo/odoo_extract.py` (404 statements).
- `python -m pytest -q tests/odoo/test_reconcile.py tests/pipeline`: 113 passed in 22.83 s. The report gives 22.31 s and 21.23 s (§2.3).
- A throwaway DuckDB repro outside the repository (`../work/f3-r3/repro_existing.py`). It drives the real `run_approve` with a fake uploader and the real `crm_pipeline.sql` through `tests/pipeline/pipeline_harness.py`. Its result is in finding 1.

### Earlier findings re-checked

| Earlier finding | State | Evidence |
|---|---|---|
| R1 codex blocking 1 / claude warn 2: snapshot publication could overwrite | Fixed (still) | `odoo/odoo_extract.py:379-428` `publish_new`: a per-writer `mkstemp` file, then `os.link`, and the temporary file is always removed. `run_reconcile` uploads with `overwrite=False` (`:453`). The round-1 tests still pass |
| R1 codex blocking 2: completeness rules | Fixed (still) | `crm_pipeline.sql:186-227`: distinct end rows, a strict `started_at` mask and `TRY_CAST` |
| R1 codex blocking 3: a late approval of a bypassed snapshot | Fixed for approvals that are written and uploaded in one run | `crm_pipeline.sql:391-407` `approval_order`. Finding 1 shows a path that gets around this rule |
| R1 warns: `run_start` once per run, approve error prefix, `decisions()`, tasks.md text | Fixed (still) | `odoo/odoo_extract.py:535-541` and `:579`. tasks.md T004, T038 and T042 text |
| R2 codex blocking 1 / claude warn 2: a repeat approval overwrote `approve_<id>.jsonl` | Fixed as stated | `odoo/odoo_extract.py:507-517`: `publish_new` plus `make_uploader(..., overwrite=False)`. `test_f10_replay_from_surviving_approval_files` and `test_approval_file_never_overwritten` pass. The "existing" branch at `:511-515` introduces finding 1 |
| R2 codex blocking 2: tied `approved_at` | Fixed | `crm_pipeline.sql:378-407`: the earliest `approved_at`, then the earliest `source_modified_at`, then the later snapshot wins (NULL counts as too late through `COALESCE(..., FALSE)`). `test_f10_tied_approval_times_follow_upload_order[both]` and `test_f10_fully_tied_approvals_later_snapshot_wins` pass. `bronze_odoo_snapshot_approvals.source_modified_at` was added (`:62`) |
| R2 claude warn 1: no `os.link` fallback | Fixed | `odoo/odoo_extract.py:369-376` and `:409-422`. The fallback runs on EPERM/ENOTSUP/EOPNOTSUPP/ENOSYS and on winerror 1 or 50. It uses exclusive create (`"xb"`) and removes only its own partial file. Other errors still fail. Documented in contracts/snapshot-files.md:35 and the README. Covered by `test_publish_without_hard_links*` |
| R2 codex warn: intermediate decisions only in selected scenarios | Fixed | `decisions(` appears 31 times in `tests/pipeline/test_crm_deletes.py`. It covers F-2, F-5, F-9, US2-5 empty, the sticky hold and A-2, in addition to F-10 and US2-6 |

I found no other regression. Every round-1 and round-2 test passes, and coverage is still 100%.

## Findings
- category: correctness
  severity: blocking
  detail: `odoo/odoo_extract.py:511-517` (`run_approve`, the `existing` branch; T029/T032/T035, FR-020, plan I3). This branch was introduced by repair round 2. When `--out` already holds `approve_<id>.jsonl`, the file is uploaded unchanged with its original `approved_at`, however long ago that was. A file is left there by any run whose upload failed. The pipeline orders approvals by `approved_at`, not by when they reached the volume (`crm_pipeline.sql:371-405`). A retry can therefore place a new approval before a later snapshot's approval that has already taken effect. That undoes a bypass, which the round-1 fix was meant to prevent.

  Reproduced in DuckDB with the real CLI function and SQL, F-10 fixture:
  1. Approve S2 at 2026-12-20 09:00. The upload fails and the run exits 1, but the local file stays.
  2. Approve S3 at 2026-12-24 09:15. This run exits 0, and the refresh gives S1 `superseded`, S2 `bypassed`, S3 `applied`. Every detection is dated 2026-12-24.
  3. Retry the S2 approval from the same `--out` at 2026-12-26. It exits 0 with `existing = true` and uploads `approved_at = 2026-12-20 09:00:00`. The next incremental refresh turns S2 `superseded`. Leads 1-72 are re-dated to 2026-12-17 and re-attributed to S2.

  Before round 2, the retry would have written a fresh time (2026-12-26), so the approval came too late and had no effect. The same branch contradicts two documents. data-model.md:49 says a repeat approval "orders approvals exactly as the refreshes before it did". README "Records deleted in Odoo" says "Approving a `bypassed` snapshot afterwards has no effect … the detection dates do not move". `test_approval_file_never_overwritten` (`tests/odoo/test_reconcile.py:595`) pins the 3-day-old time as the intended retry behaviour. No test combines a failed-upload retry with a later approval in between.

  Suggested fix: never publish an `approved_at` older than the upload. A local file that never reached the volume can safely be re-stamped with the current time, and `overwrite=False` still protects a copy that is already in the volume. Alternatively, order approvals by `source_modified_at` (the upload time) and keep `approved_at` for information only. Add a pipeline test for this exact sequence.
- category: drift
  severity: warn
  detail: `README.md:256` ("Future work", "Schedule the extract"). A full stop is missing: "instead of from a laptop A local disk is the safest `--out` there". This is a cosmetic slip from the repair-round-2 README edit.

## Checklist
- Tasks completed match tasks.md ticks: PASS. 42 of 45 are ticked. T042, T044 and T045 are open as implementation-report.md states, and the task text matches the code (T004 harness location noted in the report).
- Contracts honoured (CLI, events, data): FAIL. The `existing` approval path breaks the FR-020 guarantee that data-model.md §2/§4.5 and the README state (finding 1). The other contract changes match: `approval_result.approved_at`/`existing`, the tie rule, the hard-link fallback and `overwrite=False`.
- No secret leakage in code or logs: PASS. Every new error goes through `redact()`. Approve mode reads no `ODOO_*` setting. No credential reaches a file name, a URL or a subprocess.
- Blocking tasks have corresponding tests: FAIL. The approval-replay tests cover repeat approvals only when the first upload succeeded. The failed-upload retry with a later approval in between is untested, and its current behaviour is the defect.

## Pending work
- **Finding 1 (blocking):** fix the retried-approval path and add the regression test. Round 2 was described as the final repair round, so the coordinator or the project owner must decide how this gets fixed.
- **T042 timing:** the "new tests add under 10 s" criterion is not met. The 113 new extractor and pipeline tests took 22.83 s in my run, against 21.23-22.31 s in the report. Every other T042 criterion passes in my run: ruff, sqlfluff, 306 tests and 100% coverage. The no-network check (report §2.4) was not rerun. The project owner must accept about 22 s, or adopt parallel execution (`pytest-xdist`), which changes the T042 command.
- **T044 (operator, live Databricks):** V1-V8 in quickstart §4 have not been run, and `verification/databricks-run.md` is still the pending template. V6 must also record a refresh started during a concurrent snapshot upload (the R17 residual risk). T044 is also the first live run of the Databricks-only parts:
  - the SQL syntax: `TRANSLATE`/`TRY_CAST` under ANSI mode, `INTERVAL` arithmetic, temporary views;
  - the new `source_modified_at` column on `bronze_odoo_snapshot_approvals`, which may need a full refresh of that streaming table on an existing pipeline;
  - the Files API `overwrite=False` refusal, which the tests only fake.
- **T045 sign-off:** the report status is "offline-verified, Databricks verification pending". The status change and the tick wait for T044 to be all `PASS`, and for finding 1 to be resolved.
- **README typo** (warn finding 2).
- **Not committed:** every F3 change is uncommitted in the working tree. Commit and deploy are the operator's decision.
- **Out-of-scope follow-up:** `specs/002-reliable-odoo-extractor/contracts/` still does not mention `--reconcile` or `--approve-snapshot` (report §6).
