# Implement review — claude — 2026-12-22

verdict: PASS

## Summary
Reviewed the uncommitted work on `feature/F13-observability-core` (no commits beyond `main`; 22 modified and 30 new files outside the F13 spec folder, `.specify/` and `uv.lock`): it matches the tasks and contracts with no blocking defect, leaving five warnings (pytest 770 passed, 61 skipped, coverage 93.07%; 73 adapter tests, 0 failures, 1 skipped; ruff and sqlfluff clean; `promtool`, the live demo and the workspace path were not re-run).

## Findings
- category: correctness
  severity: warn
  detail: A custom `KAFKA_TOPIC_SALES` in the root `.env` splits the local stack. The adapter (`scripts/run_adapter_local.sh:14` keeps the setting) and the F12 consumer use it, but the exporter only gets the value from the shell or `observability/local/.env` (`observability/local/compose.yml:53`). `src/stream_lag_lib.py:67` then discards `status.json` for a topic mismatch, so offset age is absent, the alert cannot fire, and records waiting is computed on the default topic. `preflight_local` (`observability/local/alert_demo.py:204-234`) compares the stream directory but not the topic, so the demo fails only after its 300 s wait.
- category: correctness
  severity: warn
  detail: T028/T029 require "workspace path not available in this environment" when the workspace cannot be reached. `preflight_workspace` catches only `DemoError` (`observability/local/alert_demo.py:296`), while `Machine.output` (`observability/local/alert_demo.py:58-60`) lets `FileNotFoundError` (no `databricks` CLI, call at line 288) and `subprocess.TimeoutExpired` (CLI hung over 120 s) escape as tracebacks. Nothing is stopped at that point; only the message and handling are missing. The tests fake only a non-zero return code.
- category: drift
  severity: warn
  detail: T001 (W1) and `contracts/configuration.md` say the other root `.env` settings (`ADAPTER_*`) still apply to the local demo. `Demo.backfill` (`observability/local/alert_demo.py:127-128`) sets `ADAPTER_RATE_EVENTS_PER_SEC`, `ADAPTER_METRICS_LINGER_SECONDS`, `ADAPTER_FROM_DATE` and `ADAPTER_TO_DATE` in the process environment whenever the shell does not, which overrides values in the root `.env`. T017's "unless set" holds only for the shell.
- category: drift
  severity: warn
  detail: `observability/local/exporters/lag_exporter.py:102-103` reads `RECONCILIATION_CATALOG` and `RECONCILIATION_SCHEMA`, which are in no contract or `.env.example` and are not passed by `compose.yml`, so they cannot be set in the stack. The docstring at line 214 says `settings_from_env` validates them (it is `load_config`), and the workspace lag call at line 131 ignores them.
- category: test-coverage
  severity: warn
  detail: No test runs `scripts/run_adapter_local.sh` (T001 (6), W1): nothing checks that the six cloud keys are removed from the filtered copy, that other settings survive, or that the four key variables are unset. `tests/observability/test_alert_demo.py` only asserts the script's name. Likewise, no test rejects an invalid `ADAPTER_METRICS_ADDRESS` (`AdapterProperties.java:123-127`), whose error message also echoes the given value, unlike the port and linger messages.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
