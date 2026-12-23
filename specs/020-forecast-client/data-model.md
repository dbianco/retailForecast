# Data model: forecast client, enriched event and demo

No table, view, job or grant is created or changed. Everything here is in memory, on a Kafka topic or in a test file.

## Forecast key

| Field | Type | Rule |
| --- | --- | --- |
| `store_id` | string | from the line |
| `product_id` | string | from the line |
| `sale_date` | string `YYYY-MM-DD` | UTC date of the line's `event_ts` (FR-005) |

## Forecast answer

One of:

| Kind | Fields | Cached | Lines counted as |
| --- | --- | --- | --- |
| Forecast | `forecast_units`, `p10`, `p90` (double) | yes, 24 h | enriched |
| Refused: out of window | none | yes, 24 h | `not_enriched_out_of_window` |
| Refused: no features | none | yes, 24 h | `not_enriched_no_features` |
| Unavailable: unreachable | none | no | `not_enriched_unreachable` |
| Unavailable: not authorized | none | no | `not_enriched_auth` |
| Unavailable: request rejected | none (bad 400, 404, wrong prediction count) | no | `not_enriched_rejected` |

## Client state

`closed` (calls the endpoint) -> `open` after the first Unavailable answer, for the rest of the process. In `open`, keys
not cached get that same Unavailable reason without a call.

## Run counters (enrichment on only)

`forecast_requests`, `forecast_events_published` (acknowledged), `forecast_events_failed` (failed, unacknowledged or not
sent after the second producer stopped), and the five `not_enriched_*` counters.

Invariant for a run that was not stopped: line events sent = enriched events sent + sum of `not_enriched_*` + enriched
events not sent because the second producer stopped (part of `forecast_events_failed`).

## Enriched sale event

See [contracts/enriched-event.md](./contracts/enriched-event.md). It relates to one line event by `basket_id` (record
key) and `product_id`.

## Feature row (demo)

| Field | Meaning |
| --- | --- |
| `values` | columns of `pos_forecast_features` for the key (keys, model inputs, `last_sales_date`, `build_id`); empty values stay empty |
| `origin` | `standin` (built from `data/`) or `offline_table` |
| state | `available`, or `unavailable` with a reason: not configured, host does not match the profile, no permission, no row, read failed |

## Stand-in window

One row per store, product and day, 56 days, columns `serving_lib.FEATURE_COLUMNS`, `build_id = "standin"`.
