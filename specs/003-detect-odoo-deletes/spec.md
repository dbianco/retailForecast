# Feature Specification: Detect Records Deleted in Odoo

**Feature Branch**: `003-detect-odoo-deletes`

**Created**: 2026-12-18

**Status**: Completed (2026-12-18), workspace gates pending

**Input**: User description: "F3. Detect records deleted in Odoo. The extract captures changes through the last-modified date, so archived records arrive but records deleted in Odoo do not. Deleted opportunities stay in the lakehouse forever. As a sales manager, I want opportunities deleted in Odoo to disappear from the dashboard, so that pipeline figures match what I see in the CRM. Add a lightweight reconciliation run (weekly) that snapshots the ids currently present in Odoo (archived included), drops records missing from the latest snapshot from the opportunity and customer data, and keeps them in an audit table with the detection date."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Deleted opportunities leave the pipeline figures (Priority: P1)

A sales manager deletes an opportunity in the CRM (for example a duplicate or a test deal). After the next reconciliation and data refresh, that opportunity no longer appears in the dashboard or in any pipeline figure, so the numbers match what the manager sees in the CRM.

**Why this priority**: This is the core value. Today deleted opportunities stay in the figures forever and inflate the pipeline.

**Independent Test**: Delete one opportunity in the CRM, run the reconciliation and the data refresh, and confirm the opportunity is absent from the opportunity reporting data and the pipeline totals drop by its value.

**Acceptance Scenarios**:

1. **Given** an opportunity present in the reporting data, **When** it is deleted in the CRM and reconciliation plus the data refresh run, **Then** it no longer appears in the reporting data for opportunities.
2. **Given** a deleted opportunity, **When** the refresh completes, **Then** pipeline figures per store and month no longer include its expected revenue.
3. **Given** several opportunities deleted between two reconciliations, **When** reconciliation runs, **Then** all of them are removed in the same refresh.

---

### User Story 2 - Archived (lost) opportunities are kept (Priority: P1)

Lost deals are archived in the CRM, not deleted, and they are needed for win/loss analysis. Reconciliation must never treat an archived record as deleted.

**Why this priority**: Wrongly removing lost deals would silently corrupt win-rate reporting, which is worse than the original problem.

**Independent Test**: Archive an opportunity in the CRM, run reconciliation and refresh, and confirm it is still in the reporting data and not in the audit table.

**Acceptance Scenarios**:

1. **Given** an archived opportunity, **When** reconciliation and the refresh run, **Then** it stays in the reporting data and is not recorded as deleted.
2. **Given** an archived customer company, **When** reconciliation and the refresh run, **Then** it stays in the customer data.

---

### User Story 3 - Audit trail of deletions (Priority: P2)

A data owner can see which records were detected as deleted, of which kind, and when the deletion was detected, to explain why a figure changed.

**Why this priority**: Makes removals explainable and reviewable, but the figures are already correct without it.

**Independent Test**: After a deletion is reconciled, query the audit data and find the record with its kind, identifier and detection date.

**Acceptance Scenarios**:

1. **Given** a record detected as deleted, **When** the refresh completes, **Then** the audit data holds its kind, identifier and the date it was first detected missing.
2. **Given** a record already in the audit data, **When** later reconciliations run, **Then** its original detection date is preserved and no duplicate entry is created.

---

### User Story 4 - Cheap weekly reconciliation next to daily extracts (Priority: P2)

The reconciliation is a separate, lightweight run, scheduled weekly, while the regular incremental extract keeps running daily and is unchanged.

**Why this priority**: Keeps cost and load on the CRM low; deletions are acceptable to show with up to a week of delay.

**Independent Test**: Run reconciliation on a CRM with 700 opportunities and 150 companies and measure the elapsed time.

**Acceptance Scenarios**:

1. **Given** 700 opportunities and 150 companies, **When** reconciliation runs, **Then** it completes in under 30 seconds.
2. **Given** reconciliation has not run, **When** the daily incremental extract and refresh run, **Then** they behave exactly as before.

