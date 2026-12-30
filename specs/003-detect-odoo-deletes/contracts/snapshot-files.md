# Contract — id snapshot and approval files

Phase 1 output for [plan.md](../plan.md). Field rules are in [data-model.md §1–2](../data-model.md). This contract is what the extractor writes and what the pipeline reads.

## Locations

| File | Local path (under `--out`) | Volume path (under `--volume`) |
|---|---|---|
| Id snapshot | `odoo_reconcile/snapshots/<model_folder>/<model_folder>_ids_<stamp>.jsonl` | same relative path |
| Approval | `odoo_reconcile/approvals/approve_<snapshot_id>.jsonl` | same relative path |

- `<model_folder>` is the model name with dots replaced by underscores (`crm_lead`, `res_partner`), as in F2.
- `<stamp>` is the run's UTC start, `YYYYMMDDTHHMMSSZ`, shared by both models of a run.
- Record extracts stay under `odoo/…`, so the two never mix (FR-008).
- The pipeline reads `…/raw/odoo_reconcile/snapshots/` and `…/raw/odoo_reconcile/approvals/` (research R14).

## Id snapshot file

- UTF-8 JSON Lines, one object per line, `\n` terminated.
- `id` rows come in ascending `id` order, followed by exactly one `end` row as the last line.
- Every row carries the same `snapshot_id`, `model`, `started_at`, `expected_count`, `actual_count` and `_extracted_at`.

```json
{"row_type": "id", "snapshot_id": "crm_lead_ids_20261224T060000Z", "model": "crm.lead", "started_at": "2026-12-24 06:00:00", "expected_count": 700, "actual_count": 700, "id": 1, "_extracted_at": "2026-12-24T06:00:00.123456+00:00"}
{"row_type": "id", "snapshot_id": "crm_lead_ids_20261224T060000Z", "model": "crm.lead", "started_at": "2026-12-24 06:00:00", "expected_count": 700, "actual_count": 700, "id": 2, "_extracted_at": "2026-12-24T06:00:00.123456+00:00"}
{"row_type": "end", "snapshot_id": "crm_lead_ids_20261224T060000Z", "model": "crm.lead", "started_at": "2026-12-24 06:00:00", "expected_count": 700, "actual_count": 700, "id": null, "_extracted_at": "2026-12-24T06:00:00.123456+00:00"}
```

The middle `id` rows of this example are elided. An empty scope produces a file holding only the `end` row, with both counts 0.

### Guarantees from the extractor

- A file exists under its final name only if every id page was read, the ids are unique, and `actual_count = expected_count` (FR-004).
- The file is written to a temporary file unique to the writer (`.<name>.<random>.tmp`), fsynced, then hard-linked to its final name and the temporary name removed. The link is atomic and fails if the final name exists, so concurrent writers never share or truncate a temporary file and never replace each other's published file. A model that fails removes its temporary file.
- **File systems without hard links** (FAT/exFAT, many SMB shares and FUSE mounts such as `/dbfs` or `/Volumes/...` on a Databricks driver): when `os.link` fails with `EPERM`, `ENOTSUP`/`EOPNOTSUPP`, `ENOSYS` or, on Windows, `ERROR_INVALID_FUNCTION`/`ERROR_NOT_SUPPORTED`, the extractor creates the final name with exclusive create (`O_CREAT|O_EXCL`, which also fails if the name exists) and copies the fsynced temporary file into it. A published file is still never overwritten, but the final name is visible while it is being written; if the copy fails, the writer removes its own partial file. A crash in the middle can leave a truncated local file without its `end` row, which the pipeline rejects as incomplete; rerun `--reconcile` instead of uploading it. Any other `os.link` error (for example a full disk) fails the model. `--out` therefore needs either hard links or exclusive create; every local disk and the file systems above provide one of them.
- It is uploaded only after the rename. With `--volume`, a model's upload happens before the next model starts.
- A published file is never overwritten. If the final-named local file already exists (a rerun in the same second), or appears while the file is written, the model fails instead of replacing it. The volume upload of a snapshot uses `overwrite=False`, so a snapshot already in the volume under the same name (two runs in the same second with different `--out` folders) makes the upload fail instead of replacing it. F2 record extracts keep their F2 upload behaviour. Approval files are never overwritten either (see below).

### Rules for operators

- Never re-upload, overwrite, rename or delete a published snapshot file in the volume. The pipeline uses each file's upload time (`_metadata.file_modification_time`) to tell snapshots that arrived out of order (research R17).
- A snapshot uploaded after a newer snapshot of the same model is `out_of_order_ignored`. To retry a failed upload, rerun `--reconcile`, which creates a new snapshot, rather than uploading an old file by hand.

### What the pipeline accepts as complete

A snapshot is complete only if all of these hold (data-model §4.1):
- exactly one distinct `end` row (identical copies count once; two different `end` rows, in one file or across files, make it incomplete with `more than one end row`);
- the metadata is consistent across rows, and `started_at` is exactly `YYYY-MM-DD HH:MM:SS` (a date alone or an ISO `T` separator is `invalid started_at`);
- `expected_count = actual_count = count(distinct id)` over the `id` rows;
- the model is known, and the id prefix matches the model.

Anything else is ignored, with `status = 'incomplete_ignored'` (FR-012). The rules are checked for each file on its own and for all of the snapshot's files together; at least one file must be complete on its own. Rows are de-duplicated on `(snapshot_id, row_type, id)`, so an identical re-upload under another file name has no effect. The snapshot's `uploaded_at` is the earliest upload time of a file that is complete on its own: a truncated first copy (for example an interrupted upload) does not count, so it cannot move the snapshot earlier in the upload order (data-model §4.1).

## Approval file

One line:

```json
{"snapshot_id": "crm_lead_ids_20261224T060000Z", "model": "crm.lead", "approved_at": "2026-12-24 09:15:00", "approved_by": "operator", "reason": "42 test opportunities deleted on purpose"}
```

- `--approve-snapshot` writes it with `approved_by` set to the OS user name (`getpass.getuser()`) and `model` derived from the id prefix.
- An operator may instead upload a hand-written file with the same fields to the same folder.
- An approval affects only the snapshot it names, and only if that snapshot is complete and not out of order (FR-016). It releases the hold from that snapshot onward; it does not change the threshold or the verdict of any later snapshot. See [pipeline-tables.md](./pipeline-tables.md).
- Approvals take effect in `approved_at` order. An approval of a snapshot made after a later snapshot of the same model was approved has no effect: that later approval already bypassed it, and its decision and the detection dates stay as they are (FR-020, plan I3). An approval whose `approved_at` is not `YYYY-MM-DD HH:MM:SS` cannot be ordered and has no effect.
- Equal `approved_at` values (the time has whole seconds) are ordered by the upload time of the approval file; if that is equal too, the later snapshot's approval wins (data-model §4.2).
- An approval file is never overwritten. `--approve-snapshot` publishes the local file like a snapshot (never replacing an existing one) and uploads it with `overwrite=False`. If `--out` already holds an approval of the snapshot (for example after a failed upload), that file is uploaded unchanged with its original `approved_at` (`approval_result.existing = true`). If the volume already holds one, the run fails and the first approval stays in force.
- Rules for operators: never overwrite, rename or delete an approval file in the volume, and give a hand-written approval a new file name rather than replacing an existing one. A replaced file would change the approval's time on the next full refresh and could reorder approvals.
