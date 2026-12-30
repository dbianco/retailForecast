# Contract — log events for reconcile and approve runs

Phase 1 output for [plan.md](../plan.md). This contract extends `specs/002-reliable-odoo-extractor/contracts/log-events.md`. The line format, common fields, masking rules and the `odoo_retry` event are unchanged. Incremental and full runs emit exactly the F2 events and fields (FR-010).

## `run_start` (INFO, once)

| Field | Reconcile | Approve |
|---|---|---|
| `mode` | `"reconcile"` | `"approve"` |
| `volume` | `--volume` or null | `--volume` |
| `models` | `2` | omitted |
| `retry` | retry policy in effect, as F2; null when the Odoo configuration is missing or invalid (the run then fails and `run_summary` follows) | omitted (no Odoo client) |
| `snapshot_id` | omitted | the snapshot being approved |

`state_path` is omitted in both modes: the state file is not used (FR-006).

## `snapshot_result` (new; once per model attempted, reconcile only)

`INFO` when `status = "ok"`, `ERROR` when `status = "failed"`.

| Field | Type | Values |
|---|---|---|
| `model` | string | `crm.lead`, `res.partner` |
| `snapshot_id` | string | e.g. `crm_lead_ids_20261224T060000Z` |
| `started_at` | string | `YYYY-MM-DD HH:MM:SS`, UTC |
| `expected_count` | int or null | Odoo's count; null if `search_count` failed |
| `ids` | int | ids read so far (equals `expected_count` when ok) |
| `file` | string or null | local path of the published file; null if not published |
| `upload` | string | `uploaded`, `skipped_no_volume`, `failed`, `not_attempted` |
| `duration_s` | number | |
| `status` | `"ok"` \| `"failed"` | |
| `error` | string | only when failed, redacted, e.g. `SnapshotIncomplete: crm.lead read 500 of 700 ids` |

Models after a failing one get no line (as in F2).

## `approval_result` (new; once, approve only)

| Field | Type | Values |
|---|---|---|
| `snapshot_id`, `model` | string | |
| `file` | string | local path |
| `approved_at` | string or null | `approved_at` of the uploaded file (the earlier one when `existing`); null if no file was written |
| `existing` | boolean | true when `--out` already held an approval of the snapshot, which is uploaded unchanged instead of a new one |
| `upload` | string | `uploaded`, `failed` |
| `status` | `"ok"` \| `"failed"` | |
| `error` | string | only when failed |

## `run_summary` (once, last line)

The F2 fields, plus the following, in reconcile and approve modes only:

| Field | Reconcile | Approve |
|---|---|---|
| `mode` | `"reconcile"` | `"approve"` |
| `models_processed`, `models_total` | as F2 (`models_total = 2`) | `0`, `0` |
| `records_total` | total ids read | `0` |
| `files_uploaded` | snapshot files uploaded | `0` or `1` |
| `snapshots_published` | models whose file was published (locally, and uploaded if `--volume`) | omitted |
| `duration_s` | run start to summary (SC-003 measurement) | as F2 |
| `result`, `error` | as F2 | as F2 |

An operator can tell from these lines alone how many ids each model returned, whether each snapshot was published and whether the run succeeded (SC-008). "Published" does not mean "applied": the pipeline decides that ([pipeline-tables.md](./pipeline-tables.md)).
