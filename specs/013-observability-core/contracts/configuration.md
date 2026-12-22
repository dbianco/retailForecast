# Contract: configuration

## Stack, `observability/local/.env`

| Name | Default | Notes |
| --- | --- | --- |
| `GRAFANA_ADMIN_PASSWORD` | required | secret |
| `WEBHOOK_PASSWORD` | required | secret |
| `GRAFANA_PORT`, `PROMETHEUS_PORT`, `ALERTMANAGER_PORT` | 3000, 9090, 9093 | on `127.0.0.1` |
| `ADAPTER_METRICS_PORT` | 9404 | must match the adapter's |
| `KAFKA_DOCKER_PORT` | 9094 | must match the F11 stack's |
| `KAFKA_DOCKER_BIND` | `127.0.0.1` | read by `docker-compose.kafka.yml` (shell or root `.env`); the bridge address on a Linux engine |
| `KAFKA_TOPIC_SALES` | `retail.sales.line.v1` | |
| `STREAM_DIR_HOST` | `../../tmp/stream` | F12's stream directory, relative to the compose file |
| `LAG_SOURCE` | `local` | or `workspace` |
| `LAG_INTERVAL_SECONDS` | 5 local, 60 workspace | |
| `RECONCILIATION_INTERVAL_SECONDS` | 900 | |
| `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET`, `WAREHOUSE_ID` | none | observer principal OAuth client credentials; without them reconciliation is off |
| `DATABRICKS_TOKEN` | **rejected** | PAT auth is refused on the workspace path (FR-016 — the token must belong to the observer principal, not a user). The exporter exits 2 at startup if `LAG_SOURCE=workspace` and `DATABRICKS_TOKEN` is set, and `observability/local/compose.yml` does not pass this env var to the exporter container. |
| `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_API_KEY`, `KAFKA_API_SECRET`, `SCHEMA_REGISTRY_URL`, `SCHEMA_REGISTRY_API_KEY`, `SCHEMA_REGISTRY_API_SECRET` | none | workspace lag only, for records waiting |

Compose passes each service only the variables it needs. `LAG_SOURCE=workspace` without host, credentials and warehouse
is a configuration error: the exporter exits 2. `LAG_SOURCE=workspace` with `DATABRICKS_TOKEN` set is also a configuration error.

## Adapter, environment or root `.env`

| Name | Default | Notes |
| --- | --- | --- |
| `ADAPTER_METRICS_PORT` | 9404 | 0 disables; busy port warns and continues |
| `ADAPTER_METRICS_ADDRESS` | `127.0.0.1` | |
| `ADAPTER_METRICS_LINGER_SECONDS` | 0 | time the endpoint stays after the run; a stop signal ends it |

A value that is not valid exits 2, as other adapter settings do.

`scripts/run_adapter_local.sh` (the local demo) gives the adapter a copy of the root `.env` without
`KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_API_KEY`, `KAFKA_API_SECRET`, `SCHEMA_REGISTRY_URL`, `SCHEMA_REGISTRY_API_KEY` and
`SCHEMA_REGISTRY_API_SECRET`, and points it at the local stack; every other setting still applies and a variable set in
the shell still wins.
