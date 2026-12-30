# Kafka onboarding lab (F21)

A local lab on the F11 and F13 stacks for a new member of Kafka support: read this guide, run each command, break the
stack on purpose with a drill and fix it with a runbook. Everything runs on your machine, with Docker, Python 3.11+ and
no cloud account.

**Not run:** Confluent Cloud, a client's cluster and a Linux Docker engine (`NOT RUN`, see
[`specs/021-kafka-onboarding-lab/gates.md`](../../specs/021-kafka-onboarding-lab/gates.md)). Every threshold in these
documents is this demo's, not a recommendation for a client's cluster.

| Agenda topic of the onboarding session | Where |
| --- | --- |
| 1. Architecture and data flows | [Architecture and data flow](#architecture-and-data-flow) |
| 2. Core components | [Core concepts, with a command each](#core-concepts-with-a-command-each), [Group offsets and the F12 checkpoint](#group-offsets-and-the-f12-checkpoint) |
| 3. Monitoring and alerting | [Monitoring](#monitoring), [monitoring.md](monitoring.md), [stream lag alert runbook](runbooks/stream-lag-alert.md) |
| 4. L2/L3 troubleshooting: logs, stuck consumers, dead-letter queues | [Where the logs are](#where-the-logs-are), [Dead-letter topic and replay](#dead-letter-topic-and-replay), [stuck consumer](runbooks/stuck-consumer.md), [poison message](runbooks/poison-message.md), [Schema Registry down](runbooks/registry-down.md), [broker restart](runbooks/broker-restart.md) |
| 5. Runbooks and escalation | [runbooks/README.md](runbooks/README.md) (L1, L2, L3 table, escalation template) |
| 6. Follow-up questions | [Questions for the client](#questions-for-the-client), [Glossary](#glossary) |

## Setup

```bash
pip install -r requirements-kafka-lab.txt          # the lab scripts; Python 3.11+
docker compose -f docker-compose.kafka.yml up -d --wait   # broker, Schema Registry, topics (F11)
```

If a host port is busy, set `KAFKA_PORT` and `SCHEMA_REGISTRY_PORT` (for example `SCHEMA_REGISTRY_PORT=18081`) for every
command of the lab, including `docker compose`. The lab scripts connect to `127.0.0.1` only and ignore `.env`,
`KAFKA_BOOTSTRAP_SERVERS` and any key, so they cannot reach a cloud cluster by mistake.

The Kafka command line tools live inside the broker container. In this guide `kafka-topics`, `kafka-consumer-groups` and
`kafka-console-consumer` mean:

```bash
alias kcmd='docker compose -f docker-compose.kafka.yml exec -T kafka'
kcmd kafka-topics --bootstrap-server kafka:29092 --list
```

Publish one day of sales (about 4,000 events) with the adapter, which needs a JDK 17, 21 or 25.0.3+ (not 27):

```bash
ADAPTER_FROM_DATE=2026-11-30 ADAPTER_TO_DATE=2026-11-30 scripts/run_adapter_local.sh
```

## Architecture and data flow

```text
data/sales/*.csv
   |  F11 pos-adapter (Java): splits rows into basket lines, serializes Avro, key = basket_id
   v
retail.sales.line.v1 (6 partitions) -----+--> F12 local stream (Spark, checkpoint) --> bronze_sales_stream
   ^        | schema id                  |
   |        v                            +--> practice consumer (group retail-practice, F21) --> retail.sales.line.v1.dlq
   |   Schema Registry (subject retail.sales.line.v1-value)
   |
F14b forecast enrichment (optional) --> retail.sales.forecast.v1 (6 partitions)
```

- The **adapter** (`adapters/pos-adapter/`) publishes one event per product line of a synthetic basket, keyed by
  `basket_id`, so a basket always lands on one partition and keeps its order.
- The **topic** `retail.sales.line.v1` has 6 partitions and one replica (a single local broker). Its value is Avro in the
  Confluent wire format: a magic byte, a 4-byte schema id, then the payload. The schema is in `contracts/events/`.
- The **Schema Registry** maps the schema id to the schema. A consumer needs it to decode. It stores its own data in a
  Kafka topic, so it depends on the broker.
- The **F12 stream** (`make f12-local`) reads the topic with Spark Structured Streaming and keeps its position in a
  checkpoint, not in the broker.
- **F14b** (`ADAPTER_ENRICH_FORECAST=true`) adds a second topic, `retail.sales.forecast.v1`, with a forecast per store,
  product and day. It is described here and not extended by the lab.
- The **practice consumer** is part of this lab only. No data path depends on it.

## Core concepts, with a command each

**Topics.** A named, append-only log. List them and describe one:

```bash
kcmd kafka-topics --bootstrap-server kafka:29092 --list
kcmd kafka-topics --bootstrap-server kafka:29092 --describe --topic retail.sales.line.v1
```

You should see `retail.sales.line.v1`, `retail.sales.forecast.v1`, `retail.sales.line.v1.dlq` and the internal
`__consumer_offsets` and `_schemas` (the Schema Registry's own topic). The describe output has 6 partitions, `ReplicationFactor: 1` and the leader and in-sync replicas
(`Isr`) of each.

**Partitions.** Each partition is an ordered log with its own offsets. Order exists only inside a partition. The end
offset of each partition is how many records it has held:

```bash
kcmd kafka-get-offsets --bootstrap-server kafka:29092 --topic retail.sales.line.v1
```

The output is one `topic:partition:end-offset` line per partition.

**Producers.** The adapter is the producer. The default partitioner hashes the key, so equal `basket_id` values go to one
partition. Read a few records with their keys and partitions (the value is binary Avro, so it looks garbled):

```bash
kcmd kafka-console-consumer --bootstrap-server kafka:29092 --topic retail.sales.line.v1 --partition 0 --offset 0 \
  --max-messages 3 --property print.key=true --property print.partition=true --property print.offset=true \
  --property print.value=false --timeout-ms 10000
```

Every line is `Partition:0  Offset:n  <basket_id>`, for example `S01-20261130-0003`: one basket, several product lines, one
partition. The command leaves the value out on purpose: it is binary Avro and may hold data that does not belong in a
log (see [Where the logs are](#where-the-logs-are)).

**Schema Registry.**

```bash
curl -s http://127.0.0.1:${SCHEMA_REGISTRY_PORT:-8081}/subjects
curl -s http://127.0.0.1:${SCHEMA_REGISTRY_PORT:-8081}/subjects/retail.sales.line.v1-value/versions
```

The first shows `["retail.sales.line.v1-value"]`, the second `[1]`, the version numbers. Compatibility is `BACKWARD`.

**Consumers and consumer groups.** A consumer group shares the partitions of a topic among its members, and the broker
stores the group's committed offset per partition. The practice consumer is a member of `retail-practice`:

```bash
python scripts/kafka_group_consumer.py --idle-exit 20          # terminal 1: reads everything, then stops after 20 s idle
# if it stops with "cannot decode", a bad record is on the topic: see the dead-letter section below
kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --list
kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --describe --group retail-practice
```

While it runs, `list` shows `retail-practice` and `describe` shows one row per partition with `CURRENT-OFFSET`, `LOG-END-OFFSET`, `LAG`, a `CONSUMER-ID` and
the `CLIENT-ID` `lab-a`. **Lag** is the end offset minus the committed offset: records written and not yet read by this
group. After the consumer stops, the group has no active members but keeps its committed offsets, so lag keeps growing as
anything publishes.

**Rebalance.** When a member joins or leaves, the broker moves partitions between members. With the `range` assignor,
`lab-a` alone has partitions 0 to 5; with `lab-b` also running (`--client-id lab-b` in a second terminal) `lab-a` has 0, 1,
2 and `lab-b` has 3, 4, 5. When one of them stops the other gets all six again. The broker logs
`Preparing to rebalance group retail-practice`. The [stuck consumer runbook](runbooks/stuck-consumer.md) uses this.

## Group offsets and the F12 checkpoint

A consumer group keeps its position **on the broker** (committed offsets per partition), so `kafka-consumer-groups` can
list it, show its lag and reset it. The F12 stream does not use a group: Spark keeps the next offset to read in its
**checkpoint** under `tmp/stream/checkpoints/` and commits nothing to the broker. So:

```bash
kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --list
```

lists `retail-practice` (once it has run) and does **not** list the F12 stream, even while `make f12-local` is running.
To see how far the stream is, use `make f12-lag` (F12's lag reader, which compares the checkpoint with the broker's end
offsets) or the F13 dashboard. The consequence for support: a stuck stream cannot be found with the group tools, and
resetting a group's offsets does not move the stream. To make the stream re-read the topic, use `make f12-reset`.

## Where the logs are

On a real system a record is identified by topic, partition and offset, never by its key or value, which can hold personal
data or credentials. The lab follows that rule in every log it writes and it is the rule to keep.

| Component | Where | Command | What to search for |
| --- | --- | --- | --- |
| Adapter | the terminal of `scripts/run_adapter_local.sh` (JSON lines) | read the terminal, or add `2>&1 \| tee tmp/adapter.log` | `"level":"ERROR"` and the `Run summary` line: `"outcome":"done","exit_code":0` (1 delivery or data, 2 configuration) |
| Practice consumer | stderr and `tmp/kafka_lab/consumer-<client-id>.log` | `tail -n 50 tmp/kafka_lab/consumer-lab-a.log` | `stopping:`, `dead-letter written`, `assigned`, `broker error` |
| Broker | container log | `docker compose -f docker-compose.kafka.yml logs --tail 100 kafka` | `Preparing to rebalance group`, `ERROR` (a stopped broker writes no shutdown line: see the broker restart runbook) |
| Schema Registry | container log | `docker compose -f docker-compose.kafka.yml logs --tail 100 schema-registry` | `ERROR`, `Started`, `Shutting down` |
| F12 local stream | the terminal of `make f12-local` | read the terminal (`tmp/stream/status.json` holds only offsets and `updated_at`, no errors) | `stream failed:`; bad records are `decode_error` rows in `bronze_sales_stream`, not lines in a log |

The runbooks say which line identifies each failure. Add `--since 10m` to `docker compose logs` to limit the output.

## Single broker

The local stack has one broker, so some failures cannot be shown failing realistically. On a multi-broker cluster,
**under-replicated partitions** (a follower fell behind the in-sync set) and **offline partitions** (no leader) would
show a lost or slow broker while producers and consumers still work or stop. Here both are 0 when the broker is up and
absent when it is down. Plan the client questions around this.

## Monitoring

The F13 stack (Prometheus, Grafana, Alertmanager) watches the adapter and the F12 stream. F21 adds a second Grafana
dashboard titled **"Kafka lab"** (Dashboards, then "Kafka lab"; the home page stays "Retail core (F13)") with publish
rate from the broker's end offsets, lag per partition of `retail-practice`, group members, broker up, offline partitions
and under-replicated partitions:

```bash
cp observability/local/.env.example observability/local/.env   # set two passwords
make f21-monitoring            # the F13 stack plus the lab exporter
make f21-monitoring-down       # the F13 stack without it (the dashboard stays listed and shows no data)
```

[monitoring.md](monitoring.md) lists every metric of both dashboards with its meaning and normal value, and explains
the 300 s alert threshold. No new alert rule is added: the alert is still `retail_stream_lag_exceeds_5m` and a stuck
practice consumer does not raise it. The optional F13b extensions (Loki, Tempo, Datadog) are one more way to read logs and
traces; they are not needed here. `make f13b-up` replaces the lab override.

## Dead-letter topic and replay

A record the consumer cannot decode must not block a partition forever and must not vanish. The practice consumer
`scripts/kafka_group_consumer.py` has two modes:

- **Default**: the first undecodable record ends the process with exit code 1 and a log line with its topic, partition and
  offset. Nothing after it is committed, so the problem is visible and nothing is lost.
- **`--fail-on-decode`**: the record is copied to the topic `retail.sales.line.v1.dlq` (one partition) and the consumer goes
  on. The copy has the original key and value bytes (a null stays null) and these headers, added to the original ones:
  `dlq.error` (the reason, for example `corrupt payload`), `dlq.original.topic`, `dlq.original.partition` and
  `dlq.original.offset`. The offset is committed only after the broker acknowledged the copy. A crash between the two can
  write a record twice, so the original coordinates are its identity.

A Schema Registry failure is not a bad record: the consumer stops with exit code 1 and writes nothing to the dead-letter
topic in either mode.

Replay with `scripts/kafka_dlq_replay.py`, selecting by the original coordinates the logs show:

```bash
python scripts/kafka_dlq_replay.py --all
python scripts/kafka_dlq_replay.py --partition 2 --from-offset 5 --to-offset 7   # inclusive
python scripts/kafka_dlq_replay.py --all --again                                  # also records replayed before
```

Each record goes back to its original partition with the header `dlq.replay.of: <partition>:<offset>`; the command prints
`replayed=N skipped=M`. "Replayed before" is read from the source topic, so it resets with the topics.

Things to know:

- Replaying the same record twice **duplicates it** in the source topic, and F12 stores each copy. Fix the cause (the
  producer, a schema) before replaying. A replayed record that is still bad becomes a new dead-letter record.
- F12 handles bad records differently: `bronze_sales_stream` keeps them as rows with `decode_error` and `raw_value`, and
  the stream's offset moves on. That is right when a table is the place people look. A dead-letter topic is right for a
  consumer that has no such table, or when the bytes must go back to a topic after a fix.
- A real dead-letter topic can hold personal data. Give it the access rules of its source topic.
- A real replay tool keeps its own audit trail (who replayed what, when). This one scans the whole source topic, which is
  fine for a lab.

## Drills and runbooks

Four drills break the stack with one command each and print a normalized transcript that is compared with a committed
file under `docs/kafka/drills/`. Each has a runbook:

| Drill | Command | Runbook |
| --- | --- | --- |
| Stuck consumer | `make f21-stuck-consumer` | [stuck-consumer.md](runbooks/stuck-consumer.md) |
| Poison message | `make f21-poison-message` | [poison-message.md](runbooks/poison-message.md) |
| Schema Registry down | `make f21-registry-down` | [registry-down.md](runbooks/registry-down.md) |
| Broker restart | `make f21-broker-restart` | [broker-restart.md](runbooks/broker-restart.md) |

Add `WAIT=1` to pause before the fix and watch the dashboard. A drill needs a healthy stack, a group with no member and no
lag, and no other publisher; it says what to do otherwise (exit code 2). Each leaves records behind, stated in its runbook.
The alert has its own runbook, [stream-lag-alert.md](runbooks/stream-lag-alert.md).

## Glossary

- **Broker**: a Kafka server that stores partitions and serves producers and consumers.
- **Topic, partition, offset**: a named log; its ordered shards; a record's position in a shard.
- **Key**: the value that picks the partition (`basket_id` here).
- **Producer, consumer**: a client that writes, a client that reads.
- **Consumer group**: consumers that share a topic's partitions; the broker keeps one committed offset per partition.
- **Committed offset**: the next offset the group will read after a restart.
- **Lag**: end offset minus committed offset, per partition.
- **Rebalance**: the broker moves partitions between group members when one joins, leaves or is evicted.
- **Session timeout**: how long a member may be silent before the broker evicts it (10 s in the lab).
- **Schema Registry**: stores the Avro schemas; the schema id travels in each record.
- **Wire format**: magic byte, 4-byte schema id, Avro payload.
- **Dead-letter topic (DLQ)**: a topic that keeps records a consumer could not process, with the reason.
- **Poison message**: a record that fails every time it is read and blocks its partition.
- **In-sync replicas (ISR)**: replicas that are up to date with the leader.
- **Under-replicated partition**: fewer replicas in sync than assigned. **Offline partition**: no leader.
- **Checkpoint**: Spark's own record of how far the stream has read (F12).
- **Retention**: how long the broker keeps records, independent of who read them.

## Questions for the client

For the session, about their real environment (this lab cannot answer them):

1. **Cluster ownership**: who runs the clusters (the client, a managed service, a platform team)? Who patches and upgrades them? Which environments exist?
2. **Partition counts**: how are partition counts chosen, and can they change? What keys do producers use and how skewed are they?
3. **Alert thresholds**: which alerts exist (lag, offline partitions, under-replicated partitions, broker down), with what thresholds and who is paged? Why those values?
4. **Dead-letter policy**: which consumers have a dead-letter topic? Who reads it, how often, how long are records kept, and who may read their content?
5. **Replay rights**: who may replay or reset offsets, with what approval, and is every replay logged?
6. How are schema changes approved and which compatibility level is set?
7. Which consumer groups are business critical and what lag is acceptable for each?
8. What is the retention of each topic and what happens if a consumer is down for longer?
9. Where are the logs of brokers, registry and clients, and who may read them? Do they ever hold record values?
10. What do L1, L2 and L3 each do today, and what is the escalation path out of hours?
