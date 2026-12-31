# Monitoring: what the dashboards show and what normal looks like

Two Grafana dashboards on the F13 stack, both on `http://localhost:3000` (no login):

- **"Retail core (F13)"**, the home page: the adapter's publish rate, how old the newest record stored by the F12 stream
  is, and checks on the measurement itself.
- **"Kafka lab"** (F21; open it from Dashboards): the broker, the group `retail-practice` and the topic's end offsets.
  Grafana always lists it, but its panels have no data unless the lab exporter runs: `make f21-monitoring` starts the
  exporter, `make f21-monitoring-down` removes it. `make f13b-up` replaces that override.

Every value below is **this demo's**: one local broker, one practice group, a synthetic publisher. They are not
recommendations for a client's cluster.

## Metrics

A value that cannot be measured is **absent** (the panel says "no data" or "unknown"), never 0. `Absent when` says when.

| Metric | Dashboard | Meaning | Normal here | Absent when |
| --- | --- | --- | --- | --- |
| `up` | Retail core, "Collection status" | 1 if Prometheus could scrape the target | 1 for `lag-exporter`; 1 for `pos-adapter` only while the adapter runs | the target is not configured |
| `retail_adapter_events_published_total` | Retail core, "Publish rate per minute" | events the adapter had acknowledged (a counter; the panel shows its rate) | rises while a backfill runs, flat otherwise | the adapter has not run since the stack started |
| `retail_stream_newest_record_age_seconds` | Retail core, "Consumer offset age" | now minus the broker timestamp of the newest record the F12 stream stored | below 300 s while data is published; **grows when nothing is published** | the lag measurement fails |
| `retail_stream_records_waiting` | Retail core, "Records waiting" | broker end offsets minus the stream's stored offsets | 0 when the stream is caught up | the lag measurement fails |
| `retail_reconciliation_units_delta` | Retail core, "Reconciliation difference" | sum of absolute unit differences between batch and stream | 0 | local lab: always (needs workspace observer credentials) |
| `retail_reconciliation_bad_rows` | Retail core, "Reconciliation difference" | rows that differ between stream and batch | 0 | local lab: always |
| `retail_lag_collect_success` | Retail core, "Collection status" | 1 if the last lag measurement worked | 1 | the exporter is down |
| `retail_reconciliation_collect_success` | Retail core, "Collection status" | 1 if the last reconciliation query worked | 1 where enabled | local lab: always |
| `retail_kafka_broker_up` | Kafka lab, "Broker up" | 1 if the exporter could read the broker's metadata | 1; 0 while the broker is down | the exporter is down or its result is older than 30 s |
| `retail_kafka_offline_partitions` | Kafka lab, "Offline partitions" | partitions without a leader | 0 | the broker is down |
| `retail_kafka_under_replicated_partitions` | Kafka lab, "Under-replicated partitions" | partitions with fewer in-sync replicas than replicas | 0, always: one broker has no followers | the broker is down |
| `retail_kafka_group_lag` | Kafka lab, "Group lag per partition" | end offset minus committed offset of `retail-practice`, per partition | 0 with a running consumer; grows when it is stuck or stopped, and a stopped group keeps its series | the group never committed, or the broker is down |
| `retail_kafka_group_members` | Kafka lab, "Group members" | active members of `retail-practice` | 1 while the consumer runs (2 during the rebalance part of the stuck consumer drill), 0 when stopped | the broker is down |
| `retail_kafka_topic_end_offsets_total` | Kafka lab, "Publish rate per minute" | sum of the end offsets of the topic's partitions (the panel shows its rate) | rises while anything publishes to the topic: the adapter, a drill, a replay | the broker is down |

The "Publish rate per minute" panel of the Kafka lab dashboard counts **every** record that reaches
`retail.sales.line.v1`; the one on "Retail core" counts only what the adapter acknowledged, so it stays flat during the
drills, which publish with a small Python producer.

## No alert is added

The only alert is `retail_stream_lag_exceeds_5m` (F13). The lab adds panels, not rules: lag of the practice group and the
broker panels are watched, not paged. A stuck practice consumer therefore does not raise an alert; see the
[stuck consumer runbook](runbooks/stuck-consumer.md) and the [alert runbook](runbooks/stream-lag-alert.md).

## Send the lab's logs to Datadog (optional)

Only with the F13b `datadog` extension and a Datadog account (`observability/datadog/README.md`). The Agent also tails
`tmp/observability/logs/kafka-lab*.log` as `service:kafka-lab`. Nothing creates those files: write the broker and
Registry lines and a drill's transcript into them yourself.

```bash
mkdir -p tmp/observability/logs
docker compose -f docker-compose.kafka.yml logs -f --no-color --since 1s kafka schema-registry \
  >> tmp/observability/logs/kafka-lab-broker.log &          # stop it with `kill %1` when done
make f21-stuck-consumer | tee -a tmp/observability/logs/kafka-lab-drill.log
```

In Datadog Logs, search `service:kafka-lab "Preparing to rebalance"` to see the group coordinator lines. The files hold
the lab's synthetic data only, but the lines carry host names and local ids. Write `DD_API_KEY` in `.env` without quotes.
Verified on a free account on 2026-12-31 for the `stuck-consumer` drill only.

## Why 300 s

F13 fixes the threshold and no earlier document gives a reason, so this is a statement of this demo's choice. F12 reads the
topic every 30 s, so 300 s is ten missed reads: well above the age during normal publishing, and short enough to show in a
ten-minute demo. The age also grows when nothing is published, which is why it is read together with
`retail_stream_records_waiting`. It is **not** a recommendation for a client's cluster: ask what they alert on and why
(guide, question 3).

## On a multi-broker cluster

This stack has one broker, so the two health panels never leave 0. On a cluster with several brokers and replication
factor above 1, `retail_kafka_under_replicated_partitions` above 0 would mean a follower fell behind or a broker is
gone, while producers and consumers still work; `retail_kafka_offline_partitions` above 0 would mean a partition has no
leader and its readers and writers fail. Neither can be shown failing realistically here.

Back to the [guide](README.md).
