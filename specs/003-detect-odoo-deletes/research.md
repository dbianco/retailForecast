# Research — Detect records deleted in Odoo (F3)

Phase 0 output for [plan.md](./plan.md). Each decision follows the template: **Decision**, **Rationale**, **Alternatives considered**. The design starts from the F2 extractor committed on `nsandrin-clean` (`odoo/odoo_extract.py`, `odoo/odoo_client.py`). No live Odoo or Databricks call was made.

Three review warnings in [reviews/specify-review.md](./reviews/specify-review.md) are settled here:

- Approval mechanism and where held-back snapshots are shown: R8 and R9.
- How SC-003 (30 s) is tested without live Odoo: R13.
- Audit rows for companies that leave the reconciled scope: R11.

The fourth warning (tool names in the spec's Assumptions) needs no design decision. The plan keeps those references as project context, as the review allows.

The round-1 plan review ([reviews/round-1/plan-review.md](./reviews/round-1/plan-review.md)) is addressed by the revised R7 and R10 and the new R16 and R17 (frozen threshold verdict), R12 (manual Databricks verification) and plan.md "Spec interpretations and stricter choices" and "Round-1 plan review findings addressed".

---

## R1. How the extractor reads ids

**Decision**: For each reconciled model, the extractor sends these JSON-2 calls through the existing `OdooClient.call`:

1. One `search_count` call: `domain` = the model's domain from `MODELS`, `context = {"active_test": false}`. This gives the expected count.
2. `search` calls with the same `domain` and `context`, `order = "id asc"`, `limit = ID_PAGE` (default 5000) and an increasing `offset`. They stop when a page comes back shorter than `ID_PAGE`.

No `fields_get` or `search_read` call is made. Both methods are already in `READ_METHODS`, so the F2 retry, backoff, `Retry-After` and redaction rules apply unchanged (FR-007). The extractor calls `odoo.call(...)` directly, so `odoo_client.py` does not change.

**Rationale**:
- `search` returns ids only (FR-001).
- `active_test: false` is what the F3 entry asks for. The F2 domain already holds `["active", "in", [True, False]]` for both models. Keeping both is harmless, and it guarantees the same scope as the daily extract (FR-002, FR-003).
- Paging by id keeps each response small. It also makes "Odoo stops answering after the first page" (US2-1) a real code path.
- 700 and 150 ids fit in one page each, so a normal run sends 4 requests (R13).

**Alternatives considered**:
- `search_read` with `fields=["id"]`: it costs more per record and is not what the entry specifies.
- A single `search` call with no limit: simpler, but it has no partial-read path to test, and the payload grows without bound on larger CRMs.
- New `search`/`search_count` wrappers in `odoo_client.py`: they would change a file outside the entry's "touches" list for no gain.

## R2. Completeness check in the extractor

**Decision**: For each model, the order is:

1. Record `started_at` (UTC, from the local clock) immediately before the `search_count` call.
2. Read all id pages.
3. Publish only if `len(ids) == expected_count` and `len(set(ids)) == len(ids)`.

Any other result raises `SnapshotIncomplete`, which fails the model. The run stops at the first failing model and exits 1, the same as F2's `run` loop.

The file is written under a temporary name in the same folder, flushed and fsynced, then renamed to its final name, and only then uploaded. A model that fails leaves no final-named file and uploads nothing (FR-004, US2-1).

**Rationale**:
- The count and the ids come from the same server a few milliseconds apart.
- A record created or deleted between the two calls makes the counts differ, and the model then fails safely instead of publishing a doubtful snapshot. A rerun fixes it.
- Taking `started_at` before the count means every id in the snapshot existed at or after `started_at`. That makes the pipeline's `write_date < started_at − margin` rule (FR-014) safe.

**Alternatives considered**:
- Retrying the model automatically when the counts differ: it adds a loop for a rare case, and the weekly cadence tolerates a manual rerun.
- Using Odoo's server time for `started_at`: JSON-2 has no cheap call that returns it. The 10-minute clock margin (spec Assumptions) covers clock skew between the scheduler machine and Odoo.

## R3. Snapshot file format and location

**Decision**: Each snapshot is one JSON Lines file per model. It holds one `id` row per id, then a single `end` row. Every row repeats the snapshot's metadata, so the file is self-describing (FR-005).

- Local path: `<out>/odoo_reconcile/snapshots/<model_folder>/<model_folder>_ids_<stamp>.jsonl`
- Volume path: `<volume>/odoo_reconcile/snapshots/<model_folder>/…`, which is separate from `<volume>/odoo/` (FR-008).
- `snapshot_id` = the file stem, for example `crm_lead_ids_20261224T060000Z`.

The exact layout is in [contracts/snapshot-files.md](./contracts/snapshot-files.md).

**Rationale**:
- The `end` row is written last. A truncated file, from an interrupted write or upload, loses it and is ignored (spec edge case "Upload interrupted").
- An empty snapshot is still representable: it is just an `end` row with `expected_count = 0`. That lets the pipeline hold it back visibly (FR-015) instead of never seeing it.
- One row per id fits `read_files` and Auto Loader as they are already used for the record extracts.
- A readable `snapshot_id` is easy to type in an approval (R8).

**Alternatives considered**:
- One JSON document per snapshot holding an id array: it would need `explode` in bronze and different parsing from the record extracts.
- A separate manifest file per snapshot: its upload could succeed while the id file's fails, or the reverse, which is exactly the inconsistency this feature must rule out.
- A random UUID for `snapshot_id`: it is unique but awkward to approve by hand. The second-resolution stamp is unique per run. A published snapshot file is never overwritten: if a final-named file already exists (a rerun in the same second), the model fails instead (R17 relies on upload times being fixed).

## R4. Timestamp format of `started_at`

**Decision**: `started_at` uses Odoo's own UTC format, `YYYY-MM-DD HH:MM:SS` (no zone suffix, always UTC), the same as `write_date` in the record extracts.

**Rationale**: The pipeline compares `CAST(started_at AS TIMESTAMP)` with `CAST(write_date AS TIMESTAMP)`. The same format on both sides avoids time-zone parsing differences between Databricks and DuckDB (R12).

**Alternatives considered**: ISO-8601 with `Z`. Both engines probably accept it, but nothing gains from the risk.

## R5. CLI surface and isolation from the daily extract

**Decision**:
- `--reconcile` selects reconciliation mode. It reuses `--out` and `--volume`.
- In this mode the extractor neither reads nor writes `--state`. It never calls `load_state` or `save_state` (FR-006, SC-007).
- `--reconcile` together with `--full` or `--approve-snapshot` is a usage error (exit 2).
- Without `--reconcile` or `--approve-snapshot`, `run()` and every F2 log field behave as today (FR-010).

Details are in [contracts/cli.md](./contracts/cli.md).

**Rationale**:
- Watermarks are bypassed by construction: there is no code path from the reconcile branch to the state file.
- Reusing `--volume` and `make_uploader` keeps one upload mechanism and one test seam (`FakeUploader`).

**Alternatives considered**:
- A separate script (`odoo_reconcile.py`): the entry asks for a mode of the extractor, and a second script would duplicate logging, configuration and upload code.
- A `--mode {incremental,full,reconcile}` option: it would change F2's CLI contract.

## R6. Log events for reconciliation

**Decision**:
- `run_start` gets `mode: "reconcile"` and the state-free fields, with no `state_path`.
- Each model gets one new `snapshot_result` event with: `model`, `snapshot_id`, `started_at`, `ids`, `expected_count`, `file`, `upload`, `duration_s`, `status` and, on failure, a redacted `error`.
- `run_summary` gets `mode: "reconcile"` and `snapshots_published`, alongside the existing fields. `records_total` is the number of ids read.
- Incremental and full runs emit exactly the F2 fields.

Details are in [contracts/log-events.md](./contracts/log-events.md).

**Rationale**:
- `model_result` carries watermark fields that do not apply to reconciliation. A new event avoids `null`-filled watermark fields that would mislead anyone reading the log.
- F2's contract says consumers ignore unknown fields and new events may be added, so this is additive (FR-009, SC-008).

**Alternatives considered**: Reusing `model_result` with `records` meaning ids. It mixes the meanings of two different operations.

## R7. Deciding snapshot, safety threshold and sticky hold (frozen evidence)

*Revised after [reviews/round-1/plan-review.md](./reviews/round-1/plan-review.md): the first version recomputed the threshold against the current lakehouse (`base(m) = count(R(m))` and `judged(S)` by latest write), so a held-back snapshot could drift below the threshold as the lakehouse grew or records were edited, and be applied with no approval.*

**Decision**: Per model, over the **ordered complete snapshots** (complete, not out of order, R17), ordered by `started_at` then `snapshot_id`:

- **Threshold measure for `S_k`, `k ≥ 2` (`threshold_basis = previous_snapshot`)**: `dropped(S_k)` = ids listed by the previous ordered complete snapshot `S_{k−1}` (held back or not) and absent from `S_k`. Denominator: `S_{k−1}.actual_count`. Both come only from two published snapshot files.
- **Threshold measure for `S_1` (`threshold_basis = lakehouse_first`)**: there is no previous snapshot, so the lakehouse is the only evidence. `dropped(S_1)` = lakehouse records whose **earliest** known version (`first_write`, the minimum `write_date` over all bronze versions) is earlier than `S_1.started_at − clock_margin`, and whose id is absent from `S_1`. Denominator: `S_1.actual_count`.
- `exceeds(S)` is true when `|dropped(S)| > max_removal_share × denominator`, or when `S` is empty and there is evidence the model has records (the predecessor listed ids, or a lakehouse record is old enough to be judged). The share and margin are the settings in force when `S` started (R16).
- A snapshot that exceeds is **held back**. So is every later snapshot of that model, until the operator approves that snapshot or a later one: the hold is sticky.
- The **deciding snapshot** is the latest ordered complete snapshot that is not held back. Held snapshots older than it are `bypassed`.
- A record is deleted when it is in `missing(D)` (FR-014: latest version written before `D.started_at − clock_margin`, id absent from `D`) and no later complete snapshot, whatever its status, contains its id.

Exact formulas are in [data-model.md](./data-model.md) §4.

**Rationale**:
- **Frozen verdicts.** A threshold verdict must not change after the fact in the release direction, or a held-back snapshot could be applied without approval (FR-015, FR-016, US2-5, US2-6). Each input is chosen for that:
  - Snapshot files are immutable, so for `k ≥ 2` the verdict cannot change at all: lakehouse growth (72 of 700, then 725 records in the lakehouse), edits in Odoo and late record versions do not enter it.
  - For `S_1`, the denominator is the snapshot's own count (immutable) and the numerator uses `first_write`. Edits add versions with later `write_date`, so `first_write` does not move and no record leaves the set. Late-arriving older versions can only add records. The verdict can therefore only turn from "applied" to "held back", never the reverse.
  - Settings are versioned by `effective_from` and taken at `S.started_at` (R16), so changing the threshold cannot release an existing hold.
  - Snapshots that arrive after a newer one are excluded (R17), so the predecessor of a snapshot never changes.
  - Approvals are append-only, so a hold is released only by an approval row that names the snapshot or a later one.
- **Why compare with the previous snapshot.** Records deleted long ago are absent from every snapshot. Counting all records the snapshot lacks would block every snapshot once cumulative deletions passed 10%. Ids that the previous snapshot listed and this one does not measure exactly the change each snapshot brings, as seen by Odoo itself.
- **Why the previous snapshot even when it is held back.** Comparing with the previous *applied* snapshot is recursive (applied depends on applied). Comparing with the previous complete snapshot and making the hold sticky closes the gap without recursion: two consecutive bad snapshots lacking the same 50% are both held, because the first one blocks.
- **Why the snapshot's own count as denominator.** The spec measures the share of "a model's current records in the lakehouse", which keeps changing. The previous snapshot's count is the closest immutable stand-in: it is what Odoo held at the last reconciliation. When the lakehouse is up to date, it also holds records already deleted but not yet removed, so the lakehouse count is usually larger and the snapshot denominator gives a larger share: the check is at least as strict in the normal case. This is recorded as interpretation I1 in plan.md.
- **What the measure leaves out, and why that is acceptable.** For `k ≥ 2`, a record created after `S_{k−1}` and lacking from `S_k` is not counted. Because the extractor publishes a snapshot only when its id count equals Odoo's own `search_count` (R2), such a record really is gone from Odoo (for example after a restore from backup); removing it matches the CRM. It is still subject to the FR-014 write-date guard, and its share is bounded by one week of new records.
- **Plain window functions.** "Last blocking snapshot", "last approved snapshot" and "predecessor" are running `MAX`es and `LAG` over the snapshot sequence. Both Databricks and DuckDB support those, and no recursive CTE is needed. (Recursive CTE support inside Lakeflow materialized views could not be verified offline.)
- **The cost.** After a held-back snapshot, even a good one waits for approval. That is the conservative outcome US2 asks for, and the operator sees it at once (R9). Approving the newest reviewed snapshot releases the chain; older held snapshots become `bypassed`.
- **Restores.** The "no later complete snapshot contains it" clause covers restores that show up in a snapshot that is itself held back, bypassed or out of order (FR-021).
- **The one remaining movement (fail-safe).** For `S_1` only, record versions written before `S_1` started but ingested after it can push an applied `S_1` over the threshold. It then turns `held_back`, with the same `lakehouse_first` reason any over-threshold first snapshot gets, and nothing it or a later snapshot would remove stays removed until the operator approves. This is the direction FR-015 demands ("MUST NOT apply"), and it is visible through the warn expectation. Plan.md interpretation I3 records its effect on audit rows.

**Alternatives considered**:
- Threshold on `|missing(S)|` against the current lakehouse (the first version of this plan): drifts as the lakehouse grows and records are edited; rejected by the plan review.
- Freezing the lakehouse population by `first_write` for every snapshot, with the lakehouse count as denominator: the numerator becomes monotone, but the denominator grows with late arrivals, so a held snapshot can still drift below the threshold.
- Comparing against the previous *applied* snapshot: exactly right, but recursive. It would need `WITH RECURSIVE` in a materialized view or a Python pipeline file, and neither can be verified without Databricks.
- A stateful decision log (a streaming table that records each verdict the first time it is computed): it depends on the order of refreshes and file arrival, cannot be reproduced in DuckDB, and is reset by a full refresh unless `pipelines.reset.allowed` is turned off, which cannot be verified offline.
- Holding every first snapshot until approved: fully immutable, but it breaks the spec edge case "one opportunity out of 700 is always applied" and SC-001 on the first run.

## R8. Approval mechanism

**Decision**: An approval is a small JSON Lines file in the volume at `odoo_reconcile/approvals/approve_<snapshot_id>.jsonl`. It holds one row: `snapshot_id`, `model`, `approved_at`, `approved_by` and `reason`. The pipeline ingests these files into `bronze_odoo_snapshot_approvals`.

- An approval takes effect only if its `snapshot_id` and `model` match a complete snapshot (FR-016).
- It releases the sticky hold from that snapshot onward (R7); earlier held snapshots become `bypassed`. An approval of an unknown, incomplete, out-of-order (R17) or never-held snapshot has no effect. Approving one snapshot never changes the verdict of a later one: a later snapshot that drops more than the threshold compared with the approved one is held again.

The extractor gets a helper option, `--approve-snapshot SNAPSHOT_ID [--reason TEXT]` (with `--volume`):
- It validates the id format, writes the file and uploads it.
- It needs no Odoo key and makes no Odoo call.
- Uploading the same JSON by hand, through the Catalog UI or `databricks fs cp`, is documented as an equivalent path.

**Rationale**:
- **Names one snapshot.** The approval names one snapshot by construction, so it cannot switch the safeguard off in general.
- **Auditable.** A file in the volume is append-only and shows who approved what, when and why. It goes through the same upload path as snapshots.
- **No pipeline change.** Free Edition users approve without editing the pipeline definition or its configuration.

**Alternatives considered**:
- **A pipeline configuration key** (`crm.reconcile.approved_snapshots`): it needs a pipeline update per approval and leaves no history. In a manually created pipeline (README step 9), an unset `${…}` key makes the SQL fail.
- **A SQL `INSERT` into an approvals table:** pipeline-managed tables cannot be written from outside the pipeline.
- **Editing a constant in `crm_pipeline.sql`:** it mixes code and operations, and every approval would become a commit.

## R9. Where held-back snapshots are shown

**Decision**: Held-back snapshots appear in three places, in increasing order of how much the operator has to do:

1. **Pipeline UI.** A published materialized view, `crm_reconcile_snapshot_status`, has one row per snapshot, including incomplete ones. It carries a warn-only expectation, `CONSTRAINT snapshot_not_held_back EXPECT (status <> 'held_back')`. Each refresh with a held-back snapshot then shows a warning count on that table in the pipeline graph and the event log. No row is dropped and the update does not fail.
2. **SQL.** The status view gives the reason, the share it would remove, the snapshot that started the hold and the approval state. The README documents one query for it.
3. **Run log (extractor side).** The extractor cannot know the threshold outcome, because the decision is made in the pipeline. Its run summary says the snapshots were *published*, and the README says that publication is not application.

**Rationale**:
- The pipeline UI is where the operator already checks the CRM refresh and its expectations (README "Pipeline").
- A warn expectation is the native, code-free way to surface a condition without blocking the other tables (FR-015 "keep using the previous decision").
- One status table also explains *why* nothing was removed in the other ignored cases: incomplete snapshots, or no snapshot at all.

**Alternatives considered**:
- A failing expectation (`ON VIOLATION FAIL UPDATE`): it would stop the whole pipeline, retail tables included, because of one held snapshot.
- A dashboard widget: useful later, but it makes the published dashboard depend on an operator-facing table, and FR-017 forbids changes to the dashboard logic.
- Email alerts: Free Edition has no simple native path. The pipeline UI is enough for a weekly check.

## R10. Detection date and restored records

**Decision**: For a record that is or was deleted, take the latest non-held snapshot `L` in which the record is in `missing(L)`. Then:

- `detected_at` is the `started_at` of the earliest non-held complete snapshot that comes after the record's last sighting before `L`, comes no later than `L`, and has the record in its `missing` set.
- The detection date is that value as a UTC date. The detecting snapshot is that snapshot's `snapshot_id`.
- If a complete snapshot after `L` contains the id, the row shows `is_deleted = false`, together with `restored_at` and `restored_snapshot_id`.
- There is one row per (model, id): the latest deletion streak.

Formulas are in [data-model.md](./data-model.md) §5.

**Rationale**:
- The inputs of `detected_at` are: snapshot contents (immutable), the record's latest `write_date`, and which snapshots are `applied` or `superseded`. A deleted record gets no new versions in Odoo, so its latest `write_date` changes only if a version written before the deletion arrives late, which is the FR-014 protection doing its job. Which snapshots are applied never moves towards release without an approval (R7), and an approval only adds snapshots later than every applied one, so it cannot move an existing date.
- Later refreshes, lakehouse growth, edits of other records, and later snapshots that also lack the id therefore keep the same minimum (FR-020, US3-2). A restore moves the row to `is_deleted = false` (FR-021, US3-3).
- Only `applied` or `superseded` snapshots count, never `held_back`, `bypassed` or ignored ones, so the date is that of the first *applied* detection, as FR-020 requires.
- *Correction after the round-1 plan review:* the first version said "the inputs for a deleted record cannot change" while the held status they depend on was recomputed against a moving lakehouse. With the frozen verdict of R7 the claim holds, apart from the `S_1` fail-safe recorded in plan.md interpretation I3.

**Alternatives considered**:
- Using the pipeline refresh time: it changes on every rerun (spec Assumptions).
- Using the first snapshot that ever lacked the id, held back or not: that may be a snapshot that was never applied.

## R11. Audit rows for companies that leave the reconciled scope

**Decision**: `deleted_crm_records` has a `removal_reason` column:
- `deleted` for `crm.lead`, whose reconciled scope is every record, archived included, so absence can only mean deletion.
- `deleted_or_left_scope` for `res.partner`, whose scope is companies only. A company turned into an individual contact disappears from the snapshot exactly like a deleted one.

The table comment, the column comment and the README audit paragraph all say what this value means and how to check in Odoo.

**Rationale**:
- The reconciliation reads ids only within the extract's scope (FR-003), so it cannot tell the two cases apart.
- Telling them apart would need a second, unscoped `res.partner` search and a comparison in the extractor, which the entry does not ask for.
- An honest label answers the review warning: people asking "why did this customer vanish?" are told it was deleted *or* is no longer a company.

**Alternatives considered**:
- An extra unscoped `search` for partners to classify out-of-scope ids: extra calls and logic for a rare case. It is noted in the README's next steps instead.
- Leaving the meaning to the README only: the people who query the table may never read it.

## R12. Testing pipeline SQL without Databricks

**Decision**:
- Add `duckdb` (pinned; 2.0.1 is the latest on PyPI as of 2026-12-24, with Python 3.11 wheels) to `requirements-test.txt`.
- Add `tests/pipeline/`. Its harness reads `src/pipeline/crm_pipeline.sql`, splits it into statements, and converts each statement into DuckDB form:
  - `CREATE OR REFRESH MATERIALIZED VIEW name [(constraints)] COMMENT '…' AS <query>` and `CREATE TEMPORARY VIEW` both become `CREATE VIEW name AS <query>`. Expectations are evaluated by separate test assertions where they matter.
  - Streaming tables and views that read `read_files` are replaced by fixture tables loaded from Python rows (bronze record versions, `bronze_odoo_ids`, approvals, `dim_crm_tag`, `dim_crm_industry`, `dim_store`, `gold_daily_sales`).
  - A small, explicit translation table covers the Databricks-only functions already in the file: `try_element_at` becomes a DuckDB macro, `explode(` becomes `unnest(`, and two-argument `DATEDIFF(a, b)` becomes `datediff('day', b, a)`.
- New F3 SQL must stay in the subset both engines share: CTEs, window functions (including `LAG` and running `MAX`), `QUALIFY`, `NOT EXISTS`, `CAST`, `CASE`, `COALESCE`, and minute arithmetic on `clock_margin_minutes` in one form both engines accept (for example `started_at - clock_margin_minutes * INTERVAL '1' MINUTE`; the DuckDB tests confirm the form offline and the Databricks verification confirms it on serverless). Then only the translations listed above are needed.

**Rationale**:
- FR-025 asks for automated tests on local pipeline data.
- The decision logic (R7, R10) is the riskiest part of the feature. It must be exercised by the real SQL, not by a Python re-implementation that could drift from it.
- DuckDB runs in-process in well under a second, so the CI `test` job's 1-minute step timeout holds.

**Alternatives considered**:
- **Python re-implementation tests:** they test a copy, not the SQL that runs.
- **`pyspark` locally:** a JVM plus about 300 MB, too slow for the 1-minute CI step, and it still lacks the Lakeflow statements.
- **Databricks integration tests:** forbidden (no live Databricks calls), and they need secrets.

**Residual risk**: The Lakeflow-specific syntax (`CREATE TEMPORARY VIEW` inside a pipeline, expectations on a materialized view, `read_files` with an explicit `schema` on a folder that may be empty, `_metadata.file_modification_time` in a streaming table) is checked only by `sqlfluff` parsing (databricks dialect) and by documentation. SC-001 end to end and the R14 empty-folder safety therefore depend on a real pipeline run.

**Decision for the residual risk**: the manual Databricks verification is an explicit, required task in tasks.md, not an implicit "after merge readiness" step. It follows [quickstart.md](./quickstart.md) §4, which lists each check, its pass condition and the evidence to record in `specs/003-detect-odoo-deletes/verification/databricks-run.md` (pipeline update id, timestamps, query outputs, event-log expectation counts). Until that file exists with every check passed, the feature is reported as "offline-verified, Databricks verification pending", never as complete. The task is run by the operator; development and CI still make no live call.

## R13. Verifying the 30-second target (SC-003) without live Odoo

**Decision**: SC-003 is checked in two complementary ways:

1. **Automated: a request budget.** A test seeds the fake Odoo with 700 `crm.lead` and 150 `res.partner` ids and runs `--reconcile` with an upload destination. It asserts:
   - exactly 4 Odoo requests (`search_count` and `search` per model);
   - no `fields_get` or `search_read` call;
   - a timed run whose wall-clock time, measured through a fake monotonic clock that advances 2 s per request, reports `run_summary.duration_s < 30`.

   This fixes the design's cost: 4 round trips, each with a payload of at most a few KB. A regression, such as reading fields or paging by 80, fails CI.
2. **Manual acceptance: a measurement.** After implementation, the operator runs `python odoo/odoo_extract.py --reconcile --out ./extract` against the local Docker Odoo seeded with the README data. They record `run_summary.duration_s` as check V3 in `verification/databricks-run.md` (quickstart §4). This is the measurement SC-003 literally asks for ("against a local Odoo"). It is a release check, not a CI gate, because development and CI make no live Odoo calls.

**Rationale**:
- CI must stay offline. A request budget is the part of the 30 s target that code controls.
- A local Odoo answers a `search` of 700 ids in tens of milliseconds, so 4 requests leave more than two orders of magnitude of headroom.
- The simulated 2 s per request is a deliberately pessimistic latency that still fits.

**Alternatives considered**:
- Real sleeps in the fake server: they slow the suite (F2's SC-007 keeps extractor tests under 10 s) and prove nothing more than the fake clock does.
- Leaving SC-003 to the manual run alone: a regression would go unnoticed until the next manual check.

## R14. Making empty snapshot folders safe for the pipeline

**Decision**:
- `bronze_odoo_ids` and `bronze_odoo_snapshot_approvals` use `read_files` with an explicit `schema` (not `schemaHints`), so Auto Loader never has to infer a schema from an empty folder.
- `src/01_generate_data.py`, which every setup runs in Databricks (README step 4), creates the empty folders `odoo_reconcile/snapshots/` and `odoo_reconcile/approvals/` in the volume with `os.makedirs(..., exist_ok=True)`. When it runs locally, it creates them under its output folder.
- The README offline path (pre-extracted `data/odoo/`) gains no snapshot, so the pipeline removes nothing (FR-022).

**Rationale**:
- A streaming table over a missing path fails the pipeline update. Every fresh setup, offline or not, must keep working.
- Creating the folders where the volume is first populated avoids a new setup step.

**Alternatives considered**:
- Committing placeholder files under `data/`: the offline path uploads `data/odoo/` folders by hand, and a placeholder file would be ingested as a malformed snapshot.
- Telling the operator to create the folders by hand: it is easy to forget, and the pipeline would fail.

## R15. Settings: threshold and clock margin

**Decision**: A published materialized view, `crm_reconcile_settings`, at the top of the reconciliation section of `crm_pipeline.sql`, holds the settings as a versioned list (R16). Its first row is `effective_from = 1970-01-01 00:00:00`, `max_removal_share = 0.10`, `clock_margin_minutes = 10`. The decision views join each snapshot to the row in force at its `started_at`. The README names the view and its defaults.

**Rationale**:
- The values are configurable and visible in the catalog. No unresolved `${…}` variables can break a manually created pipeline (R8).
- The view is testable in DuckDB.

**Alternatives considered**:
- Pipeline configuration keys: SQL fails when they are unset, they would also need `databricks.yml` and README step 9 changes, and they have no history, so changing one would re-judge every past snapshot.
- Hard-coded literals in several places: they drift apart.

## R16. Settings changes never re-judge past snapshots

**Decision**: `crm_reconcile_settings` is an append-only list of rows with `effective_from`, `max_removal_share` and `clock_margin_minutes`. Each snapshot uses the row with the greatest `effective_from ≤ started_at`. To change a value, the operator adds a row with an `effective_from` later than its deployment; existing rows are never edited or removed. A pipeline test asserts that the first row is the default, that `effective_from` values are strictly increasing, and that every share is in `(0, 1]` and every margin ≥ 0.

**Rationale**: With a single settings row, raising the threshold from 10% to 20% would silently release every snapshot held between 10% and 20%: a general switch-off of the safeguard, which FR-016 forbids. Versioned settings freeze the threshold each snapshot was judged with. A held snapshot is then released only by an approval that names it.

**Alternatives considered**:
- One row, with a README warning: it relies on the operator remembering the effect.
- Storing the threshold in each snapshot file: the extractor does not own the threshold, and an operator could not change it for future snapshots without changing the extractor.

## R17. Snapshots that arrive out of order

**Decision**: `bronze_odoo_ids` keeps `_metadata.file_modification_time` as `source_modified_at`; a snapshot's `uploaded_at` is the earliest value over its rows. A complete snapshot that reached the volume after a complete snapshot of the same model that started later is `out_of_order_ignored`: it never decides, is never a predecessor, never releases a hold and cannot be approved. Its ids still protect records from removal (data-model §5.1), because evidence that a record exists is always safe to use. The snapshot-files contract states that the extractor never overwrites a published snapshot file and that operators must not re-upload one.

**Rationale**: The threshold for `S_k` compares with its predecessor (R7). If an older snapshot could slip in between two existing ones later, the predecessor of a held snapshot would change and its verdict could clear, for example when the late snapshot already lacks most of the records the held one lacks. Ordering by `started_at` but excluding late arrivals keeps every predecessor fixed. Upload times are file metadata that a full refresh reads again unchanged, unlike `_ingested_at`.

**Alternatives considered**:
- Ordering by upload time instead of `started_at`: a late, older snapshot would then become "newest" and decide, with stale contents.
- Comparing `S_k` with every earlier snapshot: immune to insertions, but cumulative deletions since the first snapshot would block forever.
- Ignoring the problem: a weekly scheduler rarely uploads out of order, but a manual re-run of a failed upload can, and that is exactly when the operator is not watching.

**Residual risk**: the rule assumes that a file uploaded earlier is not ingested in a later refresh than a file uploaded after it. Auto Loader lists and ingests every new file at each refresh, so this would need a listing miss; check V6 in quickstart §4 confirms on Databricks that the verdict stays frozen across normal and full refreshes.
