# Runbook: Schema Registry down

Records cannot be decoded because the Registry does not answer. The records are fine. `kcmd` is the alias of the
[guide](../README.md#setup).

## Symptom

The practice consumer exits with code 1 and the log line `stopping: schema registry unavailable`. Lag grows on every
partition. **Nothing is sent to the dead-letter topic**: a Registry failure is not a bad record, in either mode.

Two cases:

- A consumer **started during the outage** fails at its first record. The drill uses this case, because it is the same
  every time.
- A consumer **already running** keeps decoding records of schemas it has cached and fails only on a record whose schema it
  does not have yet (a new schema version).

## Checks

1. Is the Registry up? `curl -s http://127.0.0.1:${SCHEMA_REGISTRY_PORT:-8081}/subjects` (a JSON list) and `docker compose -f docker-compose.kafka.yml ps schema-registry`.
2. Is the broker up? The Registry stores its data in a Kafka topic, so a broker outage also stops it: [broker-restart](broker-restart.md).
3. Did anything reach the dead-letter topic? `kcmd kafka-get-offsets --bootstrap-server kafka:29092 --topic retail.sales.line.v1.dlq` should not have grown.

## Logs

| Component | Command | Line that names the cause |
| --- | --- | --- |
| Practice consumer | `grep "schema registry unavailable" tmp/kafka_lab/consumer-lab-a.log` | `stopping: schema registry unavailable (schema registry request failed (ConnectError)) topic=... partition=2 offset=N` |
| Schema Registry | `docker compose -f docker-compose.kafka.yml logs --tail 100 schema-registry` | `ERROR`, or on start `Server started` |
| F12 local stream | the `make f12-local` terminal | the batch fails with a registry error and the stream stops: it does not store the records as bad |

## Fix

Start the Registry, wait until it answers, then start the consumer again; the unread records are consumed:

```bash
docker compose -f docker-compose.kafka.yml start schema-registry
curl -s http://127.0.0.1:${SCHEMA_REGISTRY_PORT:-8081}/subjects            # answers again
python scripts/kafka_group_consumer.py --fail-on-decode
kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --describe --group retail-practice    # LAG 0
```

There is nothing to replay. Do not reset offsets.

## Escalate

To L2 when the Registry does not start or answers errors other than a connection failure (a 5xx, an authentication
error). To L3 when its log shows the storage topic cannot be read, or when schemas appear to be missing.

## Reproduce

```bash
make f21-registry-down           # add WAIT=1 to pause before starting the Registry again
```

## Leaves behind

6 valid records on `retail.sales.line.v1`. The Registry is started again by the drill, also when it fails. Clean state,
which deletes **all** local topics: `docker compose -f docker-compose.kafka.yml down -v`, then `docker compose -f docker-compose.kafka.yml up -d --wait`, then `make f12-reset` if F12 has run.
