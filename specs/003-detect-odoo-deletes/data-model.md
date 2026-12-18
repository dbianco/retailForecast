# Data Model: Detect Records Deleted in Odoo

## Id snapshot file (producer: `odoo_extract.py --reconcile`)
- Path: `/Volumes/workspace/retail_demo/raw/odoo/ids_<model>/<model>_ids_<UTC stamp>.jsonl`, where `<model>` is `crm_lead` or `res_partner`.
- One row per existing id: `id` (int), `model` (string, for example `crm.lead`), `snapshot_at` (UTC ISO timestamp, the same on every row of the file).
- Empty CRM: one row with `id` null.
- A file exists only if every page was read successfully.

## bronze_odoo_id_snapshots (streaming table)
- Reads both `ids_*` folders with `read_files`. Columns: `id`, `model`, `snapshot_at` (timestamp), `source_file`.
- Keeps the full history (FR-004).

## crm_latest_snapshot (view)
- Per `model`: `snapshot_at = max(snapshot_at)` of the history. A model with no files has no row, so nothing is removed (FR-009).

## Filter rule (silver_crm_opportunities, dim_crm_customer)
- Keep a row when its model has no latest snapshot, or `create_date > snapshot_at`, or its id is in the latest snapshot file.
- Restore needs no code: the next snapshot that contains the id keeps the row again (FR-010).

## gold_crm_deleted_records (materialized view)
- `model` (string), `record_id` (bigint), `first_detected_at` (timestamp), `first_detected_date` (date), `status` (`deleted` or `restored`), `last_seen_present_at` (timestamp, latest snapshot containing the id, null if never in one).
- One row per (`model`, `record_id`). Only ids missing in at least one snapshot appear.
- State transitions: present, then missing in the latest snapshot gives `deleted`; later present again gives `restored`; missing again gives `deleted` with the original `first_detected_at`.
