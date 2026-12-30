# Runbook: alert `retail_stream_lag_exceeds_5m`

The F13 alert: the newest record the F12 stream stored is more than 300 s old. The 300 s are this demo's choice, see
[monitoring.md](../monitoring.md). A stuck practice consumer **does not raise** this alert: it watches F12 only, and the
practice group is shown on the Kafka lab dashboard without an alert.

## Symptom

The alert fires in Alertmanager (`http://127.0.0.1:9093`) and reaches the mock receiver; the panel "Consumer offset age" on
the **Retail core (F13)** dashboard is above 300 s.

## Checks

1. Read the age together with the records waiting: `make f12-lag` prints `newest_record_age_seconds` and `records_waiting`.
   The age also grows when nothing is published, so `records_waiting` 0 means there is simply nothing new: no action.
2. Is the stream running? Look for the `make f12-local` process. `tmp/stream/status.json` is written only at start and after a batch that had rows, so an idle but healthy stream shows an old `updated_at`: compare it with `records_waiting` from step 1, and do not take an old value alone for a stopped stream.
3. Is something publishing? The adapter's publish rate panel, and `kcmd kafka-get-offsets --bootstrap-server kafka:29092 --topic retail.sales.line.v1` twice.
4. Are the records bad? `decode_error` rows in `bronze_sales_stream` mean the stream reads but stores them as bad: [poison-message](poison-message.md).

## Logs

| Component | Command | Line that names the cause |
| --- | --- | --- |
| F12 local stream | the terminal of `make f12-local`; `cat tmp/stream/status.json` | an exception, or `batch N done` lines that stopped |
| Lag exporter | `docker compose -f observability/local/compose.yml logs --tail 50 lag-exporter` | measurement errors; unknown values are absent, never 0 |
| Broker, Schema Registry | `docker compose -f docker-compose.kafka.yml logs --tail 100 kafka` (or `schema-registry`) | `ERROR` |

## Fix

If records are waiting and the stream is not running, start it: `make f12-local`. If it fails on a registry error, start
the Registry first ([registry-down](registry-down.md)). If nothing is publishing, resolve the publisher, not the stream.
The alert resolves by itself when the age falls below 300 s.

## Escalate

To L2 when the stream runs and `records_waiting` keeps growing. To L3 when the stream cannot start, the checkpoint looks
corrupt, or the exporter cannot read the broker while the broker is up.

## Reproduce

```bash
make f13-alert-demo              # about 10 minutes: the alert fires, reaches the receiver and resolves
```

## Leaves behind

Records published by the demo and its F12 local table. Clean state, which deletes **all** local topics:
`docker compose -f docker-compose.kafka.yml down -v`, then `docker compose -f docker-compose.kafka.yml up -d --wait`, then `make f12-reset`.
