# Contract: forecast endpoint as the client and the stand-in use it

The F14 contract is [014 scoring-api](../../014-model-serving-feature-store/contracts/scoring-api.md); its source is
`src/serving_lib.py`. This feature does not change it.

## Invocation

`POST <FORECAST_ENDPOINT_URL>`, `Content-Type: application/json`, `Authorization: Bearer <token>` when a token is set.

```json
{"dataframe_records": [{"store_id": "S04", "product_id": "P001", "sale_date": "2026-12-05"}]}
```

```json
{"predictions": [{"forecast_units": 12.3, "p10": 7.0, "p90": 18.5}]}
```

Predictions are in request order, one per record. The client sends the three fields only, at most 100 records of one
date.

## How the client reads a reply

| Reply | Meaning | Retried |
| --- | --- | --- |
| 200 with as many predictions as records | forecasts | no |
| 400, message contains `feature date out of horizon` | every key of the request is out of window | no |
| 400, message contains `no features for store_id, product_id, sale_date` | split in halves until the key is alone | no |
| other 400, 404, 200 that cannot be read | request rejected | no |
| 401, 403 | not authorized | no |
| 408, 429, 5xx, connection error, timeout | temporary | yes, within 180 s |

## Stand-in only

| Request | Reply |
| --- | --- |
| `POST /invocations` | as above; refusals are `400 {"error_code": "INVALID_PARAMETER_VALUE", "message": "<serving_lib text>"}` |
| `GET /feature-row?store_id=&product_id=&sale_date=` | `200` with the row's columns (empty values `null`), or `404` when there is none |
| `GET /health` | `200 {"first_date": "2026-11-03", "last_date": "2026-12-28"}` |

Listens on `127.0.0.1` only; bodies over 1 MiB or with no records are refused. It checks no token. A missing field gets
`serving_lib`'s `missing field:` message, where the platform would answer with its own schema error.
