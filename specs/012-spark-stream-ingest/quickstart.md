# Quickstart: validating F12

Commands are the planned ones; nothing exists or has been run yet.

## Local (accepted path)

Prerequisites: Docker, Python 3.11+, JDK 17, 21 or 25.0.3+ in `JAVA_HOME`.

```bash
pip install -r requirements-stream.txt
docker compose -f docker-compose.kafka.yml up -d --wait
make f12-local                                  # terminal 1, stays running
ADAPTER_FROM_DATE=2026-11-26 ADAPTER_TO_DATE=2026-11-26 ./gradlew :pos-adapter:bootRun   # terminal 2
make f12-reconcile
make f12-lag
```

| Check | Do | Expected |
| --- | --- | --- |
| V1 (SC-001) | compare the table count with the adapter's run summary | equal |
| V2 (SC-002) | run with the ingest up; take `ingested_at - broker_timestamp` | under 60 s |
| V3 (SC-003) | `make f12-reconcile` after one full day | zero bad rows |
| V4 | replay the same day, reconcile | same totals |
| V5 (SC-004) | stop the ingest during a run, start it again | count of `(kafka_partition, kafka_offset)` equals the topic's records, no repeats |
| V6 | publish a non-Avro value and an unknown schema id | two rows with `decode_error`; ingest keeps running |
| V7 | `compose down`, `up`, start the ingest on the old checkpoint | exit 1 naming data loss; `make f12-reset` recovers |
| V8 | stop the registry, publish | exit 1, no `decode_error` rows, resumes after restart |
| V9 | alter one stored event in a copy, reconcile | that day, store and product are bad |
| V10 (FR-019) | `make f12-it` | integration test passes |
| V11 (SC-006) | search the logs for the secret values | none |
| V12 (SC-005) | on a clean copy of the working tree with an empty jar cache, follow only `README.md` | events counted within 15 minutes |

CI covers the view and the decoder rules: `pytest`.

## Workspace (NOT RUN)

Prerequisites: `stream_reconciliation` is run by the identity that runs `retail_daily` (owner of the schema,
`silver_sales` and `dim_store`), in `retail-hq` (others: see the [plan](./plan.md)); groups and F7 functions from the main bundle, a service principal with the grants in the
[plan](./plan.md), the secret scope and Confluent setup in [configuration](./contracts/configuration.md).

```bash
cd stream
databricks bundle deploy --var stream_service_principal=<application-id>
databricks bundle run retail_stream_pipeline --no-wait        # make f12-start-stream
databricks bundle run stream_reconciliation                   # once the table exists, as a retail-hq member
```

A deploy of a continuous pipeline may start it by itself (not verified).

### Running the daily batch (Free Edition)

Only one pipeline of a type can be active, so the batch refresh may not start while the stream runs.

```bash
databricks pipelines stop retail_stream_pipeline              # in stream/; make f12-stop-stream
(cd .. && databricks bundle run retail_daily)
databricks bundle run retail_stream_pipeline --no-wait        # make f12-start-stream
```

The restarted stream reads what was published meanwhile, as long as the topic still holds it (7 days by default).
Stop the stream when the demo ends: it uses the daily compute quota. If the daily job is unpaused, this stop and start is
a manual step around its schedule.

| Check | Expected |
| --- | --- |
| W1 | events in the table under 60 s after publication |
| W2 | the pipeline page shows it running and its last processed records |
| W3 | `retail_daily` succeeds with the stream stopped, and in a workspace where it never ran |
| W4 | after restart, no gap and no repeated `(kafka_partition, kafka_offset)` |
| W5 | a region user sees only their stores in `v_sales_batch_vs_stream` |
