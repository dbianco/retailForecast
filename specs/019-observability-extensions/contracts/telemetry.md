# Contract: adapter telemetry and the local views

## What `bootRun` adds

| | `none` | `local` | `datadog` |
| --- | --- | --- | --- |
| Java agent | none | OpenTelemetry 2.34.0 | `dd-java-agent` 1.70.0 |
| Log file `tmp/observability/logs/adapter.log`, masked | no | yes | yes |
| Spans `sales.publish`, `sales.send` | no-op | to `127.0.0.1:${TEMPO_OTLP_PORT}` (OTLP/HTTP) | to `127.0.0.1:${DD_APM_PORT}` |

OpenTelemetry agent: traces only (`otel.metrics.exporter=none`, `otel.logs.exporter=none`), propagators `none`,
`otel.service.name=pos-adapter`, resource keys `process.command_args` and `process.command_line` disabled, batch delay
500 ms. Both agents: automatic instrumentation off (research R2). Service name `pos-adapter`.

Run without the documented command (plain `java -jar` or an IDE): no agent, no file, same behaviour.

End of a run: a normal end waits up to the drain before exiting; after a stop request there is no wait, and one warning
says that spans not yet sent may be lost.

Guarantees: same records (no added headers), same counts, same exit codes and shutdown limit. A store that is down
changes none of these and is reported by the exporter's own throttled warning.

Before publishing: a missing or wrong agent jar fails the Gradle task with the file and the expected checksum.

## Local services

| Service | Published | Reads | Keeps |
| --- | --- | --- | --- |
| `alloy` | none | `tmp/observability/logs/` (read only) | positions volume |
| `loki` | none | from Alloy | volume |
| `tempo` | `127.0.0.1:${TEMPO_OTLP_PORT}` | OTLP from the adapter | volume |

## Dashboard `retail-signals.json` (local only)

| Panel | Source | Empty shows |
| --- | --- | --- |
| Adapter log stream | Loki `{service="pos-adapter"}` | no data |
| Recent publish traces | Tempo search; a row sets `trace_id` | no data |
| Trace waterfall | Tempo trace `${trace_id}` | pick a trace |
| Publish duration distribution | TraceQL `histogram_over_time(duration)` of `sales.publish` | no data |
