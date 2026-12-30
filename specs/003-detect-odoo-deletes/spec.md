# Feature Specification: Detect records deleted in Odoo

**Feature Branch**: `nsandrin-clean` (spec directory `003-detect-odoo-deletes`; no new branch)

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "F3. Detect records deleted in Odoo. The extract captures changes through `write_date`, so archived records arrive but records deleted in Odoo do not. Deleted opportunities stay in the lakehouse forever. User story: as a sales manager, I want opportunities deleted in Odoo to disappear from the dashboard, so that pipeline figures match what I see in the CRM. Scope: a lightweight reconciliation mode in the extractor (`--reconcile`) that fetches all current ids per model with `search` (ids only, with `active_test` false in the context so archived records are included) and writes them as an id snapshot file; in the pipeline, a `bronze_odoo_ids` table and a change in `silver_crm_opportunities` and `dim_crm_customer` to drop ids missing from the latest snapshot, keeping them in a `deleted_crm_records` audit table; run reconciliation weekly, incremental extracts stay daily. Acceptance: deleting an opportunity in Odoo and running `--reconcile` plus the pipeline removes it from `gold_crm_opportunities` and records it in the audit table with the detection date; archived (lost) opportunities are not treated as deleted; reconciliation of 700 opportunities and 150 companies takes under 30 seconds. Touches `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, README pipeline section." Operator constraints: build on the F2 extractor committed on `nsandrin-clean` (`specs/002-reliable-odoo-extractor`); incomplete or failed snapshots must never cause mass deletion; consider archived records and records created after a snapshot was taken; no live Odoo or Databricks calls during development or testing; `specs/001-ci-pipeline` and `specs/002-reliable-odoo-extractor` are not modified; `.specify/memory/constitution.md` is an unfilled template and is not project policy.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Opportunities deleted in Odoo disappear from the dashboard (Priority: P1)

A salesperson deletes a duplicate or mistaken opportunity in Odoo. After the next weekly reconciliation and pipeline run, the opportunity is gone from the CRM tables behind the dashboard and Genie: it no longer counts toward pipeline value, won or lost deals, or per-store B2B figures. The sales manager sees the same opportunities on the dashboard as in the CRM.

**Why this priority**: This is the reason for the feature. Without it, deleted opportunities inflate pipeline figures forever and the dashboard cannot be trusted against the CRM.

**Independent Test**: Using recorded Odoo responses (no live Odoo), build a snapshot that lacks one opportunity the lakehouse already holds, run the pipeline logic on test data, and confirm that the opportunity is missing from the current opportunities, the gold opportunities and the per-store monthly B2B figures, and that every other opportunity is unchanged.

**Acceptance Scenarios**:

1. **Given** opportunity 42 has been extracted into the lakehouse and is then deleted in Odoo, **When** reconciliation runs and the pipeline refreshes, **Then** opportunity 42 no longer appears in the current opportunities, in the gold opportunities or in the per-store monthly B2B figures.
2. **Given** a company that is a customer has been extracted and is then deleted in Odoo, **When** reconciliation runs and the pipeline refreshes, **Then** the company no longer appears in the customer dimension.
3. **Given** a reconciliation in which every opportunity and company the lakehouse holds is still present in Odoo, **When** the pipeline refreshes, **Then** no record is removed and the CRM tables are identical to a run without reconciliation.
4. **Given** reconciliation has never run, **When** the pipeline refreshes, **Then** no record is removed and the CRM tables behave exactly as before this feature.

---

### User Story 2 - A bad snapshot never wipes the pipeline (Priority: P1)

The pipeline operator relies on reconciliation not to cause damage. A snapshot that was interrupted, failed part-way, came back empty or would remove an implausibly large share of records must never remove data. Archived (lost) opportunities and records created or changed after the snapshot was taken must never be treated as deleted.

**Why this priority**: A wrongful mass removal would empty the dashboard and erase the sales history it shows. Preventing that matters as much as removing genuinely deleted records.

**Independent Test**: Feed the pipeline logic a set of crafted snapshots (truncated, empty, missing a completion marker, older than recent changes, lacking archived ids, lacking more than the safety threshold of records) and confirm that none of them removes a record that should stay, and that each is reported as held back or ignored.

**Acceptance Scenarios**:

