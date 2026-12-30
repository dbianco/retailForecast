# Data model — Detect records deleted in Odoo (F3)

Phase 1 output for [plan.md](./plan.md). The decisions behind it are in [research.md](./research.md). File-level contracts are in [contracts/](./contracts/).

Notation:
- `m` is a model: `crm.lead` or `res.partner`.
- `S` is a snapshot.
- `margin(S)` and `share(S)` come from the `crm_reconcile_settings` row in force when `S` started (§3.3).
- All times are UTC.

---

## 1. Id snapshot (extractor output)

One JSON Lines file per model and run. The format is in [contracts/snapshot-files.md](./contracts/snapshot-files.md).

| Field | Type | Rule |
|---|---|---|
| `row_type` | `"id"` \| `"end"` | `id` rows first, in ascending id order; exactly one `end` row, last |
| `snapshot_id` | string | `<model_folder>_ids_<YYYYMMDDTHHMMSSZ>`; equals the file stem; the same on every row |
| `model` | string | `crm.lead` or `res.partner`; the same on every row |
| `started_at` | string `YYYY-MM-DD HH:MM:SS` | taken just before `search_count` (research R2, R4) |
| `expected_count` | int ≥ 0 | Odoo's `search_count` for the scope |
| `actual_count` | int ≥ 0 | number of ids read; equal to `expected_count`, or the file is never published |
| `id` | int | Odoo id on `id` rows; `null` on the `end` row |
| `_extracted_at` | ISO-8601 string | run timestamp, as in F2 extract files |

**Validation in the extractor (FR-004)**: the file is published only if:
- `actual_count == expected_count`;
- the ids are unique;
- every id page was read.

Otherwise the model fails, the temporary file is removed, and nothing is uploaded.

**Lifecycle**: `reading → written (temp) → renamed (published locally) → uploaded`. If any step fails, the result is `failed`. A model already published in the same run stays published.

## 2. Snapshot approval (operator input)

One JSON Lines file with one row: `odoo_reconcile/approvals/approve_<snapshot_id>.jsonl`.

| Field | Type | Rule |
|---|---|---|
| `snapshot_id` | string | must match the snapshot id pattern |
| `model` | string | `crm.lead` or `res.partner`; must agree with the id prefix |
| `approved_at` | string `YYYY-MM-DD HH:MM:SS` | UTC |
| `approved_by` | string | free text (the helper uses the OS user name) |
| `reason` | string or null | free text |

An approval has an effect only when `(snapshot_id, model)` matches an ordered complete snapshot (complete and not out of order, §4.1), `approved_at` is a valid `YYYY-MM-DD HH:MM:SS` timestamp, and no later ordered complete snapshot of the model was approved earlier (§4.2, `approved(S)`). Duplicate approvals are harmless; a snapshot's approval time is its earliest valid `approved_at`. Approval files are never deleted or overwritten; an approval cannot be withdrawn, which keeps every released hold released for the same reason it was released. `--approve-snapshot` never replaces an approval file, locally or in the volume (`overwrite=False`): a repeat approval of the same snapshot keeps the first file and its `approved_at`, so a full refresh orders approvals exactly as the refreshes before it did (FR-020).

## 3. Pipeline tables

### 3.1 `bronze_odoo_ids` (streaming table, append-only, FR-011, FR-023)

- Source: `read_files('/Volumes/workspace/retail_demo/raw/odoo_reconcile/snapshots/', format => 'json', schema => …)`.
- Auto Loader lists the model subfolders recursively.
- Columns: every §1 field plus:
  - `source_file` (`_metadata.file_path`);
  - `source_modified_at` (`_metadata.file_modification_time`): when the file landed in the volume. The extractor writes each snapshot file once under a unique name and never overwrites it, so this value is fixed evidence of upload order (§4.1, research R17);
  - `_ingested_at` (`current_timestamp()`), for troubleshooting only. No decision reads it, because a full refresh rewrites it.

### 3.2 `bronze_odoo_snapshot_approvals` (streaming table, append-only)

- Source: `read_files('/Volumes/workspace/retail_demo/raw/odoo_reconcile/approvals/', format => 'json', schema => …)`.
- Columns: the §2 fields plus `source_file` and `source_modified_at` (`_metadata.file_modification_time`): when the approval file landed in the volume. Approval files are never overwritten, so this value is fixed; it only breaks ties of equal `approved_at` (§4.2).

### 3.3 `crm_reconcile_settings` (materialized view, append-only history in code)

One row per settings version. Rows are only ever added at the end of the `VALUES` list; an existing row is never edited or removed (research R16).

