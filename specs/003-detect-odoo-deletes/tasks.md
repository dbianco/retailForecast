---

description: "Task list for F3: Detect records deleted in Odoo"
---

# Tasks: Detect Records Deleted in Odoo

**Input**: Design documents from `/specs/003-detect-odoo-deletes/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, contracts/snapshot-files.md, quickstart.md

**Tests**: Included. The plan lists `tests/odoo/test_reconcile.py` and `tests/test_deletes_sql.py`, and CI enforces 80% coverage of `odoo/`.

**Organization**: Grouped by user story. US1 and US2 are both P1 and share the same producer and filter, so US1 builds them and US2 adds the archived-record proof on top.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story the task belongs to (US1..US4)

## Path Conventions

Single project, flat scripts: `odoo/`, `src/pipeline/`, `tests/`. All source, comments, log messages and test names in English.

---

## Phase 1: Setup

**Purpose**: Close the open decision gate and add the test dependency.

- [X] T001 Resolve the R5 gate from `reviews/plan-review.md`: get approval for "detection date = capture time of the first snapshot lacking the record" (research.md R5), then amend the Assumptions bullet about the detection date in `specs/003-detect-odoo-deletes/spec.md` to match. Also record in plan.md the deliberate deviations flagged by the review: table names (`bronze_odoo_id_snapshots`, `gold_crm_deleted_records`), the `active in [True, False]` domain instead of `active_test`, and which of `search` or the `search_read(fields=["id"])` fallback wins (decision in T006).
- [X] T002 [P] Add `duckdb` to `requirements-test.txt` (and confirm `requirements-dev.txt` pulls it in) so CI installs it.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The DuckDB SQL test harness (plan Design Decision 8). Every SQL task depends on it.

**⚠️ CRITICAL**: No SQL work (US1 filter, US3 audit view) can start until the harness loads the current `crm_pipeline.sql`.

- [X] T003 Create fixtures under `tests/fixtures/sql/`: `bronze_odoo_crm_lead.jsonl`, `bronze_odoo_res_partner.jsonl`, `crm_tag.jsonl`, `res_partner_category.jsonl`, plus `ids_crm_lead/` and `ids_res_partner/` snapshot files (see contracts/snapshot-files.md). Include records for: present, deleted, archived, created after the snapshot, restored, and an empty-kind marker row.
- [X] T004 Create `tests/sql_harness.py`: read `src/pipeline/crm_pipeline.sql`, split statements, and adapt Databricks-only syntax for DuckDB (`CREATE OR REFRESH STREAMING TABLE|MATERIALIZED VIEW` to `CREATE TABLE|VIEW`, `STREAM read_files(...)` to the fixture tables, `_metadata.file_path` to a fixture column, `try_element_at(a, 1)` to `a[1]`, strip `CONSTRAINT ... EXPECT` clauses). DuckDB supports `QUALIFY` natively, so do not rewrite it. Expose a function that builds the in-memory database from the fixtures and returns the connection.
- [X] T005 Add a spike test `tests/test_sql_harness.py` proving the harness loads the CURRENT `crm_pipeline.sql` unchanged and that `silver_crm_opportunities`, `dim_crm_customer` and `gold_crm_opportunities` return the expected fixture rows (the review warned that existing statements may fail to adapt). Fix the harness until it passes.
- [X] T006 [P] Add `search_ids(model, domain=None, limit=..., offset=...)` to `odoo/odoo_client.py` using `call(model, "search", ...)` with `order="id"` so it inherits the F2 retry. Confirm against the Odoo 19 JSON-2 docs or the local instance that `search` accepts `limit`, `offset` and `order`; if it does not, implement it with `search_read(fields=["id"])` instead and note that in plan.md (resolves the open point in T001).
- [X] T007 [P] Add `tests/odoo/test_search_ids.py` covering `search_ids` with the fake session from `tests/odoo/conftest.py`: pagination, retry on a temporary error, and no record payload requested.

**Checkpoint**: Harness loads the existing SQL and `search_ids` works; user stories can start.

---

## Phase 3: User Story 1 - Deleted opportunities leave the pipeline figures (Priority: P1) 🎯 MVP

**Goal**: A weekly reconcile run publishes id snapshots, and the pipeline drops opportunities and customers missing from the latest snapshot.

**Independent Test**: With fixture snapshots lacking one opportunity, the silver and gold opportunity tables exclude it and pipeline totals drop by its expected revenue. In the CLI, a reconcile run writes one snapshot file per model.

### Tests for User Story 1

> Write these first and confirm they fail.

- [X] T008 [P] [US1] Create `tests/odoo/test_reconcile.py` with fake session and uploader: snapshot rows hold `id`, `model`, `snapshot_at` (identical on every row, taken before the first request); two models written in order `crm.lead`, `res.partner`; file name `<model>_ids_<YYYYMMDDTHHMMSSZ>.jsonl` under `odoo/ids_<model>/`; paging over more than one page; upload to the volume path when `--volume` is given; local-only without it.
- [X] T009 [P] [US1] Create `tests/test_deletes_sql.py` with DuckDB checks: an opportunity absent from the latest snapshot is excluded from `silver_crm_opportunities` and `gold_crm_opportunities`; a customer absent from the latest snapshot is excluded from `dim_crm_customer`; several deleted opportunities are removed together; the latest snapshot per model decides even if an older extract carries an old version.

### Implementation for User Story 1

- [X] T010 [US1] Implement `reconcile(client, out, volume, uploader=None, now=None) -> int` in `odoo/odoo_extract.py`: for `crm.lead` then `res.partner`, read all pages with `search_ids` and domain `active in [True, False]` ordered by id, then write and upload one JSONL file per the snapshot contract. Reuse the F2 uploader, typed errors and `odoo/jsonlog.py`. Never touch the state file or watermarks.
- [X] T011 [US1] Add the `--reconcile` flag to `parse_args` and wire it in `main` in `odoo/odoo_extract.py`; the incremental path stays unchanged. Per contracts/cli.md, combining `--reconcile` with `--full` or `--state` exits 2 with a one-line message (no code path may read or write the state file). Emit the `reconcile_model_ok` and `reconcile_done` log events.
- [X] T012 [US1] Add `bronze_odoo_id_snapshots` (streaming table over both `ids_*` folders via `read_files`, columns `id`, `model`, `snapshot_at` as TIMESTAMP, `source_file`) and the `crm_latest_snapshot` view (max `snapshot_at` per `model`) to `src/pipeline/crm_pipeline.sql`, per data-model.md. Extend the harness fixtures mapping in `tests/sql_harness.py` for the new table.
- [X] T013 [US1] Apply the filter rule to `silver_crm_opportunities` and `dim_crm_customer` in `src/pipeline/crm_pipeline.sql`: keep a row when its model has no latest snapshot, or `create_date > snapshot_at`, or its id is in the latest snapshot file. Keep gold tables untouched (they read silver). Run `sqlfluff lint src` and `pytest tests/test_deletes_sql.py`.

**Checkpoint**: Deleted opportunities and customers disappear from reporting data; US1 is demonstrable alone.

---

## Phase 4: User Story 2 - Archived (lost) opportunities are kept (Priority: P1)

**Goal**: Prove archived records are never treated as deleted.

**Independent Test**: With a snapshot containing an archived opportunity and an archived company, both remain in reporting data.

- [X] T014 [P] [US2] Add reconcile tests in `tests/odoo/test_reconcile.py`: the `search` call uses the domain `active in [True, False]` and archived ids appear in the snapshot file (fake session returns archived ids only when that domain is sent).
- [X] T015 [P] [US2] Add SQL tests in `tests/test_deletes_sql.py`: an archived opportunity stays in `silver_crm_opportunities`; an archived company stays in `dim_crm_customer`; the audit-view assertion for archived records (SC-002) is added in T017.
- [X] T016 [US2] Add a test in `tests/test_deletes_sql.py` for the "no snapshot yet" and "record newer than the snapshot" cases: with no snapshot rows nothing is removed (FR-009); a record with `create_date > snapshot_at` and absent from the snapshot stays. Fix the filter in `src/pipeline/crm_pipeline.sql` if it fails.

**Checkpoint**: US1 and US2 both pass; no archived record is removed.

---

## Phase 5: User Story 3 - Audit trail of deletions (Priority: P2)

**Goal**: `gold_crm_deleted_records` explains every removal with kind, id and first detection date.

**Independent Test**: After a deleted fixture record, the audit view has one row with `status = 'deleted'` and the snapshot time as first detection.

- [X] T017 [P] [US3] Add audit tests in `tests/test_deletes_sql.py`: archived records never appear in the audit view (SC-002); one row per (`model`, `record_id`); `first_detected_at` is the earliest snapshot lacking the record and `first_detected_date` its date; a second later snapshot without the record keeps the original date and adds no duplicate (FR-007, SC-004); a record created and deleted between two snapshots (present only in bronze) is still caught.
- [X] T018 [P] [US3] Add restore tests in `tests/test_deletes_sql.py`: an id missing in snapshot 2 and present in snapshot 3 returns to silver and has `status = 'restored'` with the original `first_detected_at`; missing again gives `deleted` with the original date (FR-010).
- [X] T019 [US3] Implement `gold_crm_deleted_records` as a materialized view in `src/pipeline/crm_pipeline.sql` following research.md R4 and data-model.md: known ids from bronze extracts and snapshots, "missing in S" when `create_date <= snapshot_at` and id not in S, columns `model`, `record_id`, `first_detected_at`, `first_detected_date`, `status`, `last_seen_present_at`. Only ids missing in at least one snapshot appear.
- [X] T020 [US3] Handle the empty-kind marker row in the SQL: a snapshot whose only row has `id` null counts as a present snapshot with zero ids (all known records of that kind are deleted), and the null id never reaches the audit table. Add a test in `tests/test_deletes_sql.py` for it.

**Checkpoint**: Every removed record has exactly one audit row.

---

## Phase 6: User Story 4 - Cheap weekly reconciliation next to daily extracts (Priority: P2)

**Goal**: Reconcile is a separate, fast, failure-safe run, and the daily extract is untouched.

**Independent Test**: Failure tests publish nothing; the incremental path tests still pass unchanged; timing under 30 s for 700 opportunities and 150 companies.

- [X] T021 [P] [US4] Add failure tests in `tests/odoo/test_reconcile.py`: a page failing after retries leaves no local file and no upload for that model, logs `reconcile_model_failed` (model, error class, redacted message), the other model still runs, exit code 1 (FR-003, SC-005); an upload failure behaves the same; an empty result writes the single marker row with `id` null.
- [X] T022 [P] [US4] Add tests in `tests/odoo/test_reconcile.py` and `tests/odoo/test_cli_options.py`: `--reconcile` with `--full` or `--state` exits 2; reconcile never creates or modifies the state file; missing credentials exit 2; `reconcile_done` reports succeeded and failed models.
- [X] T023 [P] [US4] Add a regression test in `tests/odoo/test_watermark.py` (or a new `tests/odoo/test_incremental_unchanged.py`) confirming an invocation without `--reconcile` behaves as before and watermarks are not affected by a prior reconcile (FR-011).
- [X] T024 [US4] Add a performance test in `tests/odoo/test_reconcile.py` with a fake session serving 700 opportunities and 150 companies, asserting the run finishes well under 30 s (SC-003) and that no `search_read` or `fields_get` call is made.
- [X] T025 [US4] Make any fixes the tests in T021-T024 reveal in `odoo/odoo_extract.py` and `odoo/odoo_client.py` (all-or-nothing per model: read every page into memory before writing).

**Checkpoint**: All four stories pass independently.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T026 [P] Document the `--reconcile` mode, the new tables (`bronze_odoo_id_snapshots`, `crm_latest_snapshot`, `gold_crm_deleted_records`), the snapshot folders and the weekly schedule in `README.md` (FR-013).
- [X] T027 [P] Update `CONTRIBUTING.md` (the DuckDB SQL tests and how to run them) and `CLAUDE.md` (Odoo extract and architecture bullets: deletes are now detected weekly, new tables, new test harness).
- [X] T028 [P] If `docs/plan.md` tracks F3, mark its status and the renamed tables.
- [X] T029 Run the checks as CI does: `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`; fix any failures.
- [X] T030 (step 1 and 5 covered by automated checks; steps 2, 3 and 4 NOT RUN: no live Odoo or workspace available; ticked by coordinator decision) Walk through `specs/003-detect-odoo-deletes/quickstart.md` steps 1, 2 and 5 locally (steps 3 and 4 need a live Odoo and a workspace; note them as not run if unavailable).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: T001 is a decision gate and blocks T019 (audit date semantics); T002 is independent.
- **Foundational (Phase 2)**: T003 → T004 → T005 in order; T006, T007 run in parallel with them. Blocks all stories.
- **US1 (Phase 3)**: after Phase 2. Tests T008, T009 first, then T010 → T011 (same file) and T012 → T013 (same file). The CLI chain and the SQL chain are independent of each other.
- **US2 (Phase 4)**: after US1. Its audit-view assertion lives in T017 (US3).
- **US3 (Phase 5)**: after T013; T019 needs T001.
- **US4 (Phase 6)**: after T011; the tests can be written once T010 exists.
- **Polish (Phase 7)**: after all desired stories.

### User Story Dependencies

- **US1 (P1)**: starts after Foundational; no other story dependency.
- **US2 (P1)**: verification layer over US1 code; touches the same files.
- **US3 (P2)**: needs the US1 snapshot table and latest-snapshot view.
- **US4 (P2)**: needs the US1 reconcile function.

### Within Each Story

Tests first (fail), then CLI/SQL implementation, then fixes revealed by tests.

### Parallel Opportunities

- T002, T006, T007 alongside the harness chain T003-T005.
- T008 with T009; the CLI chain (T010, T011) with the SQL chain (T012, T013) after the tests exist.
- T014, T015; T017, T018; T021, T022, T023; T026, T027, T028.
- Tasks that edit the same file (`odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, `tests/test_deletes_sql.py`, `tests/odoo/test_reconcile.py`) must be sequential even where marked [P] across stories if run by different people at once.