1. **Given** a reconciliation run that fails part-way through reading opportunity ids (for example, Odoo stops answering after the first page), **When** the run ends, **Then** no opportunity snapshot is published, the run reports failure, and the next pipeline run removes nothing based on it.
2. **Given** a snapshot whose id count does not match the count Odoo reported for the same model, or that lacks its completion evidence, **When** the pipeline refreshes, **Then** the snapshot is ignored and nothing is removed because of it.
3. **Given** a lost opportunity that Odoo has archived, **When** reconciliation runs, **Then** its id is in the snapshot and it stays in the lakehouse with status lost.
4. **Given** an opportunity created in Odoo after the snapshot started and extracted by a later daily run, **When** the pipeline refreshes with that snapshot as the latest, **Then** the opportunity stays in the lakehouse even though its id is absent from the snapshot.
5. **Given** a complete snapshot that would remove more than the safety threshold of a model's records, **When** the pipeline refreshes, **Then** no record of that model is removed, the snapshot is reported as held back for operator review, and the previous state of the tables is kept.
6. **Given** a snapshot held back by the safety threshold, **When** the operator explicitly approves that specific snapshot, **Then** the next pipeline refresh applies it.

---

### User Story 3 - Every removal leaves an audit trail (Priority: P2)

When a sales manager or analyst asks why an opportunity or customer vanished from the dashboard, the operator can find it in an audit table that records what was removed, which Odoo model it came from, its last known details and the date the deletion was detected.

**Why this priority**: Removals are silent from the dashboard's point of view. An audit trail lets people explain changes in pipeline figures and spot wrongful removals, but the feature already delivers its core value without it.

**Independent Test**: After a test pipeline run that removes one opportunity and one company, query the audit table and confirm one row for each, with model, id, last known name, the detection date and the snapshot that detected it.

**Acceptance Scenarios**:

1. **Given** opportunity 42 is removed by reconciliation, **When** the audit table is queried, **Then** it holds one row for opportunity 42 with the model, the id, its last known name, revenue and status, the date the deletion was detected and an identifier of the detecting snapshot.
2. **Given** opportunity 42 was recorded as deleted last week, **When** later weekly snapshots also lack it, **Then** the audit table still holds a single row for it and its detection date does not change.
3. **Given** an id recorded as deleted reappears in a later complete snapshot (for example, the record was restored in Odoo), **When** the pipeline refreshes, **Then** the record returns to the CRM tables with its latest known version and the audit table shows that it is no longer considered deleted.

---

### User Story 4 - Operators can run and schedule reconciliation (Priority: P2)

The operator runs reconciliation with one extractor option, sees its progress and outcome in the same machine-readable log as the daily extract, and finds in the README how reconciliation fits next to the daily incremental extract and how to schedule it weekly.

**Why this priority**: Reconciliation only helps if it runs regularly and its outcome is visible; the mechanics are simple once the core behaviour exists.

**Independent Test**: With a mocked Odoo, run the extractor in reconciliation mode with and without an upload destination, and confirm the snapshot files written, the log events, the exit status, and that the incremental watermarks are untouched.

**Acceptance Scenarios**:

1. **Given** a reachable Odoo with 700 opportunities and 150 companies, **When** the operator runs the extractor in reconciliation mode with an upload destination, **Then** one complete snapshot per reconciled model is uploaded, the run log reports the number of ids per model and the total duration, and the run exits successfully.
2. **Given** any reconciliation run, **When** it finishes (successfully or not), **Then** the incremental watermarks are exactly as they were before the run.
3. **Given** reconciliation run without an upload destination, **When** it finishes, **Then** snapshot files are written locally only and nothing is uploaded.
4. **Given** the README pipeline section, **When** an operator reads it, **Then** it explains the reconciliation mode, the weekly schedule next to the daily extract, the safety threshold and how to approve a held-back snapshot, and the audit table.

---

### Edge Cases

- **Snapshot interrupted or failed part-way**: nothing is published for a model whose ids were not all read; a model already completed and published in the same run stays valid on its own (snapshots are judged per model).
- **Upload interrupted**: a snapshot file that was not fully uploaded, or that lacks its completion evidence, is ignored by the pipeline.
- **Empty snapshot**: a snapshot with zero ids for a model that has records in the lakehouse is never applied automatically; it falls under the safety threshold.
- **Archived records**: archived (inactive) records, including lost opportunities, are part of every snapshot and are never treated as deleted.
- **Records created or changed after the snapshot started**: an id is judged only if its latest known version was last changed in Odoo before the snapshot started (with a safety margin for clock differences); newer records are left alone until a later snapshot covers them.
- **Records extracted for the first time after the snapshot**: same rule; absence from an older snapshot never removes them.
- **Old snapshots**: if no newer snapshot exists, the latest complete snapshot keeps applying; deletions it already detected stay detected, and records created since are protected by the rule above.
- **Several snapshots for the same model**: only the latest complete, non-held-back snapshot for each model decides what is currently deleted; uploading the same snapshot twice has no further effect.
- **Restored records**: an id that reappears in a later complete snapshot returns to the CRM tables; Odoo never reuses ids, so a reappearing id is the same record.
- **Customer deleted while opportunities still reference it**: the opportunities stay (unless themselves deleted) and show no customer attributes from the customer dimension.
- **Company turned into an individual contact**: it falls outside the reconciled scope of companies and is treated like a removed customer, consistent with the extract, which only reads companies.
- **Leads vs opportunities**: the snapshot covers all records of the opportunity model, including leads; gold tables continue to show only opportunities.
- **Odoo temporarily unavailable**: reconciliation uses the same retry behaviour as the daily extract; if retries are exhausted, the run fails without publishing an incomplete snapshot.
- **Safety threshold on small models**: very small removals (for example, one opportunity out of 700) are always applied; the threshold only stops large shares.