| Column | First row (default) |
|---|---|
| `effective_from` | `TIMESTAMP '1970-01-01 00:00:00'` |
| `max_removal_share` | `0.10` |
| `clock_margin_minutes` | `10` |

Each snapshot `S` uses the row in force when it started: the row with the greatest `effective_from ≤ S.started_at`. Writing `share(S)` and `margin(S)` for those values, a settings change therefore applies only to snapshots that start after its `effective_from`, and can never release a snapshot that is already held back. To change a value, the operator adds a row whose `effective_from` is later than the change is deployed.

### 3.4 Latest record versions (temporary views, not published)

**`crm_lead_latest`** and **`res_partner_latest`** hold today's "latest version" logic, moved unchanged from `silver_crm_opportunities` and from the `latest` CTE of `dim_crm_customer`:
- `QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY CAST(write_date AS TIMESTAMP) DESC, _extracted_at DESC) = 1`.
- They include archived and deleted records alike.

The decision views use them as the record set `R(m)`:
- `record_id`
- `latest_write = CAST(write_date AS TIMESTAMP)` of the latest version
- `first_write = MIN(CAST(write_date AS TIMESTAMP))` over **all** bronze versions of the record. Edits only add versions with later `write_date`, so `first_write` never moves later. A late-arriving older version can only move it earlier (research R7).
- `name`
- for opportunities, also `expected_revenue` and `won_status`

## 4. Snapshot decision (`crm_reconcile_snapshot_status`, materialized view, FR-012 to FR-016, FR-022)

The status is recomputed on every refresh and is not stored state. It is nevertheless **frozen where it matters**: every input to the threshold verdict is either immutable evidence or can only move the verdict towards `held_back` (§4.5). The decision for a snapshot therefore never drifts towards release as the lakehouse grows, records are edited, record versions arrive late or snapshots arrive out of order. Research R7 gives the reasoning; plan.md "Spec interpretations and stricter choices" lists where this is stricter than the spec's wording.

### 4.1 Snapshot completeness and order

Group `bronze_odoo_ids` by `snapshot_id` after de-duplicating rows on `(snapshot_id, row_type, id)`. Re-uploading the same snapshot under another name then adds nothing.

Completeness is judged twice with the rules below: once for each file of the snapshot on its own (`source_file`), and once over all its files together. `uploaded_at(S)` is the earliest `source_modified_at` of a file of `S` that is complete on its own, so a truncated first copy never moves a snapshot earlier in the upload order (plan-review warning 1). A snapshot with no file that is complete on its own is incomplete (`no file is complete on its own`), even if its files together would pass; its `uploaded_at` is then shown as the earliest upload over all its rows.

A snapshot (or a single file) is **complete** when all of these hold:

- exactly one distinct `end` row, which gives `expected_count`, `actual_count` and `started_at`;
- `model`, `started_at`, `expected_count` and `actual_count` take a single value across all its rows;
- `expected_count = actual_count = count(distinct id)` over its `id` rows;
- `model ∈ {crm.lead, res.partner}` and `snapshot_id` starts with that model's folder name.
- `started_at` is a valid `YYYY-MM-DD HH:MM:SS` timestamp, every row is an `id` or `end` row and every `id` row has an id.

A snapshot is complete when the rules hold over all its files together **and** at least one of its files is complete on its own.

Incomplete snapshots get `status = 'incomplete_ignored'` with a `reason`. They never take part in any decision.

A complete snapshot `S` of model `m` is **out of order** when another complete snapshot `T` of `m` has `T.started_at > S.started_at` and `T.uploaded_at < S.uploaded_at`: it reached the volume after a newer snapshot. It gets `status = 'out_of_order_ignored'` and never decides, never serves as a predecessor, never releases a hold and cannot be approved (research R17). All inputs of this rule are file contents and upload times, so it cannot change once both files exist.

The remaining snapshots are the **ordered complete snapshots** of `m`, ordered by `(started_at, snapshot_id)`, giving `seq = 1..n`. `S_{k−1}` is the predecessor of `S_k`.

### 4.2 Threshold verdict per ordered complete snapshot `S_k` (frozen evidence)

