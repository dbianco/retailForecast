# Research: Kafka Onboarding Lab

**Date**: 2026-12-29. "Observed" means run on 2026-12-29 on a throwaway copy of the F11 stack (`cp-kafka` and
`cp-schema-registry` 7.9.9, separate compose project and ports, removed afterwards) with `confluent-kafka` 2.16.2.
These were experiments, not tests of the feature, which does not exist yet.

## R1. Client and decoding

- **Decision**: Python with `confluent-kafka`; decode with F12's `stream_decode_lib.Decoder`.
- **Rationale**: it already separates the two cases the spec needs: a bad record returns `decode_error`
  (`empty value`, `not registry encoded`, `unknown schema id`, `corrupt payload`, `incompatible value`) and a Registry
  failure raises `RegistryError`. Importing it changes nothing in F12. Observed: with the Registry stopped a new
  decoder raised `RegistryError`; after the restart the same record decoded.
- **Alternatives**: `AvroDeserializer` (errors do not separate the two cases); a Java consumer (slower drills, more code).
- Client setting `broker.address.family=v4`: observed librdkafka logging `::1` connection failures without it.

## R2. Consumer group behaviour

- **Decision**: one group `retail-practice`, `range` assignor, fixed `client.id` per member, manual synchronous commit
  after each record, `session.timeout.ms=10000`.
- **Rationale**: observed with members `lab-a` and `lab-b`: `lab-a` alone got 0 to 5; with both, `lab-a` 0,1,2 and
  `lab-b` 3,4,5; after `lab-b` left, `lab-a` had all six again. So the rebalance output is deterministic. The broker log
  says `Preparing to rebalance group retail-practice`, which the runbook uses. Joining takes about 6 s.
- **Stuck consumer**: `--pause-after N` pauses the assigned partitions and keeps polling, so the member stays in the
  group while its lag grows. Observed: with five records per partition and a paused member,
  `kafka-consumer-groups --describe` showed lag 5 on each of the six partitions.
- **Alternative**: stop polling (the member is evicted after `max.poll.interval.ms`): slower, and it hides the case
  support finds harder, a consumer that looks alive.

## R3. Dead-letter and replay

- **Decision**: see [contracts/dead-letter.md](./contracts/dead-letter.md). Selection is by the original partition and
  offsets, the coordinates the logs and runbooks show. "Replayed before" is read from the source topic: a replayed
  record carries the header `dlq.replay.of`.
- **Rationale**: the answer lives on the broker, so it resets together with the topics. A local state file would keep
  stale offsets after `compose down`; committed offsets cannot describe a selection with holes.
- Replay writes to the original partition. librdkafka's default partitioner differs from the Java one the adapter uses,
  so partitioning by key could move a record.
- **Limit**: the scan reads the whole source topic. Fine at lab volume; the guide says a real replay tool keeps its own
  audit trail.

## R4. Drill determinism and starting state

- **Decision**: each drill first checks the group has no active member and that its lag is 0. A group that has committed offsets and still has lag makes the drill exit 2 with the command that consumes or resets it, so no record the walker's group has not read is ever skipped. A group that has never committed gets the current end offsets committed, because the records before the lab are not the lab's. It publishes its own fixed records to explicit partitions and prints a normalized transcript
  (no times, absolute offsets, member ids or ports), compared line by line with the committed file.
- **Rationale**: lag numbers then depend only on what the drill published, and bad records left by an earlier drill are
  behind the group. This settles the review warning about the starting state, and keeps SC-005 true: no drill skips a record.
- **No other producer**: the drill reads the source topic's end offsets twice, 3 s apart; if they differ, someone is publishing and it exits 2 saying so.

## R5. Publishing for the drills

- **Decision**: the drills publish with a small Python producer that serializes with the committed
  `contracts/events/retail.sales.line.v1.avsc`. The bytes are serialized before any service is stopped and sent raw.
- **Rationale**: the adapter needs the Registry at start (`RegistryPreflight`) and FR-023 forbids changing it. Raw
  bytes need no Registry, so spec scenario 3.3 holds as written. Observed: the adapter's schema and this file get the
  same schema id 1 and the subject keeps one version.
- **Alternative**: publish with the adapter before the stop (slow, thousands of records, needs a JDK).

## R6. Where the metrics come from

- **Decision**: a small exporter `kafka_lab_exporter.py` using `AdminClient` (topic metadata for leaders and in-sync
  replicas, committed and end offsets for group lag and the topic's end offsets), added by the override
  `compose.kafka-lab.yml`. The service reuses the F13 exporter image (`build: ./exporters`; its `requirements.txt` already has
  `confluent-kafka` and `prometheus-client`, so the Dockerfile does not change), mounts `exporters/kafka_lab_exporter.py`
  read-only and sets its own `command`, because the image copies only `lag_exporter.py`. It reaches the broker on the
  `DOCKER` listener, `host.docker.internal:${KAFKA_DOCKER_PORT:-9094}`, like the F13 exporter.
- **Rationale**: it follows the F13 rule that unknown is absent, is testable with a fake client, needs no new image and
  leaves `lag_exporter.py` and `compose.yml` as they are (an F13 test pins the five services).
- **Alternatives**: `danielqsj/kafka-exporter` (a third-party image, no offline-partition metric); a JMX agent on the
  broker (changes F11's broker).
- `prometheus.yml` gains `scrape_config_files: ["/etc/prometheus/scrape.d/*.yml"]`; only the override mounts a file
  there. Observed with `promtool check config` on `prom/prometheus:v3.5.0`: valid with an empty, a filled and a missing
  directory. Without the override the targets are the same as today.

## R7. Dashboard

- **Decision**: a second dashboard `kafka-lab.json` (publish rate from the broker's end offsets, group lag per partition, group members, broker up,
  offline and under-replicated partitions).
- **Rationale**: `test_the_dashboard_has_the_five_panels_with_the_main_ones_first` pins `retail-core.json`; SC-006
  requires it to pass unchanged. Both Grafana provisionings already load the whole folder.
- **Alternative**: add panels and edit that test (contradicts SC-006).
- **Where it is**: Grafana's home page stays `retail-core`. The guide and `monitoring.md` name the second dashboard (title
  "Kafka lab") and say to open it from Dashboards; a test checks that both name its title.
- **Publish rate**: the adapter's counter does not move during the drills, which publish with a Python producer, so the lab
  derives the rate from the broker's end offsets (`retail_kafka_topic_end_offsets_total`). The alternative, no new panel, was
  rejected: throughput during the stuck consumer and broker restart drills is part of what support watches.

## R8. Broker restart and Registry down

- **Decision**: `docker compose stop` and `start` of the one service, never `down`; restart in a `finally` block.
- **Rationale**: observed: after stop and start of the broker the topic held the same 3988 records and answered again
  in about 4 s; the Registry kept running. During the outage a send with `message.timeout.ms=5000` failed with
  `_MSG_TIMED_OUT`, and metadata calls with `_TRANSPORT`.
- Not yet observed: the exact broker shutdown and startup log lines; the implementation copies them from a real run.

## R9. Existing stacks

Observed: running `up -d --wait` with the extra topic command against a running stack created
`retail.sales.line.v1.dlq` and kept the other topics.

## R10. The 300 s threshold (for the monitoring document)

F13 fixes the value and no earlier document gives a reason, so the document states it as this demo's choice: F12 reads
every 30 s, so 300 s is ten missed reads, well above normal age while publishing and short enough to demonstrate. The
age also grows when nothing is published, so it is read together with records waiting. It is not a recommendation for a
client's cluster.