## Requirements *(mandatory)*

### Functional Requirements

**Reconciliation run (extractor)**

- **FR-001**: The extractor MUST offer a reconciliation mode, selected with one option, that reads the ids of all current records of the opportunity model and of the company scope of the partner model, without reading other fields.
- **FR-002**: The reconciliation MUST include archived records, so that lost opportunities and archived companies are always present in the snapshot.
- **FR-003**: The reconciled scope of each model MUST match the scope the daily extract reads for that model (for partners, companies only), so that a record is never judged against a narrower set than the one it was extracted from.
- **FR-004**: For each reconciled model, the run MUST record the moment the snapshot started and the number of records Odoo reports for the scope, and MUST publish the snapshot only if the number of ids read equals that count; otherwise the model fails and no snapshot is published for it.
- **FR-005**: Each published snapshot MUST carry its own completion evidence (model, start time, expected count, actual count, a snapshot identifier), so that the pipeline can tell a complete snapshot from a partial or corrupted one without outside information.
- **FR-006**: A reconciliation run MUST NOT read or change the incremental watermarks.
- **FR-007**: A reconciliation run MUST use the extractor's existing retry, failure and secret-masking behaviour from F2; an exhausted retry fails the model, the run stops at the first failing model, and the run exits with a failure status.
- **FR-008**: With an upload destination, snapshots MUST be uploaded to a dedicated location separate from the record extracts; without one, they MUST be written locally only.
- **FR-009**: A reconciliation run MUST log its start, one result per model (ids read, expected count, file, upload outcome, duration, status) and a run summary, in the same machine-readable log format as the daily extract.
- **FR-010**: The daily incremental extract MUST behave exactly as before when reconciliation mode is not selected.

**Pipeline**

- **FR-011**: The pipeline MUST ingest every published snapshot into a bronze table of Odoo ids, keeping the model, the id, the snapshot identifier, the snapshot start time and its completion evidence.
- **FR-012**: The pipeline MUST consider only complete snapshots (actual count equals expected count, completion evidence present and consistent) and MUST ignore any other snapshot entirely.
- **FR-013**: For each model, the pipeline MUST decide deletions using only the latest complete snapshot that is not held back.
- **FR-014**: A record MUST be treated as deleted only if all of the following hold: its id is absent from the deciding snapshot, its latest known version was last changed in Odoo before that snapshot started minus a safety margin, and it is not present in any later complete snapshot.
- **FR-015**: If applying a snapshot would remove more than the safety threshold of a model's current records in the lakehouse, the pipeline MUST NOT apply it, MUST keep using the previous decision for that model, and MUST make the held-back snapshot visible to the operator; an empty snapshot for a model with records always counts as exceeding the threshold.
- **FR-016**: The operator MUST be able to explicitly approve a specific held-back snapshot so that the next pipeline refresh applies it; approval MUST name the snapshot, not disable the safeguard in general.
- **FR-017**: The current opportunities table and the customer dimension MUST exclude records treated as deleted; tables built on them (gold opportunities, per-store monthly B2B figures, dashboard, Genie) MUST reflect the exclusion without separate changes to their logic.
- **FR-018**: Archived records MUST continue to appear in the current opportunities table and the customer dimension with their archived status, exactly as today.
- **FR-019**: The pipeline MUST keep an audit table with one row per deleted record: model, id, last known name, for opportunities the last known revenue and status, the detection date, the detecting snapshot identifier and whether the record is still considered deleted.
- **FR-020**: The detection date MUST be the start date of the first applied snapshot that detected the deletion, and MUST NOT change on later refreshes or later snapshots that also lack the record.
- **FR-021**: If a record treated as deleted reappears in a later complete snapshot, it MUST return to the CRM tables with its latest known version, and its audit row MUST show that it is no longer considered deleted.
- **FR-022**: When no complete snapshot exists for a model, the pipeline MUST remove nothing for that model.
- **FR-023**: Bronze record versions MUST NOT be deleted or altered; deletion is reflected only in silver, dimension, gold and audit tables, so a wrongful removal can be undone by a later snapshot without re-extracting.

