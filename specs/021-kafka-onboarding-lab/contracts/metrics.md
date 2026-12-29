# Contract: lab metrics

Served by `kafka_lab_exporter.py` on `:9109/metrics` inside the compose network (no published port). Measured every
5 s in a background thread; a value that cannot be measured is absent, never 0.

| Metric | Labels | Normal on this stack | Absent when |
| --- | --- | --- | --- |
| `retail_kafka_broker_up` | | 1 (0 when metadata cannot be read) | exporter down |
| `retail_kafka_offline_partitions` | | 0 | broker down |
| `retail_kafka_under_replicated_partitions` | | 0 (single broker) | broker down |
| `retail_kafka_group_lag` | `group`, `partition` | 0 with a running consumer | group never committed, or broker down |
| `retail_kafka_group_members` | `group` | 1 while the consumer runs | broker down |
| `retail_kafka_topic_end_offsets_total` | `topic` | grows while anything publishes to the topic (sum of the end offsets of its partitions) | broker down |

The publish-rate panel of `kafka-lab.json` is `rate(retail_kafka_topic_end_offsets_total[1m])`, so it shows every record that reaches the topic, whoever publishes it (the adapter, a drill's Python producer, a replay). The adapter's own counter stays on `retail-core.json` and is not used here.

Scrape job `kafka-lab`. No alert rule is added.

`docs/kafka/monitoring.md` has one table row for every metric used by `retail-core.json` and `kafka-lab.json`
(including `up`), with its meaning and normal value, and the reason for the 300 s threshold. A test compares the two
sets of names.