| Quantity | Definition | Why it cannot drift towards release |
|---|---|---|
| `threshold_basis(S_k)` | `previous_snapshot` for `k ≥ 2`; `lakehouse_first` for `k = 1` | `seq` is fixed once out-of-order snapshots are excluded |
| `dropped(S_k)`, `k ≥ 2` | `ids(S_{k−1}) \ ids(S_k)`: ids the previous ordered complete snapshot listed and this one no longer lists | only snapshot file contents; immutable |
| `threshold_base(S_k)`, `k ≥ 2` | `S_{k−1}.actual_count` | immutable |
| `old_enough(S_1)` | `{r ∈ R(m) : r.first_write < S_1.started_at − margin(S_1)}` | `first_write` never moves later, so records only join (late arrivals) and never leave (edits) |
| `dropped(S_1)` | `{r ∈ old_enough(S_1) : r.record_id ∉ ids(S_1)}` | only grows |
| `threshold_base(S_1)` | `S_1.actual_count` | immutable |
| `threshold_count(S)` | `count(dropped(S))` | immutable for `k ≥ 2`; can only grow for `k = 1` |
| `threshold_share(S)` | `threshold_count / threshold_base`; null when `threshold_base = 0` | |
| `has_evidence(S)` | `threshold_base(S) > 0`, or some `r ∈ R(m)` has `r.first_write < S.started_at − margin(S)` | both parts can only turn true |
| `exceeds(S)` | `S.actual_count = 0 AND has_evidence(S)`, **or** `threshold_count(S) > share(S) × threshold_base(S)` | monotone: once true, stays true |
| `approved_at(S)` | earliest valid `approved_at` over approval rows with `snapshot_id = S.snapshot_id` and `model = m`; rows whose `approved_at` is not `YYYY-MM-DD HH:MM:SS` are ignored | approvals are append-only |
| `uploaded_at_approval(S)` | earliest `source_modified_at` among the approval rows of `S` whose `approved_at` equals `approved_at(S)` | approval files are never overwritten |
| `approved(S_k)` | `approved_at(S_k)` exists and every `S_j`, `j > k`, with an approval comes strictly after it: `approved_at(S_k) < approved_at(S_j)`, or the two are equal and `uploaded_at_approval(S_k) < uploaded_at_approval(S_j)` | approval order is preserved: once a later approval has bypassed `S_k`, approving `S_k` afterwards changes neither its status nor any detection date (FR-020, plan I3). Tie rule: `approved_at` has whole seconds, so equal times are ordered by the upload of the approval file, which is the order in which refreshes could see them; if both are equal (or an upload time is unknown), the later snapshot's approval wins, so a bypass is never undone. Pinned by `test_f10_tied_approval_times_follow_upload_order` and `test_f10_fully_tied_approvals_later_snapshot_wins` |
| `blocks(S)` | `exceeds(S) AND NOT approved(S)` | |
| `last_block_seq(S_k)` | `max(seq)` over `j ≤ k` with `blocks(S_j)`, or null | |
| `last_approval_seq(S_k)` | `max(seq)` over `i ≤ k` with `approved(S_i)`, or null | |
| `held(S_k)` | `last_block_seq IS NOT NULL AND (last_approval_seq IS NULL OR last_approval_seq < last_block_seq)` | sticky: nothing after a blocking snapshot applies until the operator approves it or a later snapshot |
| deciding `D(m)` | the ordered complete snapshot with the highest `seq` among those not held. None if every one is held or none exists | |

`last_block_seq` and `last_approval_seq` are running `MAX(...) OVER (PARTITION BY model ORDER BY seq)`, so no recursion is needed (research R7).

Notes:
- For `k ≥ 2` the measure counts ids that Odoo itself no longer lists compared with the previous complete snapshot, whether or not the lakehouse holds them. This includes the previous snapshot even when that one is held back, so two consecutive bad snapshots lacking the same records are caught by the sticky hold, not by the measure (research R7).
- The denominator is a snapshot's own count, not the current lakehouse count, so it never changes after the snapshot is published. "72 of 700" stays "72 of 700" when the lakehouse later grows to 725 (plan.md, interpretation I1).
- An empty snapshot (`actual_count = 0`) exceeds whenever there is evidence that the model has records: its predecessor listed ids, or the lakehouse holds a record old enough to be judged. This is the FR-015 empty-snapshot rule on frozen evidence.
- After an empty snapshot, the next snapshot has `threshold_base = 0` and a null share, so it does not exceed on the measure; it is held anyway while the empty one blocks.

### 4.3 Removal quantities (informational, may change)

These describe what the snapshot removes. They follow FR-014 exactly and are not inputs of the verdict.

| Quantity | Definition |
|---|---|
| `records_in_lakehouse(m)` | `count(R(m))` now |
| `judged(S)` | `{r ∈ R(m) : r.latest_write < S.started_at − margin(S)}` |
| `missing(S)` | `{r ∈ judged(S) : r.record_id ∉ ids(S)}` |

