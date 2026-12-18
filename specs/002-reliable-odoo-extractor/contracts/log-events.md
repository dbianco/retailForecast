# Contract: structured log events

Each event is one JSON object per line on stderr. Common fields: `ts` (UTC ISO-8601), `level`, `event`.

| event | extra fields |
|---|---|
| `run_started` | `full` (bool), `delivery` (bool), `models` (count) |
| `state_reset` | `reason` (`missing`, `corrupt` or `full_flag`) |
| `retry` | `model`, `method`, `attempt`, `reason`, `wait_s` |
| `model_done` | `model`, `records_read`, `file` (path or null), `delivery` (`delivered`, `skipped`, `failed`, `none`), `marker` (new value or null), `duration_s` |
| `model_failed` | `model`, `error` (redacted), `attempts` |
| `auth_failed` | `error` (redacted; mentions credentials) |
| `run_finished` | `models_ok`, `models_failed`, `exit_code`, `duration_s` |

Rules:
- `delivery`: `delivered` means uploaded, `skipped` means no `--volume` was given, `failed` means the upload failed, and `none` means there were no records.
- The API key never appears in any field or in exception text.
- Every line parses as JSON. A zero-record model still emits `model_done` with `records_read: 0`.
