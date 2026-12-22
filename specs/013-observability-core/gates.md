# F13 gates

## Unverified items

Anything listed here was **not run**. A ticked task that names one of these does not mean it passed.

- T001 (e), workspace observer check (both views return rows; `v_sales_batch_vs_stream` returns none): **NOT RUN** (needs a workspace).
- US2 scenario 4, `make f13-alert-demo LAG_SOURCE=workspace` (T029): **NOT RUN**. Only tested with fakes.
- `make f13-backfill LAG_SOURCE=workspace` (Confluent Cloud): **NOT RUN**.
- US3 scenario 2, the reconciliation series against the comparison read as `retail-hq`: **NOT RUN**.
- Workspace lag through the exporter: **NOT RUN**.
- Creating the service principal `retail-stream-observer` and its OAuth secret on Free Edition: **NOT RUN**.
- `01c` and `01d` in a workspace, including `EXECUTE IMMEDIATE` with a string built with `||`: **NOT RUN** (the text parses with `sqlfluff`).
- Whether grants survive `CREATE OR REPLACE VIEW` in Unity Catalog (the documentation says to rerun `01d` after `01c`): **NOT RUN**.
- `databricks bundle validate` of `stream/` with the new variable and job (T035): **NOT RUN**, no profile was named by the owner. CI's `bundle-validate` covers it on the pull request when its token is set.
- Linux engine overrides (`ADAPTER_METRICS_ADDRESS`, `KAFKA_DOCKER_BIND`): **NOT RUN**.

## T001 smoke test (2026-12-22)

Docker 29.6.1, Docker Compose v5.3.0, macOS (Docker Desktop), JDK 21. Images: `prom/prometheus:v3.5.0`,
`prom/alertmanager:v0.28.1`, `python:3.11.13-slim` (receiver). Port 8081 was taken by another project, so the F11
stack ran with `SCHEMA_REGISTRY_PORT=18081`.

```bash
docker compose -f docker-compose.kafka.yml up -d --wait
docker compose -f observability/local/compose.yml up -d --build
ADAPTER_RATE_EVENTS_PER_SEC=100 ADAPTER_METRICS_LINGER_SECONDS=15 \
  ADAPTER_FROM_DATE=2026-11-30 ADAPTER_TO_DATE=2026-11-30 scripts/run_adapter_local.sh
```

| Check | Output | Verdict |
| --- | --- | --- |
| (a) two scrapes within 30 s show an increase of `retail_adapter_events_published_total` | Prometheus: 285, 713, 1143 at 5 s steps, up to 3958 = `events_published` of the run summary; exit 0 | PASS |
| (b) `amtool alert add` in `alertmanager` gives one line in `webhook` | `{"alertname": "smoke_test", "severity": "warning", "status": "firing", "value": "1", ...}` | PASS |
| (c) `python:3.11-slim` with `confluent-kafka==2.16.2` reads watermarks through `host.docker.internal:9094` | six partitions, `(0, 582)` to `(0, 709)` | PASS |
| (d) README values: scrape 5 s, evaluation 5 s, threshold 300 s | `tests/observability/test_observability_readme.py` | PASS (run with the test suite, below) |
| (e) workspace observer check | | NOT RUN |

## T018 quickstart V1, V2, V4, V6 (2026-12-22)

Local consumer (`src/01b_stream_ingest.py`, Python 3.11, JDK 21) and the five-service stack.

