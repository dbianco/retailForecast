# Implement review — claude — 2026-12-23

verdict: PASS
round: 1

## Summary
Reviewed the uncommitted F13b work on feature/F13b-F14b-optional-extensions (17 modified files plus the untracked F13b files): no blocking defect found, with a few warnings, one of which (the spec status test) keeps the full pytest run red until the status line is updated.

## Findings
- category: drift
  severity: warn
  detail: The full test run is not green (1 failed, 1446 passed, 63 skipped): `tests/test_spec_status.py::test_the_status_matches_the_tasks_and_the_gates[019-observability-extensions]` fails because `specs/019-observability-extensions/spec.md` still says `**Status**: Draft` while every task in tasks.md is ticked (T053 asks for the full pytest). `.sdlc-bot/README.md` "Spec status" leaves this line to the implement coordinator after both reviews pass; it must become `Completed (<date>), workspace gates pending` (gates.md holds NOT RUN lines) before commit, or CI fails.

- category: correctness
  severity: warn
  detail: By inspection (NOT RUN, gate D1). `observability/datadog/retail-full.json:19-24` computes "Publish rate per minute" as `monotonic_diff` over `...events.published{*}.rollup(max, 60)` (T036, FR-011). The counters are gauges that restart at 0 on each adapter run, so a run shorter than one rollup bucket gives a single point and no difference, and a second identical backfill gives a difference of 0 (for example 3958 to 3958). The first bucket of any run is never counted. research.md R5 assumes two samples give a rate, but the 60 s rollup merges them. The README's short-run flow would show an empty or zero rate while the totals are right.

- category: security
  severity: warn
  detail: In `local` mode `adapters/pos-adapter/build.gradle:124` sets only the generic `otel.exporter.otlp.endpoint`. `bootRun` inherits the shell, and a signal-specific `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` takes precedence over the generic setting, so spans (and any `OTEL_EXPORTER_OTLP_HEADERS`) could leave the machine, against US3 scenario 3. The `datadog` branch explicitly replaces `DD_TRACE_AGENT_URL` for the same reason. Set `otel.exporter.otlp.traces.endpoint` as well. Impact is small: the spans hold only the topic name and resource data.

- category: security
  severity: warn
  detail: Recorded in `specs/019-observability-extensions/gates.md`, "A request that reached Datadog": while T041 was checked, `dd-publisher` had a route out and sent an all-zero placeholder key and the two synthetic lag gauges to api.datadoghq.com (HTTP 403), against the tasks.md rule that no data is sent to an external service. No real key was involved, `drill/compose.drill.yml` now confines every service, and `test_the_drill_cannot_reach_outside_and_uses_a_placeholder_key` checks it. No code change needed; the owner of the run should know.

- category: drift
  severity: warn
  detail: FR-001 says any value other than none, local or datadog is refused. `make f13b-up` and `scripts/run_adapter_local.sh` do, but a direct `./gradlew :pos-adapter:bootRun` with a mistyped `OBSERVABILITY_EXT` runs silently without telemetry (`adapters/pos-adapter/build.gradle:76-77`), although observability/local/README.md lists it as a way to start the adapter with an extension.

- category: test-coverage
  severity: warn
  detail: T042 asks that the offset age be absent when `v_sales_stream_status` is missing or empty, and data-model.md `Job sample` covers the daily run's success and duration. That logic is in the notebook (`src/11_metrics_export.py:38-55`, `daily_run` and `newest_record`), which no test runs; `tests/observability/test_metrics_export.py` only feeds fake readers that already return None or a tuple. An error in the result-state or duration mapping would be seen only at gate W1.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
