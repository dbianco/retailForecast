# Runbook: poison message

One record cannot be decoded and the consumer cannot get past it. `kcmd` is the alias of the
[guide](../README.md#setup).

## Symptom

Lag stays above 0 on **one** partition while the others reach 0. The practice consumer stops with exit code 1 and starts
again at the same record. Its log says `stopping: cannot decode` with a reason:

| Reason | Meaning |
| --- | --- |
| `corrupt payload` | the bytes are not valid for the writer schema (truncated, garbage) |
| `not registry encoded` | no magic byte, or too short: not written with the Registry wire format |
| `unknown schema id` | the Registry has no schema with that id |
| `empty value` | a null or empty value |
| `incompatible value` | decodes, but a field has the wrong type or range |

## Checks

1. Which partition and offset? `grep "cannot decode" tmp/kafka_lab/consumer-lab-a.log | tail -n 1`
2. Lag per partition: `kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --describe --group retail-practice`. The stuck partition's `CURRENT-OFFSET` equals the offset in the log line.
3. Is the Registry up? A Registry failure is **not** a poison message: see [registry-down](registry-down.md).
4. How many bad records? Run with `--fail-on-decode` (Fix) and count the dead-letter records.

## Logs

| Component | Command | Line that names the cause |
| --- | --- | --- |
| Practice consumer | `grep "cannot decode" tmp/kafka_lab/consumer-lab-a.log` | `stopping: cannot decode topic=retail.sales.line.v1 partition=2 offset=N reason=corrupt payload` |
| Practice consumer, dead-letter mode | `grep "dead-letter written" tmp/kafka_lab/consumer-lab-a.log` | `dead-letter written topic=... partition=2 offset=N reason=corrupt payload` |
| F12 local stream | the `make f12-local` terminal (`tmp/stream/status.json` has only offsets and `updated_at`) | bad records are rows with `decode_error` in `bronze_sales_stream`; the terminal shows `stream failed:` only when the query itself failed |

Record a bad record by topic, partition and offset. Never copy its key or value into a ticket: it can hold personal data.

## Fix

Fix the **cause** first (the producer that wrote it, the schema), then move the record out of the way and replay it:

```bash
python scripts/kafka_group_consumer.py --fail-on-decode      # dead-letters bad records and goes on
kcmd kafka-console-consumer --bootstrap-server kafka:29092 --topic retail.sales.line.v1.dlq --from-beginning \
  --property print.headers=true --property print.value=false --timeout-ms 10000   # reason and original coordinates
python scripts/kafka_dlq_replay.py --partition 2 --from-offset N --to-offset N     # after the cause is fixed
```

A record that is still bad comes back to the dead-letter topic with new coordinates, and replaying a record twice
duplicates it on the source topic (F12 stores each copy). The dead-letter record has the original key and value bytes,
and the headers `dlq.error`, `dlq.original.topic`, `dlq.original.partition` and `dlq.original.offset`.

## Escalate

To L2 when the reason is `unknown schema id` or `incompatible value` (a schema or producer problem). To L3 and the
producer's owner when more than a handful of records are dead-lettered, or the same reason keeps coming. Replay needs the
replay rights agreed with the client.

## Reproduce

```bash
make f21-poison-message          # add WAIT=1 to pause before the fix
```

It publishes 3 good, 1 truncated and 2 good records to partition 2, shows the consumer blocked twice, dead-letters the
record, compares its bytes, replays it and dead-letters it again because it is still bad.

## Leaves behind

5 good and 2 bad records on `retail.sales.line.v1` and 2 on `retail.sales.line.v1.dlq` for each run (the bad records
also show as `decode_error` rows in F12's local table). Clean state, which deletes **all** local topics:
`docker compose -f docker-compose.kafka.yml down -v`, then `docker compose -f docker-compose.kafka.yml up -d --wait`, then `make f12-reset` if F12 has run.
