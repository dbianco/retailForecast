# Runbook: broker restart

The broker is down or was restarted. `kcmd` is the alias of the [guide](../README.md#setup).

## Symptom

Producers cannot deliver: the adapter ends with exit code 1 and `events_unacknowledged` or `events_failed` above 0 in its
`Run summary`. Consumers log `broker error: _ALL_BROKERS_DOWN`. On the **Kafka lab** dashboard `retail_kafka_broker_up`
falls to 0 and the other broker panels have no data (absent, not 0). On a single broker everything stops; on a cluster
you would see offline or under-replicated partitions instead.

## Checks

1. `docker compose -f docker-compose.kafka.yml ps kafka` (running and healthy?).
2. After it is back: `kcmd kafka-topics --bootstrap-server kafka:29092 --describe --topic retail.sales.line.v1` (a leader and `Isr` for all 6 partitions).
3. Did the records survive? `kcmd kafka-get-offsets --bootstrap-server kafka:29092 --topic retail.sales.line.v1`: end offsets are the same as before the restart.
4. Did the consumer rejoin? `kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --describe --group retail-practice`.

## Logs

| Component | Command | Line that names the cause |
| --- | --- | --- |
| Practice consumer | `grep "broker error" tmp/kafka_lab/consumer-lab-a.log` | `broker error: _ALL_BROKERS_DOWN` |
| Broker | `docker compose -f docker-compose.kafka.yml logs --tail 100 kafka` | `Kafka Server started` when it is back |
| Adapter | the terminal, the `Run summary` JSON line | `"events_unacknowledged"` and `"outcome"` with a non-zero `exit_code` |

## Fix

```bash
docker compose -f docker-compose.kafka.yml start kafka        # wait until it is healthy (about 10 s)
docker compose -f docker-compose.kafka.yml ps kafka
```

The consumer reconnects by itself, rejoins the group and keeps its committed offsets; no reset is needed. A record the
producer had **acknowledged** before the outage is on the topic. A record it had not acknowledged was not written: the
producer must send it again (the adapter's summary counts them), and the lab's drill does not resend them, so they never
appear. If the broker does not start, do not delete its data directory.

## Escalate

To L2 when the broker does not become healthy within a few minutes. To L3 when partitions have no leader after the
restart, the data directory reports corruption, or acknowledged records are missing.

## Reproduce

```bash
make f21-broker-restart          # add WAIT=1 to pause while the broker is down and watch the dashboard
```

It publishes 30 records, stops the broker, tries 30 more (none acknowledged), starts it, publishes 30 and checks the
consumer committed exactly the 60 acknowledged.

## Leaves behind

60 valid records on `retail.sales.line.v1`. The broker is started again by the drill, also when it fails. Clean state,
which deletes **all** local topics: `docker compose -f docker-compose.kafka.yml down -v`, then `docker compose -f docker-compose.kafka.yml up -d --wait`, then `make f12-reset` if F12 has run.