`judged(S)` uses the latest version, as FR-014 requires, so a record edited in Odoo after the snapshot started is protected from removal by that snapshot. That protection can shrink `missing(S)` but never touches `exceeds(S)`.

### 4.4 Columns

| Column | Meaning |
|---|---|
| `model`, `snapshot_id`, `started_at`, `expected_count`, `actual_count` | from the snapshot |
| `uploaded_at` | §4.1 |
| `is_complete`, `is_out_of_order` | §4.1 |
| `seq` | §4.1; null for incomplete and out-of-order snapshots |
| `predecessor_snapshot_id` | `S_{k−1}.snapshot_id`; null for `k = 1` |
| `threshold_basis`, `threshold_count`, `threshold_base`, `threshold_share` | §4.2 (frozen verdict inputs) |
| `max_removal_share`, `clock_margin_minutes`, `settings_effective_from` | the settings row in force for this snapshot (§3.3) |
| `exceeds_threshold`, `is_approved` | §4.2 |
| `held_by_snapshot_id` | `snapshot_id` at `last_block_seq` when held, else null |
| `records_in_lakehouse`, `records_judged`, `missing_count` | §4.3 (informational) |
| `status` | §4.5 |
| `reason` | short text, e.g. `dropped 72 of 700 ids listed by crm_lead_ids_20261217T060000Z (10.3%) > 10%`, `empty snapshot`, `count mismatch 699/700`, `no end row`, `first snapshot: lacks 80 judged lakehouse records, 700 listed (11.4%) > 10%`, `uploaded after newer crm_lead_ids_20261224T060000Z`, `follows held-back crm_lead_ids_20261217T060000Z` |

Expectation: `CONSTRAINT snapshot_not_held_back EXPECT (status <> 'held_back')`. It only warns, so no row is dropped (research R9).

### 4.5 Snapshot status

```text
                     ┌─ is_complete = false ─────────────────────────────► incomplete_ignored
 published snapshot ─┼─ complete, out of order ──────────────────────────► out_of_order_ignored
                     └─ ordered complete ─┬─ held(S) ────────────────────► held_back
                                          │       └─(approval of S or of a later snapshot)─► applied / superseded / bypassed
                                          ├─ not held, S = D(m) ─────────► applied        (deciding)
                                          ├─ not held, older than D(m),
                                          │  never held ─────────────────► superseded
                                          └─ held, older than D(m) ──────► bypassed       (held, then overtaken by a later approval)
```

- `held_back` is reported only for held snapshots newer than `D(m)` (or when `D(m)` is none): those are the ones awaiting the operator.
- `bypassed` is a held snapshot older than `D(m)`. It was never applied, removes nothing, its missing records never get audit rows from it, and it no longer raises the warning. This is how a sticky-held snapshot leaves `held_back` without its own approval (plan.md, interpretation I2).
- `is_approved` is shown separately and is `approved(S)` of §4.2. An approved snapshot is never `held_back` or `bypassed`. A snapshot approved only after a later approval bypassed it stays `bypassed` with `is_approved = false`; its `reason` ends with `; its own approval came later and has no effect`.

**Monotonicity guarantees** (tested, quickstart §3 "Frozen verdict" rows):

1. For `k ≥ 2`, `exceeds(S_k)` depends only on two immutable snapshot files and the settings row in force at `S_k.started_at`. Lakehouse growth, edits and late record versions cannot change it.
2. For `k = 1`, `threshold_count` can only grow and `threshold_base` is fixed, so `exceeds(S_1)` can only turn from false to true, never back.
3. `blocks` can only be cleared by an approval row, and approvals are append-only. So `held(S)` can only be released by an approval that names `S` or a later ordered complete snapshot.
4. Out-of-order and incomplete snapshots never enter the ordered sequence, so a late file cannot become anyone's predecessor.

Together: **no held-back snapshot ever leaves `held_back` without an explicit approval** (FR-015, FR-016, US2-5, US2-6).

The one movement still possible is the safe direction of guarantee 2: if record versions that were written in Odoo before the first snapshot started arrive in the lakehouse after it, and the ones it lacks push it over the threshold, an applied first snapshot turns `held_back`; its reason states the `lakehouse_first` measure, e.g. `first snapshot: lacks 80 judged lakehouse records, 700 listed (11.4%) > 10%`. The view cannot tell late evidence from on-time evidence and does not need to: either way the snapshot must not apply. Its removals and those of every later snapshot are undone until the operator approves, and the warning fires. Plan.md interpretation I3 explains how this interacts with FR-020.

