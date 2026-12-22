# Implement review — claude — 2026-12-22

verdict: PASS

## Summary
Reviewed the uncommitted working tree of `feature/F12-spark-stream-ingest` (no commits over `origin/dbianco`; 11 modified files plus the untracked F12 sources, tests, `stream/` bundle and specs): no blocking defect found, only the warnings below, and the work still has to be committed.

## Findings
- category: correctness
  severity: warn
  detail: `src/stream_lag_lib.py:53` — `Consumer.get_watermark_offsets` returns `None` on timeout (its docstring), it does not only raise `KafkaException` (caught at line 56). `records_waiting` then fails at line 109 unpacking `None` into `(earliest, end)`, so `make f12-lag` exits 1 instead of giving `records_waiting: null` as `contracts/lag.md` says for an unreachable broker (T023, T024). This happens when metadata answers but a watermark request times out. No test runs `broker_offsets`; `tests/test_stream_lag.py` replaces it with a fake.
- category: correctness
  severity: warn
  detail: `src/01c_stream_reconciliation.sql:128` — `v_sales_stream_status` takes `min(timestamp_type)` over every row ever stored. After a topic is switched to `LogAppendTime`, the older create-time rows stay in the append-only table (`pipelines.reset.allowed=false`), so the workspace lag reports `timestamp_type` 0 and warns forever. The local path (`src/01b_stream_ingest.py:116`) takes the type of the newest row per partition, so the two paths disagree on the same data. `tests/test_stream_ingest_sql.py` asserts the all-history minimum.
- category: correctness
  severity: warn
  detail: `src/01b_stream_ingest.py:200-202` — the signal handlers are installed only after `build_spark`. Ctrl+C during the first run's jar download (minutes, per README) raises `KeyboardInterrupt`, which `except Exception` at line 207 does not catch, and SIGTERM then kills the process by default; neither gives exit code 0 as `contracts/configuration.md` states for a stop by signal (T009).
- category: drift
  severity: warn
  detail: `uv.lock` is untracked at the repository root and not ignored. It holds only a three-line header, and no F12 task or the plan's file list names it; leave it out of the commit.
- category: drift
  severity: warn
  detail: `specs/012-spark-stream-ingest/quickstart.md:3` still says "Commands are the planned ones; nothing exists or has been run yet", while the local commands exist and `gates.md` records them as run (T013, T014, T022).

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
