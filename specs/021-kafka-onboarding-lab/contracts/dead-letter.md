# Contract: dead-letter topic

Topic `retail.sales.line.v1.dlq`, 1 partition, replication 1, created by `create-topics` with `--if-not-exists`.

## Record written by the practice consumer

- Key and value: the original bytes, unchanged (a null value stays null).
- Headers: those of the original record, without any earlier `dlq.*` header, then:

| Header | Value (UTF-8) |
| --- | --- |
| `dlq.error` | the `decode_error` reason |
| `dlq.original.topic` | source topic |
| `dlq.original.partition` | integer |
| `dlq.original.offset` | integer |

The consumer waits for the acknowledgement. Without one it exits 1 and does not commit, so a crash between the write
and the commit can write the same record twice; readers treat the original coordinates as the identity.

## Record written by replay

Key, value and non-`dlq` headers of the dead-letter record, on the original partition of the source topic, plus
`dlq.replay.of: <original partition>:<original offset>`. Duplicate dead-letter entries for one identity are replayed
once per run.

## Difference from F12

F12 keeps a bad record as a row in `bronze_sales_stream` with `decode_error` and `raw_value`, and its offset advances.
The dead-letter topic is for consumers that have no such table. The guide describes when each is right, and that a real
dead-letter topic can hold personal data and needs the access rules of its source.
