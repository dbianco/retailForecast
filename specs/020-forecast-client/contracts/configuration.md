# Contract: configuration, run summary and exit codes

## Settings (environment or root `.env`; the environment wins; empty means not set)

| Name | Default | Used by | Notes |
| --- | --- | --- | --- |
| `ADAPTER_ENRICH_FORECAST` | `false` | adapter | `true` or `false`; anything else exits 2 |
| `KAFKA_TOPIC_FORECAST` | `retail.sales.forecast.v1` | adapter | must differ from the sales topic |
| `FORECAST_ENDPOINT_URL` | adapter: none; demo: `http://127.0.0.1:8077/invocations` | both | the full invocations URL |
| `FORECAST_ENDPOINT_TOKEN` | none | both | secret; required unless the host is loopback |
| `STANDIN_PORT` | 8077 | stand-in | always bound to `127.0.0.1` |
| `DATABRICKS_HOST`, `DATABRICKS_PROFILE`, `WAREHOUSE_ID` | none | demo | feature row from a workspace only; profile `DEFAULT` is refused; `DATABRICKS_HOST` must be the profile's host, or no row is read |
| `CATALOG`, `SCHEMA` | `workspace`, `retail_demo` | demo | letters, digits, underscores |

With the switch off, the adapter reads none of the other rows.

URL rules (FR-008): `https`, or `http` for `localhost`, `127.0.0.1`, `[::1]`; no user info; redirects are not followed.
The token is added to the redaction list and never logged; the URL is not logged with user info or query.

## Run summary

Unchanged with the switch off. On, the same `Run summary` line also has `forecast_requests`,
`forecast_events_published`, `forecast_events_failed`, `not_enriched_out_of_window`, `not_enriched_no_features`,
`not_enriched_unreachable`, `not_enriched_auth`, `not_enriched_rejected`. A `not_enriched_auth` above zero also logs
"the forecast token was rejected or has expired".

## Exit codes (switch on)

| Situation | Code | Lines published |
| --- | --- | --- |
| all enriched, or only out-of-window keys | 0 | all |
| bad setting; forecast topic or subject missing; 401, 403, 404 at preflight | 2 | none |
| any key without features inside the window | 1 | all |
| endpoint unreachable, token rejected or request rejected after preflight | 1 | all |
| endpoint unreachable already at preflight | 1 | all |
| enriched events failed | 1 | all |
| stopped | F11 rules; 1 also when enrichment failed before the stop | as F11 |

When the line run itself fails, its code wins. Drain time on close: 15 s for lines (as today) and 8 s for enriched
events. The two producers close **at the same time**, so with one send blocked for 10 s the worst case is 25 s, inside
the coordinator's 28 s; closing one after the other would give 33 s. Only one send can block after a stop: the runner
checks the stop flag between the line send and the enriched send. A line whose send was in progress when the stop
arrived is published without a forecast event and is in no forecast counter.

## `printEvents`

`./gradlew :pos-adapter:printEvents --args='10 retail.sales.forecast.v1'`: the second argument names the topic; fields
are those of the record's schema. Without it, the output is as today.
