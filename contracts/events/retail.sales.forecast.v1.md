# Event contract: `retail.sales.forecast.v1`

## Topic

| Item | Value |
| --- | --- |
| Topic | `retail.sales.forecast.v1` (6 partitions locally) |
| Key | `basket_id` |
| Subject | `retail.sales.forecast.v1-value`, `BACKWARD` |
| Producer | [`adapters/pos-adapter/`](../../adapters/pos-adapter/README.md), only with `ADAPTER_ENRICH_FORECAST=true` |
| Schema (Avro) | [`retail.sales.forecast.v1.avsc`](retail.sales.forecast.v1.avsc) |
| Schema (JSON Schema copy) | [`retail.sales.forecast.v1.schema.json`](retail.sales.forecast.v1.schema.json) |

One event per sale line of `retail.sales.line.v1` that got a forecast. It relates to that line by `basket_id` (record
key) and `product_id`.

## Reading the numbers

- `forecast_units`, `p10` and `p90` are the forecast of one product in one store for **one whole day**, repeated on every
  matching line: **never sum them over events**. To total them, take one value per `(store_id, product_id, sale_date)`.
- They are an analytical signal, not a financial one: units, not money.
- With `forecast_source=standin` the values come from a rule on the sample data, not from a model.

## Guarantees

- Best effort: not atomic with the line topic, a replay repeats events, and a line without a forecast has no event.
- No consumer in this repository.
- The adapter's default range is inside the data the champion model was trained on, so it says nothing about accuracy.

## Cloud mode (NOT RUN)

The adapter neither creates the topic nor registers the schema. The administrator's commands and the extra rights of the
adapter's keys (write on the topic, read on the subject) are in the
[adapter README](../../adapters/pos-adapter/README.md#confluent-cloud). None of it has been run.
