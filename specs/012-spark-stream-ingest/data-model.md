# Data model

## `bronze_sales_stream`

One row per Kafka record. Columns: [stream table contract](./contracts/stream-table.md). Appended only.

## `v_sales_batch_vs_stream`

| Column | Type | Rule |
| --- | --- | --- |
| `business_date` | DATE | UTC date of `event_ts`; `sale_date` on the batch side |
| `store_id`, `product_id` | STRING | |
| `region` | STRING | from `dim_store`; null (unknown store) is visible to HQ only |
| `batch_units`, `stream_units` | BIGINT | 0 when the side has no row |
| `units_diff` | BIGINT | stream minus batch |
| `batch_net_revenue`, `stream_net_revenue` | DECIMAL(18,2) | stream: `sum(qty × unit_price × (1 − discount_pct))`, rounded after summing |
| `net_revenue_diff` | DECIMAL(18,2) | stream minus batch |
| `batch_rows` | BIGINT | source rows in `silver_sales` |
| `is_bad` | BOOLEAN | `units_diff <> 0 OR abs(net_revenue_diff) > 0.01 * batch_rows` |

Rules:

- Rows with `decode_error` are excluded.
- One record per `(basket_id, product_id)`: the lowest `(kafka_partition, kafka_offset)` of the pair.
- Only days with at least one stream event appear; on those days batch and stream are joined with a full outer join.
- An empty table gives an empty view (no comparable days).
- Filtered by `retail_can_see_region(region)`.
- The comparison (everything above except `region` and the filter) is one `SELECT` between `-- comparison:begin` and
  `-- comparison:end`, over `silver_sales` and `bronze_sales_stream`; the view wraps it with the `dim_store` join and the
  filter, and the local comparison runs the same text.

## `v_sales_stream_status`

One row per topic partition: `kafka_topic`, `kafka_partition`, `next_offset` (`max(kafka_offset) + 1`),
`newest_broker_timestamp`, `newest_ingested_at`, `decode_errors`, `timestamp_type`. HQ only.

## Ingest progress (local)

`./tmp/stream/status.json`, replaced atomically after each batch that reads data; fields in the
[lag contract](./contracts/lag.md).
