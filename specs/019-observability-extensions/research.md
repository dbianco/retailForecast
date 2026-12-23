# Research: Observability Extensions

Checked on 2026-12-23 against public documentation (read only, no project data sent) and the code of this branch.
"Gate" points to [gates.md](./gates.md): the documentation supports the choice, but nothing has run.

## R1. Log shipper: Grafana Alloy, reading a file

**Decision**: The adapter also writes its structured log to `tmp/observability/logs/adapter.log`
(`LOGGING_FILE_NAME`, `LOGGING_STRUCTURED_FORMAT_FILE=logstash`, set by `bootRun` only when an extension is on). Alloy
tails it (`local.file_match` + `loki.source.file`) and writes to Loki. Its positions are kept in a named volume.

**Rationale**: Promtail is end of life since 2026-03-02
([Grafana](https://grafana.com/docs/loki/latest/send-data/promtail/)). A file outlives the adapter process, so a
finished run is still there (FR-005) and `Runtime.halt` cannot lose records. Every record passes the console and file
encoder, which is the one place where masking is applied (R6).

**Alternatives**: the OpenTelemetry agent's log export (captures events before the encoder, so bypasses masking, and
loses the tail on halt); shipping the console through Docker's log driver (the adapter runs on the host).

## R2. Spans: written in the adapter with the OpenTelemetry API, exported by either Java agent

**Decision**: Add `io.opentelemetry:opentelemetry-api` (version from the Spring Boot BOM). A `PublishTracer` opens a
root span `sales.publish` (ends in the producer callback) with a child `sales.send` (the `producer.send` call). All
automatic instrumentation of both agents is off; only the API bridge is on:

- OpenTelemetry agent 2.34.0: `otel.instrumentation.common.default-enabled=false`,
  `otel.instrumentation.opentelemetry-api.enabled=true`, the form the
  [documentation](https://opentelemetry.io/docs/zero-code/java/agent/disable/) gives for manual spans only.
- `dd-java-agent` 1.70.0: `DD_TRACE_OTEL_ENABLED=true`
  ([documentation](https://docs.datadoghq.com/tracing/trace_collection/custom_instrumentation/java/otel/)),
  `DD_INTEGRATIONS_ENABLED=false`, `DD_JMXFETCH_ENABLED=false`, `DD_REMOTE_CONFIGURATION_ENABLED=false`,
  `DD_INSTRUMENTATION_TELEMETRY_ENABLED=false`, `DD_LOGS_INJECTION=false`.

Without an agent the API does nothing.

**Rationale**: the automatic Kafka instrumentation would (a) add trace headers to the published records, against
FR-016, and (b) record exception messages and stack traces in spans, which the existing masking does not cover
(FR-017). Removing both per agent needs two different add-ons (an extension jar for one, a trace interceptor for the
other) and still leaves unbounded span counts. Own spans carry only fixed fields, so there is nothing to scrub, and one
piece of code serves both paths.

**Departure from the entry**: it names the agents as the instrumentation; here they export spans the adapter creates.

**Bound** (edge case "very many publishes"): the first publish, then at most one traced publish per second and at most
500 per run. Both agents sample everything they are given. A one-day demo at 100 events/s gives about 60 traces.

**Gates**, both local and in the first task: the OpenTelemetry path (L2) and the `dd-java-agent` bridge with the other
integrations off (L8). L8 needs no account: `DD_WRITER_TYPE=LoggingWriter` prints the spans and sends nothing. It is
the main doubt, because `DD_INTEGRATIONS_ENABLED=false` may also switch off the OpenTelemetry API bridge.
**Fallback**: leave integrations at their default and switch off by name those that would act on the adapter, Kafka
first (`DD_INTEGRATION_KAFKA_ENABLED=false`), then run L8 again and check that there are no record headers, no span
other than the two and no exception text. If that cannot be met, the hosted path ships without traces, the gate records
it and the owner of the run decides.

## R3. Trace store and views

**Decision**: Tempo 3.1.2 in single-binary mode with local storage and a committed `tempo.yaml`; OTLP/HTTP on
`127.0.0.1:4318`. Grafana 12.1.1 (unchanged) gets a second dashboard, `retail-signals.json`, with a logs panel, a
table of recent traces whose rows set `trace_id`, a traces (waterfall) panel for that id, and a heatmap of
`{ name = "sales.publish" } | histogram_over_time(duration)`.

**Rationale**: TraceQL metrics are generally available in Tempo 3.0 and need no metrics-generator
([release notes](https://raw.githubusercontent.com/grafana/tempo/v3.1.2/docs/sources/tempo/release-notes/v3-0.md),
[functions](https://raw.githubusercontent.com/grafana/tempo/v3.1.2/docs/sources/tempo/metrics-from-traces/metrics-queries/functions.md)),
so Prometheus stays as F13 left it.

**Alternatives**: the metrics-generator with remote write into Prometheus (changes the core).

**Gates**: the heatmap renders with this Grafana and Tempo pair (L3). Fallback: a histogram panel over the durations of
the trace search table. A waterfall needs one click on a trace; that is use, not setup.

Image versions: Loki 3.7.11, Tempo 3.1.2, Alloy v1.23.0, Datadog Agent 7.87.0 (latest releases on 2026-12-23).

## R4. Selecting and stopping an extension

**Decision**: `OBSERVABILITY_EXT` (`none` default, `local`, `datadog`; the spec's `hosted` is `datadog`). Read from the
environment or make variable, else `observability/local/.env`. `observability/local/ext.py` validates it and runs
`docker compose -f compose.yml [-f compose.ext-<name>.yml] up -d --remove-orphans`. `compose.yml` is not edited.

**Rationale**: Compose profiles cannot be chosen by the value of an arbitrary variable, and override files can also add
mounts to Grafana. `--remove-orphans` removes the other extension's services (edge case). The local override gives
Grafana its own provisioning folder, dashboard folder and data volume (`GF_PATHS_PROVISIONING`, a separate
`grafana_data_ext`), so the data sources and dashboard never exist in the `none` Grafana
([provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)). The cost is one repeated
Prometheus data source file, checked by a test.

**Hosted mode also starts the F13 core** (review warning): `alert_demo.py` watches Prometheus and the mock receiver, so
US4 needs them. Hosted telemetry does not pass through Prometheus: the Agent reads the adapter, the log file and the
publisher reads F12 (FR-009). The extensions stay independent of each other (FR-003).

## R5. Hosted path: a Datadog Agent on the laptop (departure 1, accepted by the owner of this run)

**Decision**: a `datadog-agent` service receives traces from `dd-java-agent` on `127.0.0.1:8126`
(`DD_APM_NON_LOCAL_TRAFFIC=true` inside the container), tails the log file (`DD_LOGS_ENABLED=true`, a `type: file`
source with `start_position: beginning`) and scrapes the adapter's `/actuator/prometheus` with its OpenMetrics check.

**Counters and short runs**: the check runs every 5 s (`min_collection_interval: 5`, Prometheus's interval; the default
of 15 s equals the whole linger of `make f13-backfill`). The first sample of a counter is only a baseline, so the two
publish totals are collected **as gauges** (`type: gauge`): the first sample counts and the run's total is complete.
The dashboard shows the totals and derives the rate with `monotonic_diff` over one-minute buckets, so that widget is
empty for a run shorter than a minute and never counts a run's first minute; its title and a note beside it say so. A run with 15 s of
linger gives the Agent at least two samples, which complete the totals; a run started without the make target has no
linger and may give one sample or none. The README says to use the make target. If the check cannot override the type (L9 shows it), collect them as counters and state on
the dashboard that the first interval is missing.

The check's configuration is written by compose (`configs: content:`), as F13 does for Prometheus's target, because it
needs `ADAPTER_METRICS_PORT`; only `agent/logs.yaml` is a file.

**Why the entry does not hold**: the entry expects the Java library alone to ship metrics, logs and traces. The
documented setup sends traces to a running Agent
([Docker APM](https://docs.datadoghq.com/containers/docker/apm/),
[Java tracer](https://docs.datadoghq.com/tracing/trace_collection/library_config/java/)), and the adapter's two publish
counters are not something the library collects.
([file logs](https://docs.datadoghq.com/agent/logs/), [OpenMetrics](https://docs.datadoghq.com/integrations/openmetrics/))

**Direct log submission** (review warning; the spec's sentence that none is documented is wrong):
`DD_AGENTLESS_LOG_SUBMISSION_ENABLED` is documented on the Java tracer configuration page. Rejected:

- it takes log events inside the process, before the encoder, so the masking of R6 would not be shown to apply
  (FR-017);
- it needs `DD_API_KEY` inside the adapter process, which otherwise never holds it;
- the Agent is required anyway, so it saves nothing;
- `Runtime.halt` could cut off its last batch; a file cannot be cut off.

**Gates**: the Agent's side offline (L9, R13); what Datadog accepts and shows (D1).

## R6. Masking

**Decision**: one rule, as in `odoo/jsonlog.py` and `Settings.redact`: replace each configured secret value with `***`.
In the adapter a `StructuredLoggingJsonMembersCustomizer` (`logging.structured.json.customizer`, set by `bootRun` when
an extension is on) applies it to every string value of every record, including library records, the startup error of
`PosAdapterApplication` and stack traces. The secrets are the four of `Settings` plus the values of `DD_API_KEY` and
`DD_APP_KEY` if the process happens to have them.

**Rationale** (review warning): `Settings.redact` covers only two messages in `BackfillRunner`; library lines and the
startup message are unmasked today. Traces need no scrubber (R2). The publisher, apply step and export are Python and
print only fixed messages, the status code and the exception class, with their own keys replaced.

**Limit**: a value the process was never given cannot be masked. In local mode the adapter holds none of the four, so
US1 scenario 3 is shown with a substitute value in a test.

**Gate**: the customizer hook exists and sees library records in Spring Boot 3.5.16 (L1, first task). Fallback: a custom
`StructuredLogFormatter`.

## R7. Lifetime of a short run

**Decision**: the OpenTelemetry batch delay is 500 ms and the Datadog tracer flushes on its own short interval. When an
extension is on, `main` waits `TELEMETRY_DRAIN_SECONDS` (3 by default, capped at 5; 0 when off) after the job and
before `ShutdownCoordinator.finished`.

**Rationale**: the coordinator's hook calls `halt` as soon as the run is finished, which kills the agents' own shutdown
flush. A normal end therefore waits before `System.exit`.

**Order**: `finished(exitCode)` first, then the wait, then `System.exit`. `onShutdown` halts with 1 unless `finished`
arrives within 28 s of the signal, so waiting first would turn a clean stop at 26 s from exit 0 into exit 1. With the
exit code already handed over:

- normal end: the hook is not running yet, so the wait happens;
- signal during the run: the hook halts as soon as `finished` is called, with the run's code, exactly as today;
- signal during the wait: the hook halts at once with the run's code.

A stopped run therefore gets no drain. When a stop was requested and an extension is on, `main` skips the wait and,
before `finished`, logs one warning that spans not yet sent may be lost (the record reaches the log file). The
coordinator is not changed. The sequence lives in a small `RunEnding` class so that a test can run it: a stop whose run
finishes late, but within the limit, must halt with the run's code.

**Alternative**: the coordinator delays `halt` by what is left of the limit. It keeps the spans of a stopped run, but
changes the one shutdown class for at most the last 500 ms of spans.

Logs need no drain (R1). Loss on a normal end is reported by the agents' exporter warnings. At a forced halt (the run
did not finish within the limit) nothing is reported, and the README says so.

## R8. Lag to Datadog from the laptop (departure 2, accepted by the owner of this run)

**Decision**: `observability/datadog/publisher.py`, a compose service in the hosted override. It reuses the lag
exporter's image and `collect_lag` (mounted, so the F13 image is unchanged), calls F12's `measure_lag` with source
`local` every 15 s and posts `retail.stream.offset_age_seconds` and `retail.stream.records_waiting` as gauges to
`POST /api/v2/series` ([API](https://docs.datadoghq.com/api/latest/metrics/)). An unknown value is not sent.

**Why**: in the entry only the workspace task posts lag, so a local consumer stop would give the hosted monitor nothing
to evaluate. It is not a Prometheus bridge: it reads F12, not Prometheus or the exporter.

**Inputs** (review warning): `DD_API_KEY`, `DD_SITE`, `KAFKA_DOCKER_PORT`, `KAFKA_TOPIC_SALES` (a renamed topic would
otherwise be measured wrongly) and the stream folder `STREAM_DIR_HOST` mounted at `/stream`, as `compose.yml` gives the
lag exporter. No observer principal, warehouse or Confluent setting is passed to any service of the hosted override.

## R9. Hosted definitions and how they are applied

**Dashboard** `observability/datadog/retail-full.json` (review warning: what it shows): publish rate per minute,
published and failed totals, offset age with a 300 s marker, records waiting, the adapter's log stream (`logs_stream`)
and its traces (`trace_stream`), the last two as `list_stream` widgets ([list
widget](https://docs.datadoghq.com/dashboards/widgets/list/), [dashboards
API](https://docs.datadoghq.com/api/latest/dashboards/)). Lag queries do not fill gaps.

**Monitor** `monitor.json`, named `retail_stream_lag_exceeds_5m`:
`max(last_1m):max:retail.stream.offset_age_seconds{source:local} > 300`, `require_full_window: false`,
`on_missing_data: resolve` (unknown neither fires nor keeps firing), no `@` handle (FR-013)
([monitors API](https://docs.datadoghq.com/api/latest/monitors/)).

**6 minutes, not 7** (review warning): the entry and US4 win; SC-006's extra minute is dropped. `alert_demo.py` is
unchanged. The stored age is already counting when the consumer is stopped, so it passes 300 s at most about 5 minutes
into the stop, leaving a minute or more for ingestion and evaluation inside the 6-minute window (D4).

**Gate D3**: the API reference lists `on_missing_data` for some monitor types and the product page describes it for
metric monitors. If the API refuses it for this monitor, apply fails; FR-011 must then be met with another option,
chosen with an account at hand and recorded in the gates.

**Apply**: `make datadog-apply` runs `observability/datadog/apply.py` (standard library HTTP). It lists, matches the
dashboard by exact title and the monitor by exact name and tag `managed_by:retail-f13b`, then creates or updates. Two
matches: it changes nothing and exits 1. It needs `DD_API_KEY`, `DD_APP_KEY` and `DD_SITE`
([keys](https://docs.datadoghq.com/account_management/api-app-keys/)).

**Site check** (review warning): `DD_SITE` must be one of the documented sites, so a typo cannot send keys elsewhere.
One list in `src/datadog_site.py` (`datadoghq.com`, `us3.datadoghq.com`, `us5.datadoghq.com`, `datadoghq.eu`,
`ap1.datadoghq.com`, `ap2.datadoghq.com`, `ddog-gov.com`; compare with the site documentation when implementing) is
used by `ext.py` (which guards the Agent, started only through it), the publisher, apply and the export's `dd_site`.

**Departure**: the entry says plain `curl`; matching by name and testing with a stand-in need a script.

**Where keys are read**: only from `observability/local/.env`, the stack's ignored settings file (not the shell, not
the root `.env`). `ext.py` passes them to compose from that file, overriding any shell value.

**Adapter ports**: `scripts/run_adapter_local.sh` reads `OBSERVABILITY_EXT`, `TEMPO_OTLP_PORT` and `DD_APM_PORT` from the
same file (a non-empty shell value wins) and exports only those, never a key, so a changed port moves the service and
the adapter together. A plain `bootRun` takes them from the environment only.

## R10. Workspace export

**Decision**: `src/11_metrics_export.py` (notebook) over `src/metrics_export_lib.py` (pure), run by a **separate** job
`retail_metrics_export` in `databricks.yml`, schedule paused. It sends `retail.jobs.export_heartbeat`,
`retail.jobs.last_run_success` and `retail.jobs.last_run_duration_seconds` (the daily job, by id) and
`retail.jobs.stream_offset_age_seconds` (from `v_sales_stream_status`; absent if the view is missing or empty). Key from
secret scope `retail_observability`, key `dd_api_key`; no scope or key: it prints "not configured" and succeeds.

**Why the entry does not hold**: `src/09_*` is taken; F12 is a continuous pipeline in `stream/`, not a job that ends;
a task inside `retail_daily` would add its failure and duration to the daily run (FR-015); `curl` becomes standard
library HTTP. Records waiting is not sent: the workspace would need the broker's credentials.

**Gates**: Free Edition may not reach Datadog
([limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)); W1, W2.

## R11. Downloads

**Decision**: a Gradle task resolves `io.opentelemetry.javaagent:opentelemetry-javaagent:2.34.0` or
`com.datadoghq:dd-java-agent:1.70.0` from Maven Central into `build/agents/`, and checks a SHA-256 pinned in
`build.gradle`. `bootRun` depends on it only when an extension is on; a missing file or a mismatch fails before the
adapter starts. In `none` nothing is downloaded.

## R12. Pushgateway

Dropped (review warning). `docs/plan.md` names it in the summary table and F13's "Why", but the F13b scope has no work
for it, and the adapter already stays up to be read (`ADAPTER_METRICS_LINGER_SECONDS`). A task amends the two mentions.

## R13. Testing the Agent path without an account

**Decision**: two layers. Automated (pytest, no Docker): the definitions agree with the adapter (log path, scrape port,
path, interval, counter names) and the service gets only what [contracts/hosted.md](./contracts/hosted.md) lists. By
hand (`make f13b-agent-drill`, Docker only): the pinned Agent with the committed configuration and a placeholder key, on
a network marked `internal`, so nothing can reach Datadog. A stand-in on that network takes the name
`host.docker.internal`, serves sample counters, receives the Agent's intake and posts one sample trace to port 8126.
Intake settings: `DD_DD_URL`, `DD_APM_DD_URL`, `DD_LOGS_CONFIG_LOGS_DD_URL`, `DD_LOGS_CONFIG_LOGS_NO_SSL`,
`DD_LOGS_CONFIG_FORCE_USE_HTTP`, `DD_LOGS_CONFIG_USE_COMPRESSION=false`. These names have not been checked against the
documentation or run; the drill is what confirms them.

**It can show**: the configuration loads; the check collects both totals and under which names (`agent check
openmetrics`); the log lines reach the intake as written; a trace is accepted and forwarded. **It cannot show**: that
Datadog accepts or displays any of it, or that the dashboard and monitor queries match (D1, D3, D4).

**Alternative**: the same Agent with normal networking and an invalid key. It would send data outside the machine.
