# Contract — extractor log events (JSON lines on standard error)

Phase 1 output for [plan.md](../plan.md). Covers FR-013 to FR-017 and SC-003, SC-005, SC-006.

## Line format

- One JSON object per line, UTF-8, no pretty-printing, terminated by `\n`.
- Every line parses with `json.loads` (SC-005).
- The API key never appears in any line; any occurrence, and any `bearer <token>` text, is replaced by `***` before writing (FR-017).
- Field order is not part of the contract. Consumers must ignore unknown fields; new fields may be added later.

### Common fields (every line)

| Field | Type | Example |
|---|---|---|
| `ts` | string, ISO-8601 UTC with milliseconds and `Z` | `"2026-12-23T03:00:01.123Z"` |
| `level` | `DEBUG` \| `INFO` \| `WARNING` \| `ERROR` | `"INFO"` |
| `logger` | string | `"odoo.extract"`, `"odoo.client"` |
| `event` | string, one of the events below | `"model_result"` |

## Events

### `run_start` — INFO, once

| Field | Type | Notes |
|---|---|---|
| `mode` | `"incremental"` \| `"full"` | |
| `volume` | string or null | the `--volume` value |
| `state_path` | string | |
| `models` | int | number of models configured |
| `retry` | object | `{"attempts", "base_seconds", "max_seconds", "timeout_seconds"}` in effect |

### `model_result` — once per model processed (FR-014, SC-005)

`INFO` when `status = "ok"`, `ERROR` when `status = "failed"`.

| Field | Type | Values |
|---|---|---|
| `model` | string | |
| `records` | int | records read |
| `file` | string or null | local path written |
| `upload` | string | `uploaded`, `skipped_no_volume`, `not_needed`, `failed`, `not_attempted` |
| `watermark_saved` | bool | |
| `watermark` | string or null | value after this model |
| `duration_s` | number | |
| `status` | `"ok"` \| `"failed"` | |
| `error` | string | only when failed, redacted |

Models after a failing one are not processed and get no `model_result` line; the summary's `models_processed` tells how far the run got.

### `odoo_retry` — WARNING, once per retry (FR-015)

Emitted by the client before it sleeps. A request answered 503, 503, 200 produces exactly two of these with the same `model` and `operation` and `attempt` 1 and 2 (SC-003).

| Field | Type | Notes |
|---|---|---|
| `model` | string | |
| `operation` | string | Odoo method, e.g. `search_read` |
| `attempt` | int | the attempt that failed, starting at 1 |
| `max_attempts` | int | |
| `reason` | string | `timeout`, `connection_error`, `http_429`, `http_5xx` with the real status (e.g. `http_503`) |
| `wait_s` | number | wait before the next attempt, 3 decimals |
| `retry_after_s` | number or null | the server's hint when present and valid |

### `state_unreadable` — WARNING, only with `--full`

| Field | Type |
|---|---|
| `state_path` | string |
| `error` | string |

Without `--full`, an unreadable state file ends the run instead (summary with `result: "failed"`).

### `run_summary` — last line of every run (FR-016)

`INFO` on success, `ERROR` on failure.

| Field | Type | Notes |
|---|---|---|
| `result` | `"succeeded"` \| `"failed"` \| `"interrupted"` | |
| `models_processed` | int | models with a `model_result` line |
| `models_total` | int | |
| `records_total` | int | |
| `files_uploaded` | int | |
| `duration_s` | number | |
| `error` | string | only when not succeeded, redacted, includes the error class name |

## Example: two 503 responses, then success, with `--volume`

```json
{"ts":"2026-12-23T03:00:00.010Z","level":"INFO","logger":"odoo.extract","event":"run_start","mode":"incremental","volume":"/Volumes/workspace/retail_demo/raw","state_path":"odoo/extract_state.json","models":8,"retry":{"attempts":5,"base_seconds":1.0,"max_seconds":30.0,"timeout_seconds":120.0}}
{"ts":"2026-12-23T03:00:00.200Z","level":"WARNING","logger":"odoo.client","event":"odoo_retry","model":"crm.lead","operation":"search_read","attempt":1,"max_attempts":5,"reason":"http_503","wait_s":0.734,"retry_after_s":null}
{"ts":"2026-12-23T03:00:01.100Z","level":"WARNING","logger":"odoo.client","event":"odoo_retry","model":"crm.lead","operation":"search_read","attempt":2,"max_attempts":5,"reason":"http_503","wait_s":1.612,"retry_after_s":null}
{"ts":"2026-12-23T03:00:03.000Z","level":"INFO","logger":"odoo.extract","event":"model_result","model":"crm.lead","records":12,"file":"extract/odoo/crm_lead/crm_lead_20261223T030000Z.jsonl","upload":"uploaded","watermark_saved":true,"watermark":"2026-12-22 18:04:11","duration_s":2.98,"status":"ok"}
{"ts":"2026-12-23T03:00:03.100Z","level":"INFO","logger":"odoo.extract","event":"model_result","model":"res.partner","records":0,"file":null,"upload":"not_needed","watermark_saved":false,"watermark":"2026-12-11 17:40:02","duration_s":0.1,"status":"ok"}
{"ts":"2026-12-23T03:00:04.000Z","level":"INFO","logger":"odoo.extract","event":"run_summary","result":"succeeded","models_processed":8,"models_total":8,"records_total":12,"files_uploaded":1,"duration_s":3.99}
```

(Six models omitted between the last `model_result` and the summary.)
