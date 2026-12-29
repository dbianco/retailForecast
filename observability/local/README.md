# Local observability stack (F13)

Prometheus, Grafana, Alertmanager, a mock webhook receiver and a lag exporter, to watch the F11 adapter publish and the
F12 local ingest keep up. It needs no Databricks workspace. All ports are bound to `127.0.0.1`.

| Setting | Value |
| --- | --- |
| Scrape interval | 5 s |
| Evaluation interval | 5 s |
| Alert threshold | offset age above 300 s (no `for` pending time) |

## Run it

Prerequisites: those of F11 and F12 (Docker, JDK 21 for the adapter, a JDK 17, 21 or 25.0.3+ for local Spark, Python
3.11+ with `requirements-stream.txt`). The stack itself needs only Docker. Run everything from the repository root.

```bash
cp observability/local/.env.example observability/local/.env   # set GRAFANA_ADMIN_PASSWORD and WEBHOOK_PASSWORD
docker compose -f docker-compose.kafka.yml up -d --wait         # F11 broker and registry
make f12-local                                                  # F12 consumer, in its own terminal
docker compose -f observability/local/compose.yml up -d         # this stack
make f13-backfill                                               # one paced day (about a minute)
```

Open `http://localhost:3000`: the dashboard is the home page and needs no login. Publish rate and consumer offset age
are the two main panels; records waiting, reconciliation difference and collection status are cross-checks.

`make` calls `python`; pass `PYTHON=.venv/bin/python` if yours is elsewhere.

| Service | Address | Change with (`observability/local/.env`) |
| --- | --- | --- |
| Grafana | `http://localhost:3000` | `GRAFANA_PORT` |
| Prometheus | `http://127.0.0.1:9090` | `PROMETHEUS_PORT` |
| Alertmanager | `http://127.0.0.1:9093` | `ALERTMANAGER_PORT` |
| Adapter metrics | `http://127.0.0.1:9404/actuator/prometheus`, while the adapter runs | `ADAPTER_METRICS_PORT` |
| Broker for containers | `host.docker.internal:9094` | `KAFKA_DOCKER_PORT` (also in the shell for the F11 stack) |

Busy F11 ports: start the F11 stack with `KAFKA_PORT` or `SCHEMA_REGISTRY_PORT`, keep them exported for `make`, and
set `SCHEMA_REGISTRY_URL=http://127.0.0.1:<port>` for `make f12-local`.

`make f13-backfill` publishes to the local broker even when the root `.env` points at Confluent Cloud
(`scripts/run_adapter_local.sh`). It sends 2026-11-30 at 100 events/s and keeps the metrics endpoint up 15 s; set
`ADAPTER_FROM_DATE`, `ADAPTER_TO_DATE`, `ADAPTER_RATE_EVENTS_PER_SEC` or `ADAPTER_METRICS_LINGER_SECONDS` to change it.

After changing the exporter or the receiver, add `--build` to the `up` command.

## The alert demo

```bash
make f13-alert-demo                                              # about ten minutes
docker compose -f observability/local/compose.yml logs webhook   # firing and resolved notifications
```

With the consumer and the stack running, it publishes a day and waits until it is read, stops the consumer
(`pkill -f src/01b_stream_ingest.py`; the producer is never stopped), publishes unread events, waits six minutes, checks
that `retail_stream_lag_exceeds_5m` fired and reached the receiver, publishes again, restarts the consumer in the
background (log in `tmp/f13-consumer.log`; stop it with `pkill -f src/01b_stream_ingest.py`) and waits for the alert to
resolve. It fails at once when the consumer or the stack is not running, or when the root `.env` holds Confluent Cloud
settings.

**Interrupted?** Restart the consumer by hand: `make f12-local`.

**The alert also fires when nothing is published for 5 minutes**, because offset age is all it looks at. Records waiting
at 0 tells this idle case apart from a stopped consumer.

## Kafka lab dashboard (F21)