## 5. Deleted records (temporary view `crm_deleted_ids`, and audit `deleted_crm_records`)

### 5.1 Currently deleted (FR-014, FR-017, FR-021, FR-022)

A record `r` of model `m` is deleted when:

- `D(m)` exists, **and**
- `r ∈ missing(D(m))`, **and**
- no complete snapshot `T` of `m` with `T.started_at > D(m).started_at` contains `r.record_id`. This holds whatever `T`'s status is (`held_back`, `bypassed` or `out_of_order_ignored`): evidence that a record exists always protects it.

### 5.2 Audit row per (model, record id) (FR-019, FR-020, FR-021)

Rows cover every record that is in `missing(S)` for at least one snapshot `S` whose status is `applied` or `superseded`. `held_back`, `bypassed`, `out_of_order_ignored` and `incomplete_ignored` snapshots never create or date an audit row.

- `L(r)` is the latest such snapshot.
- `last_seen_before(r)` is `max(T.started_at)` over complete snapshots `T` that contain the id and started before `L(r)`. It is `-∞` if there is none.

| Column | Definition |
|---|---|
| `model` | `crm.lead` or `res.partner` |
| `record_id` | Odoo id |
| `record_name` | latest known name |
| `expected_revenue`, `status` | latest known values; opportunities only, null for companies |
| `last_odoo_write_date` | `latest_write` |
| `detected_at` | `min(S.started_at)` over `S` with status `applied` or `superseded`, with `last_seen_before(r) < S.started_at ≤ L(r).started_at` and `r ∈ missing(S)` |
| `detection_date` | `CAST(detected_at AS DATE)` |
| `detected_by_snapshot_id` | the snapshot that gives `detected_at` |
| `is_deleted` | §5.1 |
| `restored_at`, `restored_by_snapshot_id` | earliest complete snapshot after `L(r)` that contains the id; null otherwise |
| `removal_reason` | `deleted` for `crm.lead`; `deleted_or_left_scope` for `res.partner` (research R11) |

Invariants, checked by the tests:
- Exactly one row per `(model, record_id)`.
- `detected_at` does not change when a later snapshot also lacks the record.
- `is_deleted = true` exactly for the records in §5.1.

Detection-date stability (FR-020): `detected_at` depends on (a) which snapshots are `applied` or `superseded`, (b) snapshot contents and (c) the record's `latest_write`. (a) never moves towards release (§4.5) and only changes on an explicit approval or the fail-safe of §4.5; (b) is immutable; (c) cannot change for a record that no longer exists in Odoo, except when a version written before the deletion arrives late, which is the FR-014 protection working as specified. Later refreshes, later snapshots that also lack the record, lakehouse growth and edits of other records leave it unchanged (quickstart §3, "Audit stability" rows).

There is one case where a row can show `is_deleted = false` with `restored_at` null: a record that is absent from `D`, but whose latest version was changed after `D` started. It is protected by FR-014, and the next snapshot settles it.

## 6. Changes to existing silver and dimension tables

| Table | Change | Unchanged |
|---|---|---|
| `silver_crm_opportunities` | `FROM crm_lead_latest l WHERE NOT EXISTS (deleted crm.lead with record_id = l.id)` | columns, expectations, archived rows (FR-018) |
| `dim_crm_customer` | `latest` CTE replaced by `res_partner_latest`, with the same `NOT EXISTS` filter for `res.partner` | columns, industry join, archived rows |
| `gold_crm_opportunities`, `gold_store_b2b_monthly` | none: they inherit the exclusion (FR-017) | everything |
| `bronze_odoo_crm_lead`, `bronze_odoo_res_partner` | none (FR-023) | everything |

If an opportunity's customer is deleted, the opportunity keeps its `customer_id` and `customer_name` from the opportunity record. Its `industry`, which comes from `dim_crm_customer`, becomes null (spec edge case).

## 7. Extractor run result (in memory, logged)

`snapshot_result` (one per model attempted):
- `model`, `snapshot_id`, `started_at`, `ids`, `expected_count`
- `file` (local path or null)
- `upload` (`uploaded` | `skipped_no_volume` | `failed` | `not_attempted`)
- `duration_s`
- `status` (`ok` | `failed`), and `error` when failed

The schema is in [contracts/log-events.md](./contracts/log-events.md).

The reconcile model order is fixed: `RECONCILE_MODELS = ("crm.lead", "res.partner")`. Each domain is taken from `MODELS[m][0]` (FR-003).
