# Gates: Observability Extensions

The local gates were run on a macOS laptop with Docker Desktop. The unverified ones have not been run.

## Local (no account)

L1 to L7, L10 and L11 carry acceptance. L8 and L9 check the hosted path offline.

| Gate | Check | Status |
| --- | --- | --- |
| L1 | The redaction hook masks a substitute secret in a library record and a stack trace | PASS (2026-12-23): unit test (library record, key-values, stack trace); real app: a substitute secret in a startup error is `***` in the file and the console |
| L2 | Two spans reach Tempo through the OpenTelemetry agent and show as a waterfall | PASS (2026-12-23): two spans, waterfall filled by clicking a trace ID. Before a pick the panel shows an error badge (Tempo refuses an empty ID) |
| L3 | The duration distribution panel renders | PASS (2026-12-23): the heatmap renders (Grafana 12.1.1, Tempo 3.1.2); no fallback |
| L4 | A record is searchable within 15 s and remains after the adapter exits | PASS (2026-12-23): run summary seen 1.7 s after it was written, still there after exit. Needed `LogFileRefresh` (below) |
| L5 | Same event count and exit code with and without the extension | PASS (2026-12-23): 3958 published, 0 failed, exit 0 with `none`, `local`, Tempo stopped and `datadog` (LoggingWriter) |
| L6 | Tempo down: publishing unaffected, one warning | PASS with a difference (2026-12-23): publishing unaffected; the agent logged 7 throttled export errors in the run, not one |
| L7 | Back to `none`: the F13 core only, no Java agent, log file or agent download; the F13 alert demo passes as before | PASS (2026-12-23): `none` leaves the F13 services, dashboard and data source; no `-javaagent` (`jcmd`), log file or agent download; `make f13-alert-demo` fired at 313 s and resolved |
| L8 | `dd-java-agent` produces the two spans with integrations off, written to its log | PASS (2026-12-23): 51 `sales.publish` and 51 `sales.send`, no other span, no exception text, no record headers; no fallback needed |
| L9 | Agent drill: both totals collected, log lines and one trace reach the stand-in, nothing can leave | PASS (2026-12-23): totals collected as gauges (41 and 1), both log lines and the trace at the stand-in; an internal network reached neither 1.1.1.1 nor api.datadoghq.com; the running stack untouched |
| L10 | Logs and a publish trace seen within 15 minutes of starting the documentation (SC-001) | PASS with a limit (2026-12-23): logs and first trace 24 s after `make f13b-up`, with images already pulled; a cold download (about 1 GB of Alloy, Loki and Tempo images) was not timed |
| L11 | A wrong pinned agent checksum stops the run before publishing, naming the file and the expected value | PASS (2026-12-23): one character of the OpenTelemetry pin changed: the task failed naming the file, expected and actual value; topic offsets unchanged |

## Unverified (needs an account or a workspace)

| Gate | Check | Status |
| --- | --- | --- |
| D1 | Metrics, logs and traces of a run appear in Datadog; counter totals are complete | PARTIAL (2026-12-31, free account, site `datadoghq.com`): the adapter's log lines (`Run summary` with 3958 published, 0 failed) and the metric `retail.adapter.events.published` were found with `pup`; traces and the completeness of the totals were not checked. A first run was lost: the keys in `.env` had quotes around them and Datadog answered 403 (see the quotes note below) |
| D3 | Apply twice leaves one dashboard and one monitor; the API accepts `on_missing_data` | PARTIAL (2026-12-31): the first `make datadog-apply` created the dashboard and the monitor and the API accepted both; the second apply was not run |
| D4 | The monitor alerts within the 6-minute stop and resolves | PASS (2026-12-31, UTC-3): `OBSERVABILITY_EXT=datadog make f13-alert-demo` stopped the consumer at 10:10:54; the local alert fired at 10:14:15 (offset age 308 s) and resolved at 10:18:22 (37.7 s); the Datadog monitor was Triggered at 10:14:22 and Recovered at 10:19:22. It was Triggered again at 10:23:22 and stayed so, because nothing published afterwards and the offset age grows while the stream is idle (by design) |
| W1 | The export reaches Datadog from the workspace | NOT RUN (no workspace, no account) |
| W2 | Unconfigured export succeeds; the daily job is unaffected | NOT RUN (no workspace) |