**Operations and documentation**

- **FR-024**: The README pipeline section MUST describe reconciliation mode, its weekly schedule next to the daily incremental extract, the snapshot location, the completeness and safety-threshold safeguards, how to approve a held-back snapshot, and the audit table; it MUST replace the statement that hard deletes are not captured.
- **FR-025**: The behaviour in this specification MUST be verifiable with automated tests that use a mocked Odoo and local pipeline test data, without live Odoo or Databricks calls.

### Key Entities

- **Id snapshot**: the complete list of ids that existed in Odoo for one model's extract scope at a point in time. Attributes: model, snapshot identifier, start time, expected count, actual count, the ids. Archived records are included. Published only when complete.
- **Odoo id (bronze)**: one row per id per published snapshot, with the snapshot's identifier, start time and completion evidence. Append-only.
- **Deciding snapshot**: per model, the latest complete snapshot that is not held back (or that the operator approved). Derived, not stored separately.
- **Held-back snapshot**: a complete snapshot that would remove more than the safety threshold of a model's records; visible to the operator until approved or superseded.
- **Snapshot approval**: an operator's explicit decision that names one held-back snapshot to be applied.
- **Deleted CRM record (audit)**: one row per record treated as deleted: model, id, last known name, last known revenue and status (opportunities), detection date, detecting snapshot, still-deleted flag.
- **Current opportunity / customer**: existing silver and dimension rows; now exclude records treated as deleted while keeping archived ones.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After deleting an opportunity in Odoo and running one reconciliation and one pipeline refresh, the opportunity is absent from the gold opportunities and present in the audit table with its detection date; verified by an automated test on recorded data and by the README walkthrough.
- **SC-002**: 100% of archived (lost) opportunities present in the lakehouse before a reconciliation are still present, with status lost, after it.
- **SC-003**: Reconciliation of 700 opportunities and 150 companies completes in under 30 seconds against a local Odoo, measured from run start to run summary.
- **SC-004**: In automated tests covering a truncated snapshot, an empty snapshot, a snapshot without completion evidence, a failed or interrupted run and a snapshot exceeding the safety threshold, zero records are removed.
- **SC-005**: In automated tests, zero records created or changed after a snapshot started are removed because of that snapshot.
- **SC-006**: After the change, pipeline counts of opportunities and customers equal the counts in Odoo (including archived records) after each weekly reconciliation, with a difference of zero for records unchanged since the snapshot started.
- **SC-007**: A reconciliation run leaves the incremental watermark state byte-for-byte unchanged.
- **SC-008**: An operator can tell from the run log alone, without opening any file, how many ids each model returned, whether each snapshot was published, and whether the run succeeded.

## Assumptions

- Reconciliation covers the two models the pipeline exposes to users: opportunities (all records of the opportunity model, including leads) and companies (the partner model limited to companies). Tags, stages, teams, lost reasons, contact tags and users are out of scope; their deletion is rare and they are only used as lookups.
- Odoo never reuses record ids, so an id that reappears is the same record.
- The safety threshold defaults to 10% of a model's current records in the lakehouse, and the safety margin for clock differences defaults to 10 minutes; both are configurable by the operator. Removing one opportunity out of 700 is therefore always applied.
- "Detection date" is the start date (UTC) of the snapshot that first detected the deletion, not the date of the pipeline refresh, so reruns do not change it.
- The weekly reconciliation is scheduled by the operator on a machine that can reach Odoo (as the daily extract is), for example the same scheduler that runs the daily extract; the Databricks job keeps refreshing the pipeline daily, and deletions appear at the first refresh after a weekly snapshot is uploaded.
- The F2 extractor committed on `nsandrin-clean` (retries, JSON-lines logging, secret masking, per-model failure handling) is the base; reconciliation reuses it and does not change the daily extract.
- The approval mechanism for held-back snapshots (for example, a pipeline setting or a small approval file naming the snapshot) is chosen in planning; it must name a specific snapshot.
- Deletion within the week before reconciliation is acceptable latency for the sales manager; real-time deletion is out of scope.
- Pre-extracted data shipped in `data/odoo/` contains no snapshots; with no snapshot, the pipeline removes nothing (FR-022), so the offline path in the README keeps working.
- `.specify/memory/constitution.md` is an unfilled template and imposes no constraints on this feature.
