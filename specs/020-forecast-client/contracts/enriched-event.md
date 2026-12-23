# Contract: event `retail.sales.forecast.v1`

Committed as `contracts/events/retail.sales.forecast.v1.avsc`, `.schema.json` and `.md`.

| Item | Value |
| --- | --- |
| Topic | `retail.sales.forecast.v1`, 6 partitions locally |
| Key | `basket_id` |
| Subject | `<topic>-value`, BACKWARD |
| Record | `com.retailforecast.events.sales.v1.SalesForecast` |

| Field | Avro type | JSON copy |
| --- | --- | --- |
| `store_id`, `product_id`, `basket_id` | string | string |
| `sale_date` | string, `YYYY-MM-DD` | string |
| `event_ts` | long, `timestamp-millis` (the line's) | string, `date-time` |
| `forecast_units`, `p10`, `p90` | double, one decimal, units | number |
| `forecast_source` | string, `standin` or `endpoint` | string |

All fields are required and have a `doc`.

## What the document must say

- The three numbers are the forecast of one product in one store for one whole day, repeated on every matching line:
  **never sum them over events**. To total them, take one value per `(store_id, product_id, sale_date)`.
- An analytical signal, not a financial one; units, not money.
- `standin` values come from a rule on sample data, not from a model.
- Best effort: not atomic with the line topic; a replay repeats events; lines without a forecast have no event; no
  consumer in this repository.
- The default range is inside the data the champion was trained on, so it says nothing about accuracy.

## Cloud mode (NOT RUN)

The adapter neither creates the topic nor registers the schema. The README gives the administrator's commands for both
and the extra rights of the adapter's keys: write on the topic, read on the subject.