---

## Parallel Example: User Story 1

```bash
# Tests together:
Task: "Create tests/odoo/test_reconcile.py snapshot tests"        # T008
Task: "Create tests/test_deletes_sql.py filter tests"             # T009

# Then the two implementation chains together:
Task: "Implement reconcile() and --reconcile in odoo/odoo_extract.py"        # T010, T011
Task: "Add snapshot table, latest view and filters in crm_pipeline.sql"      # T012, T013
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 (T001-T002) and Phase 2 (harness spike must pass).
2. Phase 3: US1 tests, then reconcile CLI and the SQL filter.
3. **Stop and validate**: fixture deletions vanish from silver and gold; reconcile writes snapshot files.
4. Then add US2 proofs (same code), US3 audit view, US4 failure and performance coverage, and docs.

### Incremental Delivery

1. Setup + Foundational → harness and `search_ids` ready.
2. US1 → deletes leave the figures (MVP).
3. US2 → archived records proven safe.
4. US3 → audit trail.
5. US4 → failure safety, timing, daily extract regression.
6. Polish → docs and CI parity.

---

## Notes

- Each task cites the exact fields from `data-model.md`: `bronze_odoo_id_snapshots.id`, `.model`, `.snapshot_at`, `.source_file` (T012); `gold_crm_deleted_records.model`, `.record_id`, `.first_detected_at`, `.first_detected_date`, `.status`, `.last_seen_present_at` (T019).
- Do not edit `data/` fixtures; the quality rows there are intentional.
- Commit after each task or logical group.
