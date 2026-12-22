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
