# Contract: selecting an extension

`OBSERVABILITY_EXT` = `none` (default) | `local` | `datadog`. A non-empty environment or make variable wins over
`observability/local/.env`.

| Command | Does |
| --- | --- |
| `make f13b-up [OBSERVABILITY_EXT=…]` | validate, then `docker compose … up -d --remove-orphans` with the matching files |
| `make f13b-down` | stop all services of the project, both extensions included |
| `make f13-backfill`, `make f13-alert-demo` | unchanged commands; the selection is honoured by the adapter wrapper |
| `make datadog-apply` | create or update the hosted dashboard and monitor |
| `make f13b-agent-drill` | offline check of the Agent against a local stand-in |

The F13 command `docker compose -f observability/local/compose.yml up -d` still gives the core; after an extension, add
`--remove-orphans` or use `make f13b-up OBSERVABILITY_EXT=none`.

Exit codes: 0 done, 1 failure, 2 configuration (unknown value: the message lists the three; `datadog` with an unknown
`DD_SITE` or without `DD_API_KEY` in `observability/local/.env`: the message names it, and nothing is started or sent).

| Setting (`observability/local/.env`) | Used by | Default |
| --- | --- | --- |
| `OBSERVABILITY_EXT` | all | `none` |
| `TEMPO_OTLP_PORT` | local service and adapter wrapper | 4318 |
| `DD_APM_PORT` | datadog service and adapter wrapper | 8126 |
| `ADAPTER_METRICS_PORT`, `KAFKA_DOCKER_PORT`, `KAFKA_TOPIC_SALES`, `STREAM_DIR_HOST` (from F13) | datadog services too | as F13 |
| `DD_API_KEY` (secret) | datadog, apply | none |
| `DD_APP_KEY` (secret) | apply only | none |
| `DD_SITE` | datadog, apply | `datadoghq.com` |

`scripts/run_adapter_local.sh` reads `OBSERVABILITY_EXT`, `TEMPO_OTLP_PORT` and `DD_APM_PORT` from this file (a non-empty
shell value wins) and passes no key to the adapter.

| Adapter setting | Meaning |
| --- | --- |
| `TELEMETRY_DRAIN_SECONDS` | wait after a normal end when an extension is on, after the exit code is handed to the coordinator; 3, at most 5; none after a stop request |
