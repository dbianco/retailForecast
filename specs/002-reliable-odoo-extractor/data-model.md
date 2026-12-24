# Data model — F2 Reliable Odoo extractor

Phase 1 output for [plan.md](./plan.md). Entities come from the spec's Key Entities; rules cite the functional requirements. Decisions behind them are in [research.md](./research.md).

## 1. Watermark state (`extract_state.json`)

The latest Odoo change timestamp already delivered to the lakehouse volume, per model.

**Format (unchanged)**: a JSON object, indented by 2 spaces.

```json
{
  "crm.lead": "2026-12-11 17:43:58",
  "res.partner": "2026-12-11 17:40:02"
}
```

| Field | Type | Rule |
|---|---|---|
| key | Odoo model name, one of `MODELS` | Models absent from the file have no watermark and are extracted in full. Keys for models no longer in `MODELS` are kept as they are. |
| value | string, Odoo `write_date` (`YYYY-MM-DD HH:MM:SS`, UTC) | Compared as a string, as today. |

**Location**: `--state`, default `odoo/extract_state.json` (git-ignored).

**Validation on read** (FR-005):
- File missing → empty state (first run).
- File unreadable, not valid JSON, or not an object whose values are all strings → `StateError`. The run stops, unless `--full` was given, in which case a `state_unreadable` warning is logged and the run starts from an empty state.

**State transitions** (FR-001 to FR-004), for each model in `MODELS` order:

```text
                  ┌──────────────────────────────────────────────────────────┐
 loaded ─extract─►│ rows = 0            → unchanged (watermark_saved=false)  │
                  │ rows > 0, no volume → unchanged (file written only)      │
                  │ rows > 0, volume:                                         │
                  │   upload fails      → unchanged, run stops (exit 1)      │
                  │   upload ok, no row has write_date → unchanged            │
                  │   upload ok         → state[model] = max(write_date)     │
                  │                       saved atomically before next model │
                  └──────────────────────────────────────────────────────────┘
 extraction error (any model) → that model and all later models unchanged, run stops
```

- The state file is written only in the "upload ok" branch with a new value, and never when `--volume` is absent (not created if missing, not rewritten if present: SC-002 byte-for-byte).
- Each save writes the whole object (previous values plus the new one) through temp file → `fsync` → `os.replace` (FR-004).
- On `--full`, the requests ignore the watermark, but the in-memory state still starts from the file, so a model with no rows keeps its value (FR-003).

## 2. Model extract file

One JSON Lines file of flattened records per model per run.

| Attribute | Value (unchanged, FR-022) |
|---|---|
| Local path | `<--out>/odoo/<model with "." → "_">/<folder>_<YYYYMMDDTHHMMSSZ>.jsonl` |
| Volume path | `<--volume>/odoo/<folder>/<file name>` (upload with `overwrite=True`) |
| Encoding | UTF-8, one JSON object per line, `ensure_ascii=False` |
| Written when | the model returned at least one record |
| Extra field | `_extracted_at`: run start time, ISO-8601 UTC, same for every record of the run |

**Flattening of one Odoo record** (`normalize`, unchanged rules, tested by FR-018):

| Odoo field type | Odoo value | Output |
|---|---|---|
| many2one | `[7, "Team North"]` | `<field>: 7`, `<field>_name: "Team North"` |
| many2one | `false` | `<field>: null`, `<field>_name: null` |
| many2many / one2many | `[3, 5]` | `<field>: [3, 5]` |
| many2many / one2many | `false` or `[]` | `<field>: []` |
| boolean | `false` | `false` |
| any other type | `false` | `null` |
| any other type | value | value |

**Extraction request** (unchanged): `search_read` with the model's domain, plus `["write_date", ">=", <watermark>]` when a watermark exists and `--full` is not set; `order="write_date asc, id asc"`, `limit=500`, `offset` increasing by 500 until a page returns fewer than 500 records (so an exact multiple of 500 ends with one empty page).

## 3. Model result (in memory, then one `model_result` log event)