`make f21-monitoring` starts the stack above plus a lab exporter and a second dashboard, "Kafka lab" (broker health, lag
of the practice consumer group, publish rate from the broker's end offsets). `make f21-monitoring-down` removes them. See
[`docs/kafka/monitoring.md`](../../docs/kafka/monitoring.md) for each metric and what normal looks like, and
[`docs/kafka/README.md`](../../docs/kafka/README.md) for the lab.

## Optional extensions (F13b)

`OBSERVABILITY_EXT` selects what runs on top of the stack above: `none` (default), `local` or `datadog`. Set it on the
command or in `observability/local/.env` (a non-empty shell value wins). Running both extensions at once is not supported.

| Command | Does |
| --- | --- |
| `make f13b-up OBSERVABILITY_EXT=local` | the core plus Loki, Tempo, Alloy and the signals dashboard |
| `make f13b-up OBSERVABILITY_EXT=datadog` | the core plus a Datadog Agent and a lag publisher ([`../datadog/README.md`](../datadog/README.md); needs a paid account, not run) |
| `make f13b-up OBSERVABILITY_EXT=none` | back to the core; the extension's services are removed |
| `make f13b-down` | stops everything, extensions included |

After an extension, `docker compose ... up -d` on `compose.yml` alone needs `--remove-orphans`; the make targets add it.

### Logs and traces on a laptop (`local`)

With the F11 stack and `make f12-local` running and `.env` set as above:

```bash
make f13b-up OBSERVABILITY_EXT=local
OBSERVABILITY_EXT=local make f13-backfill
```

Open `http://localhost:3000/d/retail-signals`:

- **Adapter log stream**: the run's records, searchable within seconds and still there after the adapter exits.
- **Recent publish traces**: click a trace ID to fill the **Trace waterfall** (`sales.publish` with its child
  `sales.send`). Until you pick one, that panel shows "No data found in response" with an error badge.
- **Publish duration distribution**: a heatmap of `sales.publish`. At most one publish a second is traced, 500 a run.

The adapter only sends anything when it is started with the same `OBSERVABILITY_EXT`, through `make f13-backfill`,
`scripts/run_adapter_local.sh` or `./gradlew :pos-adapter:bootRun`. The first such run downloads the Java agent and checks
its SHA-256. Use the make targets for short runs: they keep the adapter up 15 s after a run.

Spans still queued when you stop the adapter (Ctrl-C) may be lost, and it warns about it; if it has to be halted after
the 28 s limit, they are lost silently. With Tempo down, publishing is unaffected and the agent logs a throttled error
about every ten seconds.

| Port (127.0.0.1) | Setting in `.env` | Default |
| --- | --- | --- |
| Tempo OTLP/HTTP | `TEMPO_OTLP_PORT` | 4318 |
| Datadog Agent traces | `DD_APM_PORT` | 8126 |

On Docker Desktop for macOS a container does not see what is appended to a mounted file while the writer keeps it open,
so the adapter renews its log file's modification time once a second while the file grows.

The log file is `tmp/observability/logs/adapter.log`. The configured secrets are masked in it; a value the adapter was
never given cannot be masked. Linux engines are not tested: the adapter sends spans to `127.0.0.1`, which works there,
and the Linux notes below apply to the metrics endpoint.

### What `datadog` sends off the machine

The adapter's two publish counters, its traces and its log lines (with local paths, host name and process ids), the two
lag gauges, and what the Agent collects by itself about the Docker virtual machine: CPU, load, memory, disk, I/O, file
handles, uptime, clock offset (it asks NTP servers) and host metadata. No container metrics: it has no access to the
container runtime. It may cost money while the Agent runs; `make f13b-down` stops it.

## Tests

```bash
pytest tests/observability
docker compose -f observability/local/compose.yml run --rm --no-deps --entrypoint promtool prometheus test rules /etc/prometheus/rules_test.yml
```

## What the values mean

A value that is unknown is absent, never zero. Offset age is now minus the broker timestamp of the newest record the
ingest has stored, so it also grows when nothing is published; records waiting tells that apart from a stopped
consumer. If the exporter cannot measure, `retail_lag_collect_success` is 0 and the panels show no data.

## Stop, and start again

```bash
docker compose -f observability/local/compose.yml down    # add -v to forget the history
docker compose -f docker-compose.kafka.yml down
```

Stop the stack after a demo, above all with `LAG_SOURCE=workspace`: it keeps the warehouse running. If the broker's
topic was lost (`down`, or the container was recreated), run `make f12-reset` before `make f12-local`.

## Linux engines (not tested)

Containers cannot reach ports bound to the host's loopback there. Bind both to the Docker bridge address instead:
`ADAPTER_METRICS_ADDRESS=172.17.0.1` for the adapter and `KAFKA_DOCKER_BIND=172.17.0.1` for the F11 stack.

## Workspace source (not run)

`specs/013-observability-core/quickstart.md`, section "Workspace".
