# Gates: what was checked for F21 and what was not

Date of every check: 2026-12-29, macOS with Docker Desktop, on branch `feature/F21-kafka-onboarding-lab`.
`PASS` and `FAIL` are what was observed. Local stack: `cp-kafka` and `cp-schema-registry` 7.9.9 from `docker-compose.kafka.yml`.

**Environment of the runs.** Host port 8081 belongs to another project, so every command ran with
`SCHEMA_REGISTRY_PORT=18081` (and `SCHEMA_REGISTRY_URL=http://127.0.0.1:18081` for F12). The adapter and F12 ran on a JDK 21
(the default JDK 27 is not supported by F12); `requirements-stream.txt` was installed into the repository's `.venv`. Only
the containers of this repository's F11 and F13 stacks were started, stopped or removed.

## Local checks

| Gate | Result | Evidence |
| --- | --- | --- |
| G1 Automated tests of the lab (`pytest tests/kafka_onboarding`, no broker, Docker or network) | PASS | 129 tests (after the review fixes), including the link check of `docs/kafka/**/*.md` |
| G2 Existing F11 to F13 tests and lineage tests, no existing test edited | PASS | `pytest tests/observability tests/lineage` and the full suite: 1605 passed, 63 skipped, coverage 93.9 % (gate 80 %) |
| G3 `ruff check .` | PASS | no findings |
| G4 `sqlfluff lint src` | PASS | no findings (no SQL file changed) |
| G5 Dead-letter and replay on the real broker (T011): a raw bad value from `kafka-console-producer`; consumer without `--fail-on-decode` exits 1 naming partition and offset and stops there again; with it, the record is on `retail.sales.line.v1.dlq` with the four `dlq.*` headers; `--all` replays it, a second `--all` prints `replayed=0 skipped=1`, `--again` replays it again | PASS | commands run by hand; the byte comparison is part of G7 |
| G6 Guide (T015, SC-001): `scripts/run_adapter_local.sh` (3,958 events, no failure), then every command of `docs/kafka/README.md` in order | PASS | wording corrected where the first run differed (adapter log lines, `print.value=false`, `_schemas`); the group list shows `retail-practice` and not the F12 stream while `make f12-local` ran; rebalance 0,1,2 / 3,4,5 and the broker line `Preparing to rebalance group retail-practice` seen |
| G7 Drills (T020, SC-002, SC-004, SC-005, SC-008): the four `make f21-*` targets on a fresh stack (they wrote the expected files), then on the same stack, then a third time | PASS | 8 matches after the expected files were committed (4 + 4), and 4 more with `WAIT=1` (each matched); poison message: dead-letter and source copy byte identical for key and value; broker restart: 60 acknowledged, 60 committed; no line of `tmp/kafka_lab/*.log` holds a key, a value or `LAB-` |
| G8 Runbooks (T024): the commands and log searches of the four drill runbooks run on the stack, `WAIT=1` for stuck consumer, registry down and broker restart | PASS | each command and log line exists as written; lag back to 0 after the stuck consumer fix |
| G9 Prometheus configuration (T032): `promtool check config` with `prom/prometheus:v3.5.0` on the committed `prometheus.yml` | PASS | valid without a scrape directory; valid with an empty directory, with `scrape.d/kafka-lab.yml` and with the directory missing (copied into a temporary folder, because Docker cannot nest the file mount in a read-only mount) |
| G10 Monitoring (T032, SC-007): `make f21-monitoring`, both dashboards listed in Grafana, every `retail_kafka_*` series compared with the CLI | PASS | topic end offsets sum 375 in Prometheus and in `kafka-get-offsets`; lag 5 per partition while the consumer was paused and 0 after the fix; `retail_kafka_broker_up` 1, then 0 with the other broker series absent, then 1 during `WAIT=1 make f21-broker-restart`; 64 partitions with `Isr: 1` and the series for offline and under-replicated at 0. Group members were not compared with the CLI (the drill's own read showed 1 and 0) |
| G11 F13 alert unchanged (T032): `make f12-local` then `make f13-alert-demo` with the override running | PASS | "the alert fired, reached the receiver and resolved; the consumer is running" (about 10 minutes) |
| G12 Core stack as before after `make f21-monitoring-down` (T032) | PASS | targets `lag-exporter` and `pos-adapter` only; the "Kafka lab" dashboard stays listed and has no data (documented) |
| G13 Existing stack gets the topic (T036, FR-012): stack started from the base `docker-compose.kafka.yml`, 3,958 events published, then `up -d --wait` with the new file | PASS | `retail.sales.line.v1.dlq` created with 1 partition, the earlier topics and all 3,958 records kept |
| G14 F12 on a clean stack with the lab code in the tree (T036, SC-006): adapter, `make f12-local`, `make f12-reconcile`, `make f12-it` | PASS | 3,958 rows, 0 decode errors, 480 comparable rows, 0 bad rows; the integration test passed. This is not a side-by-side run on `dbianco`: nothing under `src/`, `adapters/` or the existing tests changed (`git diff`), which is the other half of the argument |

## NOT RUN

| Item | Why | What it needs |
| --- | --- | --- |
| Confluent Cloud | the lab scripts connect to `127.0.0.1` only and read no `.env`, so they cannot reach it | a cluster, a Schema Registry and keys, and lab scripts that accept an address (not built) |
| A client's cluster | none exists for this work; thresholds in the documents are this demo's | the client's environment and access rules |
| A Linux Docker engine | `host.docker.internal` for the exporter and Prometheus needs `host-gateway` and a reachable `DOCKER` listener (`observability/local/README.md`) | a Linux host |
| `make f13b-up` after `make f21-monitoring` | `f13b-up` was not run with the lab override in place; it replaces the override by design | a run of `make f13b-up OBSERVABILITY_EXT=local` and a look at the targets |
| Broker shutdown log line | `docker stop` of `cp-kafka` logged no shutdown line, so the broker-restart transcript has only the start line (`Kafka Server started`) and the consumer's `broker error: _ALL_BROKERS_DOWN` | a different stop method or a multi-broker cluster |
| A multi-broker cluster | the stack has one broker; under-replicated and offline partitions are never above 0 here | a cluster with replication factor above 1 |
