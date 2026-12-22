# Data model: F11

## Daily sales row (source, read only)

`data/sales/sales_YYYY_MM.csv`: `sale_date, store_id, product_id, units_sold, unit_price, discount_pct, net_revenue`.

| Condition | Effect | Full data set |
| --- | --- | --- |
| `store_id` empty | skipped, counted `skipped_no_store` | 167 |
| `units_sold` < 0 | skipped, counted `skipped_negative_units` | 168 |
| `units_sold` = 0 | no event, counted `zero_units` (not an error) | 4,888 |
| unparsable value | run fails naming file and line | 0 |

## Sales line event (value)

| Field | Avro type | Rule |
| --- | --- | --- |
| `store_id` | string | from the row |
| `product_id` | string | from the row |
| `basket_id` | string | `S01-20261124-0001`; also the record key |
| `qty` | int | 1 to 4; sum over a row's events = `units_sold` |
| `unit_price` | bytes, decimal(10,2) | source list price, exact |
| `discount_pct` | bytes, decimal(5,4) | fraction (0.1500 = 15 %); 0 when no promotion; never null |
| `event_ts` | long, timestamp-millis | synthetic, UTC, within `sale_date` 09:00 to 21:00 |

Duplicate key: `(basket_id, product_id)`. Line net revenue: `qty × unit_price × (1 − discount_pct)`, rounded only after
summing a row (one cent of tolerance against the source).

## Basket

Lines of one store and business day; at most one line per product; all lines share `event_ts`. Not a message of its own.

## Run

Inputs: date range, seed, rate. Summary: `rows_read`, the three counters above, `events_published`, `events_failed`,
`last_date_completed`, `duration_ms`, `outcome`.

States: `preflight → publishing → draining → done`. SIGTERM: `publishing → draining → done (interrupted)`.
Error: any state → `failed`.

## Event contract

Files in `contracts/events/`; subject `retail.sales.line.v1-value`; compatibility `BACKWARD`; decimal precision and scale
are frozen within a major version.
