# Contract: endpoint `retail-demand-forecast`

`POST https://<workspace>/serving-endpoints/retail-demand-forecast/invocations`, header `Authorization: Bearer <token>`
(token from `.env`). `CAN_QUERY`: `retail-hq` and the scoring service principal only. The endpoint is chain-wide.

## Request

```json
{"dataframe_records": [{"store_id": "S04", "product_id": "P001", "sale_date": "2026-12-05"}]}
```

The supported request has three string fields, nothing else. `sale_date` is `YYYY-MM-DD`, within the 56 days of data-model.md.

**The endpoint does not enforce this.** Model Serving lets a request also carry feature columns (for example `lag_28`), which
override the looked-up value for that call. The served model receives one merged frame in which supplied and looked-up
columns look the same, so it cannot reject them (research R6, known limit). The effect stays with the sender: it changes
that caller's own answer and exposes no other data, and `CAN_QUERY` is held only by `retail-hq` and the scoring principal.
The README recipe sends the three fields only.

## Response

```json
{"predictions": [{"forecast_units": 12.3, "p10": 7.0, "p90": 18.5}]}
```

One decimal; `0 <= p10 <= forecast_units <= p90`; for a future date equal to `gold_demand_forecast`.

## Errors (no number in any of them)

A request with several records fails as a whole if any record fails.

| Case | Message starts with |
| --- | --- |
| missing field | the platform's schema error, naming the field |
| bad date format | `sale_date must be YYYY-MM-DD` |
| outside the window | `feature date out of horizon` (with the accepted range) |
| unknown store, product or missing row | `no features for store_id, product_id, sale_date` |
| looked-up columns differ from training | `feature schema differs from training` (names the columns) |
| no or invalid token | HTTP 401 or 403 |

Model errors are expected as HTTP 400; confirmed by gate S5.

## Request-to-lookup mapping (in `src/08b_publish_online_features.py` and the README)

| Request field | Table key |
| --- | --- |
| `store_id` | `store_id` |
| `product_id` | `product_id` |
| `sale_date` | `feature_date` |
