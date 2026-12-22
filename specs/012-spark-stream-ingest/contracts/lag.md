# Contract: ingest lag (read by F13)

`make f12-lag` (local) or `make f12-lag SOURCE=workspace WAREHOUSE_ID=<id>` prints one JSON object. F13's sidecar calls the
same function in `src/stream_lag_lib.py`.

| Field | Meaning |
| --- | --- |
| `source` | `local` or `workspace` |
| `measured_at` | UTC time of this measurement |
| `newest_broker_timestamp` | broker time of the newest processed record; null if none |
| `newest_record_age_seconds` | `measured_at` minus the above; null if none |
| `records_waiting` | sum over partitions of broker end offset minus the stored next offset (earliest offset for a partition never read); null if the broker cannot be reached |
| `timestamp_type` | 1, or 0 with a warning |

Stored progress comes from `status.json` (`topic`, `next_offsets` by partition, `newest_broker_timestamp`,
`timestamp_type`, `updated_at`) locally and from `v_sales_stream_status` in the workspace. Both stay readable while the
ingest is stopped.

The age also grows when nothing is being published; `records_waiting` tells the two cases apart.
