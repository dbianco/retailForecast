# Research: Observability Core

Findings come from reading the repository. Items marked **not verified** have not been run.

## R1. Adapter endpoint

- **Decision**: JDK `com.sun.net.httpserver` plus `micrometer-registry-prometheus`, one path, `/actuator/prometheus`.
- **Rationale**: the adapter has `web-application-type: none` and owns its shutdown (`ShutdownCoordinator`, `halt`). A
  server started by `BackfillJob` changes neither, a busy port can be downgraded to a warning (FR-006), and no other
  endpoint can expose configuration.
- **Alternatives**: `spring-boot-starter-web` + actuator (the usual Spring shape, but adds Tomcat, a startup failure on a
  busy port and a second lifecycle); Pushgateway (out of scope).

## R2. A short-lived process

- **Decision**: the endpoint is on by default; linger is off by default; `make f13-backfill` sets a rate of 100 events/s
  and a 15 s linger (one day is about 4,500 events, 45 s).
- **Rationale**: a rate needs two scrapes with different values; an unlimited backfill ends within one interval. Default
  runs keep their duration.
- **Alternatives**: linger by default (changes every run); pacing only (the final count can be missed).

## R3. Reaching the broker from the exporter

- **Decision**: add listener `DOCKER` to `docker-compose.kafka.yml`, advertised as
  `host.docker.internal:${KAFKA_DOCKER_PORT:-9094}` and published on `127.0.0.1`.
- **Rationale**: the existing listeners advertise `localhost` or `kafka`, neither usable from another compose project.
  The stack still starts with F11 down.
- **Alternatives**: join the `retail-kafka` network as external (stack fails without F11); host networking (opt-in on
  Docker Desktop).

## R4. Containers reaching host ports

- **Decision**: `host.docker.internal` with `extra_hosts: host-gateway`, for the adapter scrape and the broker.
- **Rationale**: on Docker Desktop it reaches host loopback (**not verified here**; T001). On a Linux engine it does not,
  so the user sets `ADAPTER_METRICS_ADDRESS` and the Kafka publish address to the bridge IP.

## R5. Lag from F12 without changing it

- **Decision**: call `measure_lag`. Locally, leave `KAFKA_BOOTSTRAP_SERVERS` unset in the env passed to it and inject
  `offsets` that replaces the bootstrap server with the container address. Mount `src/` and the stream directory
  read-only.
- **Rationale**: `settings_from_env` treats any non-localhost broker as cloud and requires four secrets; `offsets` is
  already a parameter.
- **Alternatives**: add `host.docker.internal` to F12's local host list (changes F12 security rules).

## R6. Intervals and freshness

- **Decision**: local lag every 5 s; workspace lag every 60 s; reconciliation every 900 s; all configurable. A result
  expires after two intervals (local: at least 30 s), then its series are absent. Age is recomputed at each scrape from
  the newest timestamp; records waiting is the last measured value until it expires. A first measurement that takes longer than the
  expiry counts as failed, because the SDK can retry for minutes. Prometheus runs with a 15 s query lookback, so that an
  instant query never answers with an old value after a restart.
- **Rationale**: a value inside its interval is the current measurement; after that it is unknown (FR-009). In workspace
  mode the age can be overstated by up to one interval.
- **Alternatives**: query on every scrape (quota, and a stopped warehouse blocks the scrape).

## R7. Health view

- **Decision**: move the marked comparison into `v_sales_comparison_all`; build both F12's view and the health view on it.
- **Rationale**: `retail_can_see_region` uses `is_account_group_member`, which follows the querying user even inside a
  view, so a view over `v_sales_batch_vs_stream` returns nothing to the observer. `silver_sales` and
  `bronze_sales_stream` carry no row filter, so the unfiltered view is complete for its owner. The text between the
  comparison markers, which `make f12-reconcile` runs, stays in one place.
- **Note**: D1 says F12's view "stays untouched". Its definition changes; its rows, columns, filter and grant do not.

## R8. Observer credentials and grants

- **Not verified**: `01d` relies on `EXECUTE IMMEDIATE` accepting a string built with `||`. It parses with `sqlfluff`
  and has not run in a workspace (listed in `gates.md`).

- **Decision**: OAuth client id and secret of `retail-stream-observer` only (`DATABRICKS_HOST` + `DATABRICKS_CLIENT_ID` + `DATABRICKS_CLIENT_SECRET`). `DATABRICKS_TOKEN` is accepted by the Databricks SDK by default, but the F13 exporter **rejects it at startup** on the workspace path: a PAT belongs to a human user, not to the observer principal, and silently falling back to a PAT violates FR-016. `observability/local/compose.yml` only passes the three OAuth env vars to the exporter container (not `DATABRICKS_TOKEN`), and the exporter also reads its own process env and errors out if `DATABRICKS_TOKEN` is set alongside `LAG_SOURCE=workspace`. The one-shot grants in `01d`; `CAN USE` on the warehouse is a permission set in the UI or CLI, not SQL.
- **Rationale**: no long-lived personal token, and no silent SDK fallback to one. **Not verified** on Free Edition.

## R9. Webhook credentials

- **Decision**: fixed user `alertmanager`; `WEBHOOK_PASSWORD` from `.env`, given to Alertmanager as a compose secret
  read through `password_file`.
- **Rationale**: Alertmanager does not expand environment variables in its configuration.

## R10. Where `.env` lives

- **Decision**: `observability/local/.env` (ignored by the existing `.env` rule), with its own `.env.example`.
- **Rationale**: compose reads it automatically with the required command; the `odoo/` folder does the same. The adapter
  settings stay in the root `.env`.
- **Alternatives**: root `.env` needs `--env-file` in the command FR-001 fixes.

## R11. Configurable scrape target

- **Decision**: `prometheus.yml` uses `file_sd`; compose writes the target file from `ADAPTER_METRICS_PORT` with an inline
  `configs` entry.
- **Rationale**: Prometheus does not expand variables in scrape targets.