| Field | Type | Values |
|---|---|---|
| `model` | string | Odoo model name |
| `records` | int ≥ 0 | records read in this run |
| `file` | string or null | local path written, null if no rows or failure before writing |
| `upload` | enum | `uploaded`, `skipped_no_volume`, `not_needed` (no file), `failed`, `not_attempted` (extraction failed before a file existed) |
| `watermark_saved` | bool | true only when the state file was written for this model |
| `watermark` | string or null | the model's watermark after this step |
| `duration_s` | float | seconds, 3 decimals |
| `status` | enum | `ok`, `failed` |
| `error` | string | present only when `status = failed`, redacted |

`not_attempted` extends the spec's four upload results to describe a model whose extraction failed; it is listed in [contracts/log-events.md](./contracts/log-events.md).

## 4. Log event

One JSON object per line on standard error. Common fields `ts`, `level`, `logger`, `event`; the event catalogue (`run_start`, `model_result`, `odoo_retry`, `state_unreadable`, `run_summary`) and every field are defined in [contracts/log-events.md](./contracts/log-events.md). Invariant: no line contains the API key (FR-017).

## 5. Retry policy

| Attribute | Default | Override | Valid range |
|---|---|---|---|
| `attempts` (total, including the first) | 5 | `ODOO_RETRY_ATTEMPTS` or `OdooClient(retry_attempts=…)` | integer ≥ 1 |
| `base_seconds` | 1.0 | `ODOO_RETRY_BASE_SECONDS` | number ≥ 0 |
| `max_seconds` (cap per wait) | 30.0 | `ODOO_RETRY_MAX_SECONDS` | number ≥ `base_seconds` |
| `timeout_seconds` (per request) | 120 | `ODOO_TIMEOUT_SECONDS` or `OdooClient(timeout=…)` | number > 0 |
| jitter | factor `uniform(0.5, 1.0)` | not configurable; random source injectable for tests | — |
| retried methods | `search_read`, `read`, `search`, `search_count`, `fields_get` | not configurable | — |

**Wait after failed attempt n**: `min(max, base × 2^(n−1)) × jitter`; for 429 with a valid `Retry-After` of `h` seconds: `min(max, max(h, that value))`.

**Per-request state machine** (inside `OdooClient.call`):

```text
attempt n ──► response / exception
   │ success (2xx, JSON body)                 → return result
   │ 401 / 403                                → raise OdooAuthError        (no retry)
   │ other 4xx, 2xx non-JSON, permanent error → raise OdooRequestError     (no retry)
   │ temporary (timeout, connection, 429, 5xx)
   │    ├─ write method or n == attempts      → raise OdooRetryExhausted / OdooRequestError
   │    └─ else log odoo_retry, sleep(wait), attempt n+1
```

A temporary failure on a write method raises `OdooRequestError` after one attempt (FR-012); on a read method that used every attempt it raises `OdooRetryExhausted` naming the attempts (FR-011).

## 6. Errors (client and extractor)

| Error | Raised by | When | Message must contain |
|---|---|---|---|
| `OdooError` (base, subclass of `RuntimeError`) | client | — | — |
| `OdooAuthError` | client | 401 / 403 | model, method, status, "API key was rejected or lacks access" |
| `OdooRequestError` | client | other 4xx; non-JSON 2xx; permanent transport error; temporary failure on a write | model, method, status or reason |
| `OdooRetryExhausted` | client | temporary failures on every attempt | model, method, last reason, number of attempts |
| `OdooConfigError` | client | invalid retry/timeout setting | variable name and the accepted range |
| `SystemExit("Set ODOO_API_KEY …")` | client | missing key (unchanged text) | — |
| `StateError` | extractor | state file unreadable without `--full`, or failed to save | state path and reason |

`OdooError` subclasses `RuntimeError` so existing callers that catch `RuntimeError` behave as before. All messages pass through redaction ([contracts/odoo-client.md](./contracts/odoo-client.md)).
