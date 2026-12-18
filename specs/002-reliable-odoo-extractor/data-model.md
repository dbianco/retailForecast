# Data Model: Reliable Odoo Extractor

## Watermark state (`extract_state.json`)
- Shape: `{ "<model>": "<write_date, 'YYYY-MM-DD HH:MM:SS'>" }`, as Odoo returns it.
- Rules: an entry is written only after that model's file is delivered; the value is the maximum `write_date` in the delivered file. A missing, empty or corrupt file means a first run (full extract) plus a `state_reset` warning. `--full` ignores existing entries **for the read only**: the `since` values are treated as absent for this run, but the saved state is still written on top of the previously loaded entries, so a model that is not committed in this run keeps its prior marker. The same merge rule applies when the state file was missing or corrupt — only models committed in the current run are written, never-seen models keep whatever the recovery read could salvage (`{}` for a missing or corrupt file, which then grows one model at a time).
- Persistence: atomic replace after each committed model. Unchanged when no `--volume` is given.

## RetryPolicy
- Fields: `max_attempts` (5), `base_delay` (1.0 s), `factor` (2.0), `max_delay` (30.0 s), `jitter` (0.1).
- Wait for attempt n (1-based, after a failure): `min(max_delay, base_delay * factor**(n-1))` plus jitter, or the capped `Retry-After` if given.

## Errors
- `OdooError(Exception)`: base class. The message never contains the key.
- `OdooAuthError(OdooError)`: 401/403, not retried.
- `OdooRequestError(OdooError)`: other 4xx, not retried; carries status and a truncated detail.
- `OdooTransientError(OdooError)`: internal signal for a retryable failure (reason, optional `retry_after`).
- `OdooRetriesExhausted(OdooError)`: carries `attempts` and the last reason.

## Model extract (in memory, one per model per run)
- `model`, `records_read`, `file` (path or None), `delivered` (bool), `new_marker` (or None), `duration_s`, `status` (`ok`, `no_changes`, `not_delivered`, `failed`).
- Transitions: `extracted -> written -> delivered -> committed`. A marker changes only on `committed`.

## Run summary
- `models_ok`, `models_failed`, `markers_advanced`. The exit code is 0 only when `models_failed` is 0.

## Output file
- Unchanged: `<out>/odoo/<model_underscored>/<model_underscored>_<UTC stamp>.jsonl`, one normalised record per line with `_extracted_at`.