| Check | Observed | Verdict |
| --- | --- | --- |
| V1 `make f13-backfill`, open `http://localhost:3000` | dashboard already there as the home page, five panels; publish rate peak about 4,200 per minute, offset age falls to seconds | PASS |
| V2 after the adapter exits | publish history stays; age 55 s, then 75 s; records waiting 0; `up{job="pos-adapter"}` 0 | PASS |
| V4 stack and broker stopped, only the stack started, no workspace settings | starts; age still reported from `status.json`; records waiting and reconciliation absent | PASS (after the fix below) |
| V6 `make f13-backfill` with 9404 taken | `No metrics endpoint: cannot listen on 127.0.0.1:9404 (BindException)`; 3958 events published, `exit_code` 0 | PASS |
| Edge: no record ever ingested (empty stream directory), broker down | age and records waiting absent, `retail_lag_collect_success` 1 | PASS |
| Edge: ports busy | `GRAFANA_PORT=3001` and `PROMETHEUS_PORT=9095` move the services | PASS |

Found and fixed in V4: after a full stack restart an instant query answered with the values of before the restart (no
staleness marker was written while Prometheus was down). Prometheus now runs with `--query.lookback-delta=15s`, so the
dashboard's stat panels and the demo never read a value older than 15 s.

## T019 SC-001, time to both panels (2026-12-22)

The documented commands, from no containers, no volumes and an empty topic, with images, Gradle and Spark jars already
downloaded: `docker compose -f docker-compose.kafka.yml up -d --wait`, `make f12-local`,
`docker compose -f observability/local/compose.yml up -d`, `make f13-backfill`. Both main panels had data after **90 s**.
This was a scripted run by the implementer, not a new engineer reading the README; the 15 minute limit leaves room for
that and for first-time downloads, which were not timed. Verdict: PASS with that limit.

## T026 quickstart V3 and V5 (2026-12-22)

`make f13-alert-demo` with the local consumer and the stack running: exit 0, about 9 min 45 s. Times in UTC.

| Event | Time |
| --- | --- |
| Last ingested record (firing time minus the value) | about 20:05:57 |
| Consumer stopped (`pkill`) | about 20:06:10 |
| Firing notification in the receiver (`value` 300.606) | 20:10:57 |
| Consumer restarted, after a fresh publish | 20:14:20 |
| Resolved notification (`ends_at` 20:14:42) | 20:14:47 |

SC-002 (5 to 6 minutes after the last ingested record): 5 min 0.6 s, **PASS**. SC-003 (one command, ends with the
consumer running and the alert resolved): **PASS**. The alert resolved only after the restarted consumer had read the
events (about 25 s after the restart). V5 (no consumer running): failed at once with
`the local consumer is not running; start it with: make f12-local`, nothing published or waited: **PASS**.

## T038 V4 with no credentials (2026-12-22)

Exporter `/metrics` with no workspace settings: only the four local lag series; no reconciliation series: **PASS**. The
live checks above under "Unverified items" were not run.

## T040 final checks (2026-12-22)

| Check | Result |
| --- | --- |
| `ruff check .`, `sqlfluff lint src` | clean |
| `pytest --cov --cov-fail-under=80` | 763 passed, 61 skipped (Postgres and Spark tests without their services), coverage 93.07% |
| `./gradlew :pos-adapter:test --rerun-tasks` | 73 tests, 0 failures, 1 skipped |
| `promtool test rules` | SUCCESS |
| `make f12-reconcile` after the `01c` change | 1 comparable day, 480 rows, 0 bad rows |
| `databricks.yml`, `data/`, `src/pipeline/`, forecast code | unchanged |

**V7 (FR-015, SC-005): PASS.** Fake secrets were set for every secret setting (stack `.env`, and cloud keys in a
temporary root `.env`). None appeared in the exporter or adapter `/metrics`, the adapter output, the compose logs,
`git diff` or the untracked files. With `LAG_SOURCE=workspace` against an unreachable host the exporter logged its
failure with `client_secret=***`, and a request with a wrong password got 401.

Found and fixed in V7: the Databricks SDK retries an unreachable workspace for 5 minutes, and until the first attempt
ended the exporter exposed nothing, so the failure was invisible. A first attempt that outlasts its expiry (30 s
locally, two intervals otherwise) now counts as failed (`retail_lag_collect_success` 0), checked live at 135 s.
