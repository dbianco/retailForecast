# Contract: metrics

## Adapter, `GET /actuator/prometheus`

| Metric | Type | Meaning |
| --- | --- | --- |
| `retail_adapter_events_published_total` | counter | acknowledged by the broker, this process |
| `retail_adapter_events_failed_total` | counter | failed deliveries, this process |

Other paths answer 404. No labels carry configuration.

## Exporter, `GET /metrics` (port 9108 inside the compose network)

A series is absent when its value is unknown. `source` is `local` or `workspace`.

| Metric | Labels | Meaning |
| --- | --- | --- |
| `retail_stream_newest_record_age_seconds` | `source` | offset age |
| `retail_stream_records_waiting` | `source` | broker end offsets minus stored offsets |
| `retail_lag_collect_success` | `source` | 1 if the last lag measurement worked, else 0 |
| `retail_lag_last_success_timestamp_seconds` | `source` | time of the last good one |
| `retail_reconciliation_bad_rows` | | sum of `bad_row_count` |
| `retail_reconciliation_units_delta` | | sum of `total_units_delta` |
| `retail_reconciliation_net_revenue_delta` | | sum of `total_net_revenue_delta` |
| `retail_reconciliation_missing_in_stream_rows` | | sum of `missing_in_stream_count` |
| `retail_reconciliation_days` | | dates compared |
| `retail_reconciliation_collect_success` | | as above; absent without workspace credentials |

## Dashboard panels (`retail-core.json`)

| Panel | Query | No data shows |
| --- | --- | --- |
| Publish rate per minute (main) | `rate(retail_adapter_events_published_total[1m]) * 60` | no data |
| Consumer offset age (main) | `retail_stream_newest_record_age_seconds` | no data |
| Records waiting | `retail_stream_records_waiting` | unknown |
| Reconciliation difference | units delta, bad rows | not available |
| Collection status | `up`, `*_collect_success` | down |
