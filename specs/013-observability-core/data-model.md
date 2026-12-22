# Data model: Observability Core

## `v_sales_comparison_all` (internal)

The comparison `SELECT` of F12, unchanged, without region join or filter. No grants.

## `v_stream_reconciliation_health`

One row per business date that has stream events. No store, product or region column, no row filter.

| Column | Definition over `v_sales_comparison_all` |
| --- | --- |
| `sale_date` | `business_date` |
| `bad_row_count` | rows with `is_bad` |
| `total_batch_units`, `total_stream_units` | sums |
| `total_units_delta` | `sum(abs(units_diff))`, so opposite differences do not cancel |
| `total_net_revenue_delta` | `sum(abs(net_revenue_diff))` |
| `missing_in_stream_count` | rows with `batch_units > 0` and `stream_units = 0` |

The exporter sums each measure over all dates; the number of dates is reported too. With no rows, the series are absent.

## Exporter state

| Entity | Fields | Rules |
| --- | --- | --- |
| Lag sample | F12 lag object, `taken_at` | replaced only by a successful measurement; expires (research R6) |
| Reconciliation sample | the sums above, `taken_at` | same |

A failed measurement sets `collect_success` to 0 and leaves the sample to expire. A missing `status.json` is a
successful measurement with no age; an unreadable one is a failure.

## Alert states

inactive → firing (age > 300 s) → resolved (age ≤ 300 s, or age absent). There is no pending state.

## Alert notification (receiver log line)

`received_at`, `alertname`, `severity`, `status` (`firing` or `resolved`), `value`, `starts_at`, `ends_at`. `value` in a
resolved notification is the last firing value.
