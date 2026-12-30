# Offline implement review — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
This review covers the uncommitted F3 work in the `nsandrin-clean` working tree against `HEAD` (`00f619b`). There are 7 modified files: `README.md`, `odoo/odoo_extract.py`, `requirements-test.txt`, `src/01_generate_data.py`, `src/pipeline/crm_pipeline.sql`, `tests/odoo/conftest.py` and `tests/test_generator.py`. There are also new tests in `tests/odoo/test_reconcile.py` and `tests/pipeline/`. The extractor, the pipeline SQL and the tests match tasks.md and the four contracts, and I found no blocking defect by inspection. There are six warn-level findings. Three of them are doc or task-text drift.

Offline checks I ran myself (Windows, `../work/f3-dev`, Python 3.11.18):
- `python -m ruff check .`: All checks passed (exit 0).
- `python -m sqlfluff lint src`: All Finished, no violations (exit 0).
- `python -m pytest -q --durations=5 --cov`: 284 passed in 30.21 s. Coverage is 100% for `odoo/odoo_client.py` (173 statements) and `odoo/odoo_extract.py` (372 statements).
- `python -m pytest -q tests/odoo/test_reconcile.py tests/pipeline`: 91 passed in 17.17 s. This confirms the T042 timing gap that implementation-report.md §2.3 reports.

What I checked by inspection and found consistent with data-model.md:
- Completeness is judged per file and over all files (§4.1).
- `uploaded_at` comes from files that are complete on their own.
- Out-of-order snapshots are excluded before `seq`.
- The frozen threshold uses the predecessor's ids, or `first_write` for `seq = 1` (§4.2).
- The sticky hold uses running `MAX` windows. `D(m)` is the highest `seq` that is not held. The status mapping follows §4.5.
- `crm_deleted_ids` uses only the `applied` snapshot, and records listed by any later complete snapshot stay protected (§5.1).
- The audit streak logic (`last_seen_before`, `detected_at`, `restored_*`) matches §5.2.

## Findings
- category: correctness
  severity: warn
  detail: `odoo/odoo_extract.py:510` and `:525`. When an approve upload fails, `_main_approve` wraps the result's error, which already reads `"<Type>: <message>"`, in `RuntimeError(...)`. Line 525 then formats it again as `"{type(error).__name__}: {error}"`. As a result, `run_summary.error` reads `RuntimeError: FakeUploadError: simulated upload failure` rather than the plain error that F2 and reconcile runs emit. contracts/log-events.md says `run_summary.error` is "as F2". This is cosmetic, and no secret is involved, because the inner text is already redacted.
- category: correctness
  severity: warn
  detail: `odoo/odoo_extract.py:381-383` (`write_snapshot`, T019, contracts/snapshot-files.md "A published file is never overwritten"). The no-overwrite guard is a `path.exists()` check followed by `os.replace(tmp, path)`. On both Windows and POSIX, `os.replace` silently replaces a file that appears between the check and the call. `test_never_overwrite_file_appearing_during_write` covers only a file that appears before the second check. The window is tiny, since two runs would have to share the same run stamp. An exclusive link, or an `O_EXCL` create of the final name, would make the guarantee hold unconditionally.
- category: drift
  severity: warn
  detail: contracts/log-events.md "`run_start` (INFO, once)" against `odoo/odoo_extract.py:469`. In reconcile mode, `OdooClient()` is built before `run_start` is logged. A missing or invalid `ODOO_*` configuration therefore logs only `run_summary`, and `tests/odoo/test_reconcile.py:357` asserts exactly `["run_summary"]`. This mirrors F2 (`odoo_extract.py:580`), so it is consistent behaviour. However, the F3 contract states `run_start` unconditionally and does not note the exception.
- category: drift
  severity: warn
  detail: T004 asks for the DuckDB harness in `tests/pipeline/conftest.py`. It is in `tests/pipeline/pipeline_harness.py`, and `conftest.py` holds only the fixtures. implementation-report.md §1 documents and justifies this (the `conftest` module names collide). The behaviour matches T004, but the task text was not updated.
- category: drift
  severity: warn
  detail: T038 (tasks.md:172) says an incremental run's `run_start` contains no `mode`. F2 already emits `mode: "incremental"|"full"` in `run_start` (`odoo/odoo_extract.py:582`, an unchanged line). `test_fr010_incremental_unchanged` (`tests/odoo/test_reconcile.py:529-540`) correctly pins the F2 field set, including `mode`. The code and test are right and the task text is wrong. implementation-report.md does not list this deviation.
- category: drift
  severity: warn
  detail: The T042 progress note at tasks.md:189 is stale. It says the suite takes 32.7 s and that the new tests add "about 21 s" (pipeline about 19 s). implementation-report.md §2.3, written after the harness speed-up, reports 17.32 s / 17.37 s for the 91 new tests. My rerun measured 17.17 s for those tests and 30.21 s for the full suite. The note should be brought in line with the report when T042 is decided.

## Checklist
- Tasks completed match tasks.md ticks: PASS. 42 of 45 are ticked. T042, T044 and T045 are open, as implementation-report.md states. Every ticked task has matching code or tests, apart from the documented T004 file location.
- Contracts honoured (CLI, events, data): PASS. CLI argument rules, exit codes, module constants, snapshot and approval file format and paths, `snapshot_result`/`approval_result`/`run_summary` fields, and pipeline table columns, comments and expectation all match. Warn-level nits are above.
- No secret leakage in code or logs: PASS. Errors pass through `redact()`. `test_fr007_retry_and_auth` asserts that the API key is absent from stderr. Approve mode builds no Odoo client and reads no `ODOO_*` setting.
- Blocking tasks have corresponding tests: PASS. Every quickstart §3 scenario id named in T010–T038 has a test, including F-1 to F-10, F-7b, F-8b and A-1 to A-4. The 284 tests pass with 100% coverage and no network.

## Pending work
- **T042 timing:** the open item is "new tests add under 10 s". They take 17.17 s in my run, against 17.3 s reported. Every other T042 criterion passes: ruff, sqlfluff, 284 tests, ≥ 80% coverage (100%) and no network calls. The project owner must decide whether to accept the budget or adopt parallel execution (`pytest-xdist`), which would change the T042 command. The tasks.md:189 note also needs updating (see Findings).
- **T044 (operator, live Databricks):** V1–V8 from quickstart §4 have not been run. `verification/databricks-run.md` is still the pending template. V6 must also record one refresh started during a concurrent snapshot upload, which is the R17 residual risk. This is also the first check that the Lakeflow-only syntax works in Databricks: `CREATE TEMPORARY VIEW`, `INTERVAL` arithmetic, the column list on `deleted_crm_records`, and a temporary view reading a materialized view. DuckDB does not exercise any of these.
- **T045 sign-off:** the report is written with the status "offline-verified, Databricks verification pending". The final status change waits for T044 to be all `PASS`.
- **Not committed:** every F3 change is uncommitted in the working tree. Committing and deploying are the operator's decision.
- **Out-of-scope follow-up:** implementation-report.md §6 records that `specs/002-reliable-odoo-extractor/contracts/` do not yet mention `--reconcile` or `--approve-snapshot`.
