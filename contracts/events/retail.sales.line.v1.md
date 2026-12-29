# Event contract: `retail.sales.line.v1`

## Topic

| Item | Value |
| --- | --- |
| Topic | `retail.sales.line.v1` |
| Key | `basket_id` |
| Producer | [`adapters/pos-adapter/`](../../adapters/pos-adapter/README.md) |
| Schema (Avro) | [`retail.sales.line.v1.avsc`](retail.sales.line.v1.avsc) |
| Schema (JSON Schema copy) | [`retail.sales.line.v1.schema.json`](retail.sales.line.v1.schema.json) |

## Manual lineage step

**This step is maintained by hand. Unity Catalog does not record it automatically.**

`retail.sales.line.v1` → `workspace.retail_demo.bronze_sales_stream`

The step is run by `src/pipeline/retail_stream_pipeline.py` (the [`stream/`](../../stream/databricks.yml) bundle), using
`src/stream_ingest_lib.py` and `src/stream_decode_lib.py`. It has not been run in a workspace.

The local path (`src/01b_stream_ingest.py`) writes a Delta table outside Unity Catalog and leaves no lineage.

## What depends on that table

Views, all defined in `src/01c_stream_reconciliation.sql`:

- `v_sales_comparison_all`
- `v_sales_stream_status`
- `v_sales_batch_vs_stream`
- `v_stream_reconciliation_health`

No gold table, forecast or Databricks dashboard depends on it.

Programs that read those views, outside Unity Catalog's derived objects:

- `src/stream_lag_lib.py` reads `v_sales_stream_status` (the lag command and the F13 lag exporter in workspace mode).
- `observability/local/exporters/lag_exporter.py` reads `v_stream_reconciliation_health`.

Both feed the F13 local observability stack.

## Readers and writers outside the data path (F21 lab)

`scripts/kafka_group_consumer.py` (group `retail-practice`) reads this topic, and `scripts/kafka_dlq_replay.py` writes
replayed records back to it, with the header `dlq.replay.of`. Both belong to the local Kafka onboarding lab
(`docs/kafka/`), run on the local stack only, and feed no table. They add **no lineage step**; a replay duplicates
records, which F12 stores again.

## When to update

Update this document when the topic or the table `bronze_sales_stream` gains a consumer.