Confluent Cloud: no step of this feature was run against it.

## Smoke slice (T001, 2026-12-23, throwaway code under `tmp/f13b-smoke/`)

- L1: a `StructuredLoggingJsonMembersCustomizer` with a `String` value processor masked a substitute secret in a library
  record's message, argument, key-value and `stack_trace` (Spring Boot 3.5.16).
- L2: agent 2.34.0 delivered a parent and child span to Tempo 3.1.2 with the R2 settings. Two changes: the resource key
  setting is `otel.resource.disabled.keys` (the `experimental` name did nothing), and Tempo's default
  `query_end_cutoff` of 30 s hides new traces, so `tempo.yaml` lowers it.
- L8: `dd-java-agent` 1.70.0 with the R2 settings and `DD_WRITER_TYPE=LoggingWriter` wrote exactly the two spans
  (names are the `resource` field), on JDK 27. No fallback was needed.

## Found while implementing

- **Docker Desktop and the log file.** A container saw nothing appended to the bind-mounted log until the adapter closed
  it, so records arrived only at exit. The adapter now renews the file's modification time each second while it grows
  (`LogFileRefresh`, extensions only). Not in the design documents.
- **Masking.** A processor over every value turned Spring's "leave this member out" marker into text and broke the JSON
  record. A value is now replaced only when it holds a secret, and the test parses each record.
- **Gradle.** The agent task is registered at the top level; it cannot be registered while `bootRun` is configured.
- **Agent hostname (tasks review TW2).** The Agent exits without one; `DD_HOSTNAME=retail-f13b-laptop` is set.
- **What the Agent collects (L9, TW2).** Besides the adapter: cpu, load, memory, disk, io, file_handle, uptime and ntp
  checks of the Docker VM, plus host metadata. Container checks load but report nothing (no runtime socket).
- **Drill payloads.** Traces arrive zstd-compressed; the stand-in decompresses them with the image's `libzstd`.
- **Datadog sites.** The site documentation also lists `us2.ddog-gov.com` and `uk1.datadoghq.com`; both are accepted.

## A request that reached Datadog (2026-12-23)

While checking the `dd-publisher` image (T041), it ran on a network with a route out, because the drill override then
confined only the Agent. It sent to `api.datadoghq.com` the all-zero placeholder key and the two lag gauges of the local
synthetic stream (at most two requests in 25 s). Datadog answered HTTP 403; nothing was accepted and no real key was
involved. The drill override now puts every service and the project's default network on internal networks, and a test
checks it. This is not a run of any D gate.

## A run against a free Datadog account (2026-12-31)

`make f13b-up OBSERVABILITY_EXT=datadog` and `make f13-backfill` ran against a free account on `datadoghq.com`; logs and
metrics arrived, so the free plan accepted them. The Agent's log from the failed first run showed `API Key invalid (403)`:
the values of `DD_API_KEY`, `DD_APP_KEY` and `DD_SITE` in `observability/local/.env` had been written between double
quotes. `ext.py` refuses a quoted `DD_SITE`, but a quoted key is passed on and Datadog rejects it; write the values
without quotes. A second source of logs, for the F21 Kafka lab, was added to `observability/datadog/agent/logs.yaml`
(`service:kafka-lab`, files `tmp/observability/logs/kafka-lab*.log`, written by hand, see `docs/kafka/monitoring.md`);
the `stuck-consumer` drill's broker, consumer and drill lines were found in Datadog with `pup`.