---

### Edge Cases

- A record is deleted in the CRM and a later incremental extract still carries an older version of it: the latest snapshot decides, so it stays removed.
- The reconciliation run fails partway or returns no ids because of a CRM error: it must not produce a snapshot that would make every record look deleted; the previous snapshot stays in force.
- The CRM legitimately has zero records of a kind: this must be distinguishable from a failed run.
- A record is created after the snapshot but before the next refresh: it must not be treated as deleted just because it is missing from the older snapshot.
- A record previously detected as deleted reappears in a later snapshot (restored): it returns to the reporting data and the audit data reflects that it is no longer deleted.
- No snapshot exists yet (first run, before any reconciliation): nothing is removed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The extractor MUST offer a reconciliation mode that, for each synchronized CRM record kind, collects the identifiers of all records currently existing in the CRM, including archived ones, and stores them as a snapshot without fetching record contents.
- **FR-002**: Each snapshot MUST identify the record kind and the moment it was taken.
- **FR-003**: A reconciliation run that fails or cannot complete for a record kind MUST NOT publish a snapshot for that kind and MUST report the failure clearly.
- **FR-004**: The pipeline MUST keep the history of snapshots and use the latest complete snapshot per record kind to decide which records are deleted.
- **FR-005**: Opportunity and customer reporting data MUST exclude records whose identifier is missing from the latest snapshot of their kind.
- **FR-006**: Records absent from the latest snapshot MUST be recorded in an audit table with the record kind, identifier and detection date.
- **FR-007**: The audit table MUST keep the first detection date of a record and MUST NOT create duplicates across runs.
- **FR-008**: Archived records MUST NOT be treated as deleted.
- **FR-009**: When no snapshot exists for a kind, no record of that kind MUST be removed.
- **FR-010**: Records that appear again in a later snapshot MUST return to the reporting data.
- **FR-011**: The daily incremental extract and its watermark behavior MUST remain unchanged.
- **FR-012**: The reconciliation MUST be runnable on a weekly cadence, independently of the daily extract.
- **FR-013**: Project documentation MUST describe the reconciliation mode, the new tables and the weekly schedule.

### Key Entities

- **Id snapshot**: The list of identifiers existing in the CRM for one record kind at one moment, with the kind and capture time.
- **Deleted record (audit entry)**: A record kind and identifier that were previously known but are absent from the latest snapshot, with the date the deletion was first detected.
- **Opportunity / Customer**: Existing reporting entities that are filtered by the latest snapshot.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After a deletion in the CRM and one reconciliation plus refresh, 100% of deleted opportunities are absent from opportunity reporting and pipeline totals match the CRM.
- **SC-002**: 0 archived opportunities or companies are removed or recorded as deleted in a test containing both archived and deleted records.
- **SC-003**: Reconciling 700 opportunities and 150 companies takes under 30 seconds.
- **SC-004**: Every removed record has exactly one audit entry with its detection date.
- **SC-005**: A failed reconciliation run removes 0 records from reporting data.
- **SC-006**: Deletions are reflected in reporting within 7 days of occurring in the CRM, given the weekly cadence.

## Assumptions

- Hard deletions are the only case being detected; archiving remains handled by the existing incremental extract.
- Record kinds in scope are those already extracted for the CRM data that feeds opportunities and customers; other kinds (for example tags) are out of scope unless needed by the filtering.
- A delay of up to one week in reflecting deletions is acceptable to sales managers.
- The audit entry's detection date is the capture time (`snapshot_at`) of the first snapshot in which the record is absent — the extract's snapshot timestamp, not the pipeline refresh time. This keeps the detection date deterministic (it depends on the snapshot, not on the pipeline's schedule) and aligns with plan Design Decision 6 and research R5.
- Reconciliation runs outside the data platform, like the existing extract, and pushes its snapshot files in.
- Full-history snapshots are retained; storage is negligible at this data volume.
