# Research: Detect Records Deleted in Odoo

## R1. How to list existing ids cheaply
- **Decision**: Odoo JSON-2 `search` on each model with the same domain as the extract (`active in [True, False]`), paged by `limit`/`offset` ordered by `id`.
- **Rationale**: `search` returns ids only, so 850 ids take a handful of requests. The explicit `active` domain is what includes archived records; `search` hides them by default.
- **Alternatives**: `search_read` with `fields=["id"]` (heavier, returns dicts); `search_count` plus id range (cannot find which ids are gone); full `--full` extract (reads all payloads, far over the 30 s goal at scale).
- **Check at implementation**: confirm `search` accepts `limit`/`offset`/`order` on the JSON-2 endpoint; fall back to `search_read` with `fields=["id"]` if not.

## R2. Failure safety
- **Decision**: read all pages into memory, then write and upload. Any exception leaves no file for that model.
- **Rationale**: a partial id list would make the rest look deleted (SC-005). Volumes are small, so memory is no issue.
- **Alternatives**: stream to disk with a rename on success (more code, same effect here).

## R3. Empty versus failed
- **Decision**: an empty successful result writes one marker row with `id` null. The pipeline treats the snapshot as present with zero ids.
- **Rationale**: a file with zero lines cannot carry the capture time and may be ignored by `read_files`.
- **Alternatives**: a sidecar manifest per snapshot (more files to keep in sync).

## R4. Audit table without mutable state
- **Decision**: derive it. A record is "known" if its id is in any bronze extract or any snapshot. For each snapshot S of its kind, the record is "missing in S" if known, `create_date <= S.snapshot_at`, and not in S. `first_detected_at` is the earliest such `snapshot_at`. Current status is `deleted` when it is missing from the latest snapshot, otherwise `restored`.
- **Rationale**: it is deterministic across refreshes, so there are no duplicates (FR-007, SC-004), and the first date survives by construction. A restored id keeps its history with status `restored` (spec edge case). Known ids come from bronze too, so a record created and deleted between two snapshots is still caught.
- **Alternatives**: streaming table with merge or `AUTO CDC` into a state table (needs a changing source and extra state, and complicates restore); recompute only currently missing ids (loses the first date after a restore).

## R5. Detection date (needs approval)
- **Decision**: `first_detected_at` is the capture time of the first snapshot that lacks the record, and the table also exposes its date.
- **Rationale**: the spec assumption says the date of the pipeline refresh that first sees the record missing. A refresh date is not stable without state: a full refresh would reset every date. The snapshot time is stable, differs by at most a day or so, and is the moment the deletion was actually observed.
- **Alternatives**: refresh date via a state table (matches the assumption literally, adds the state R4 avoids).
- **Action**: confirm, then amend the spec assumption.

## R6. Records created after the snapshot
- **Decision**: compare `create_date` to `snapshot_at` and keep newer records.
- **Rationale**: the daily extract can deliver a record created after the weekly snapshot. Both timestamps are UTC.
- **Alternatives**: grace period on `_extracted_at` (indirect); ignore (violates the spec edge case).

## R7. Archived records
- **Decision**: no special code. Archived ids are in the snapshot because of the `active` domain, so the anti-join keeps them (FR-008).

## R8. Scope of filtering
- **Decision**: filter `silver_crm_opportunities` and `dim_crm_customer`. Gold tables read from silver, so they follow. Tags, stages, teams and users are not snapshotted.
- **Rationale**: spec assumption; tag deletion does not change pipeline figures.
