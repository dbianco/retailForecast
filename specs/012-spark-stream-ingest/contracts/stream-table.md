# Contract: `bronze_sales_stream`

Same columns and types on the local and workspace paths. All columns are nullable.

| Column | Type | Source |
| --- | --- | --- |
| `store_id`, `product_id`, `basket_id` | STRING | event |
| `qty` | INT | event |
| `unit_price` | DECIMAL(10,2) | event |
| `discount_pct` | DECIMAL(5,4) | event |
| `event_ts` | TIMESTAMP | event, synthetic, UTC |
| `broker_timestamp` | TIMESTAMP | Kafka record timestamp |
| `timestamp_type` | INT | 1 = broker append time; 0 = producer create time (misconfigured topic) |
| `ingested_at` | TIMESTAMP | ingest clock |
| `kafka_topic` | STRING | |
| `kafka_partition` | INT | |
| `kafka_offset` | BIGINT | |
| `schema_id` | INT | registry id from the wire header; null if there is none |
| `decode_error` | STRING | null for a decoded record; otherwise a reason without secrets |
| `raw_value` | BINARY | the record value, only when `decode_error` is set |

`decode_error` reasons: `empty value`, `not registry encoded`, `unknown schema id`, `corrupt payload`,
`incompatible value`. Registry connection, authentication and server errors are never a reason: they fail the batch.

The contract fields are checked against `contracts/events/retail.sales.line.v1.avsc` by a unit test. A field added in a
later version is not stored until a column is added here.
