# Implementation Plan: Detect Records Deleted in Odoo

**Branch**: `003-detect-odoo-deletes` (spec names `feature/F3-detect-odoo-deletes`) | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

## Summary

Add a weekly, ids-only reconciliation mode to the Odoo extractor and make the Lakeflow pipeline drop opportunities and customers whose id is missing from the latest complete snapshot. The snapshot is one JSONL file per model holding every existing id (archived included). The pipeline keeps the full snapshot history, filters silver/dim tables with an anti-join against the latest snapshot per kind, and derives the audit table from snapshot history alone, so it needs no mutable state. The daily incremental extract is unchanged.

## Technical Context

**Language/Version**: Python 3.9+ locally (ruff target py39), 3.11 in CI; Databricks SQL for the pipeline

**Primary Dependencies**: `requests` and `databricks-sdk` (both existing); no new runtime dependency

**Storage**: JSONL snapshot files in the `raw` volume under `odoo/ids_crm_lead/` and `odoo/ids_res_partner/`; pipeline tables in `workspace.retail_demo`

**Testing**: pytest with F2's fake HTTP session and fake uploader doubles (`tests/odoo/conftest.py`); a new DuckDB-based SQL test harness is added as part of this feature (see Design Decision 8) since the repo has no prior SQL unit tests

**Target Platform**: Reconciliation runs outside Databricks (scheduler or cron); the pipeline runs on serverless

**Project Type**: CLI script plus pipeline SQL

**Performance Goals**: Reconcile 700 opportunities and 150 companies in under 30 s (SC-003); ids come from `search` calls, no record payloads

**Constraints**: Daily extract and watermark untouched (FR-011); a failed run publishes nothing for the failed kind (FR-003); no outbound connections from Databricks; Free Edition limits

**Scale/Scope**: Two models (`crm.lead`, `res.partner`); a few thousand ids per snapshot, one snapshot per kind per week

No NEEDS CLARIFICATION remain; decisions are in [research.md](./research.md). One item needs approval: the audit detection date (R5).

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template, so there are no ratified principles to gate against. The plan instead follows `CLAUDE.md`: English source, Databricks-compatible SQL, tests that need no network, and no changes to `data/` quality fixtures. No violations. Re-checked after design: unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/003-detect-odoo-deletes/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── cli.md
│   └── snapshot-files.md
└── tasks.md             # created later by /speckit-tasks
```

### Source Code (repository root)

```text
odoo/
├── odoo_client.py       # + search_ids(model, domain) wrapper (uses the F2 retry in call)
└── odoo_extract.py      # + --reconcile mode and reconcile() function; incremental path untouched
src/pipeline/
└── crm_pipeline.sql     # + bronze_odoo_id_snapshots, crm_latest_snapshot, filters, gold_crm_deleted_records
tests/
├── odoo/test_reconcile.py        # fake session/uploader: ids, archived, failure, empty
└── test_deletes_sql.py           # DuckDB check of the filter, restore and audit logic
README.md, CONTRIBUTING.md, CLAUDE.md  # document the mode, tables and weekly schedule
```

**Structure Decision**: Single project, flat scripts. No new module. The mode is a function next to `run()` so it shares the client, upload and logging.

**Dependency**: this plan builds on F2 (merged into `dbianco` as of PR #2, commit `989b2fd`): `run()`, injectable session and uploader, typed errors (`OdooError`, `OdooRequestError`), JSON log events via `odoo/jsonlog.py`, and `odoo` on the pytest path (`pyproject.toml`). The reconcile mode reuses these pieces directly; no fallback path needed.

## Design Decisions

1. **Mode and flag**: `python odoo/odoo_extract.py --reconcile [--out DIR] [--volume PATH]`. Reconcile ignores `--state` and `--full`, never reads or writes the state file.
2. **Ids only**: call `search` with the model's existing domain (`active in [True, False]` for `crm.lead` and `res.partner`) so archived records count. Page by `limit`/`offset` ordered by `id`. No `search_read`, no `fields_get`.
3. **Per-model all-or-nothing**: read every page, then write and upload one file. If any page fails after retries, nothing is written or uploaded for that model, the failure is logged, the other model continues, and the exit code is 1.
4. **Snapshot file**: `odoo/ids_<model>/<model>_ids_<stamp>.jsonl`, one row per id with `id`, `model`, `snapshot_at`. A zero-id result writes a single marker row `{"id": null, "model": ..., "snapshot_at": ...}` so an empty CRM differs from a failed run.
5. **Pipeline filter**: silver opportunities and `dim_crm_customer` anti-join the latest snapshot of their kind. A record is dropped only if a snapshot exists, its `create_date` is not after `snapshot_at`, and its id is absent. Records newer than the snapshot stay.
6. **Audit table** `gold_crm_deleted_records`: a materialized view derived from the full snapshot history and bronze ids. No merge, no state. See R4 and R5.
7. **Scheduling**: weekly cron or scheduler entry outside Databricks. No bundle job change. The weekly files are picked up by the next daily pipeline run.
8. **SQL test harness (Foundational)**: the repo has no prior SQL unit tests — `crm_pipeline.sql` was only ever exercised end-to-end in Databricks. Before any SQL-oriented task of this feature can run, add:
   - `duckdb` to `requirements-test.txt` (CI installs the test group separately).
   - `tests/sql_harness.py` — a helper that reads `src/pipeline/crm_pipeline.sql`, extracts each statement, and adapts Databricks-only syntax to DuckDB: `CREATE OR REFRESH STREAMING TABLE` → `CREATE TABLE`, `STREAM read_files(<path>)` → reading a fixture table, `_metadata.file_path` → a fixture-supplied column, `QUALIFY ... row_number() OVER (...)` → equivalent CTE, `try_element_at(array, 1)` → `array[1]`, `CONSTRAINT ... EXPECT ...` stripped (DQ rules validated separately). Fixture CSV/JSON files under `tests/fixtures/sql/` back every table the extracted SQL references.
   - The harness is a standalone module importable from `tests/test_deletes_sql.py` and any future `tests/test_*_sql.py`.

This decision precedes every SQL-related task in `/speckit-tasks`. Without it, the SQL filter, audit view and restore assertions have no way to run in pytest.

## Deliberate deviations from the F3 brief (recorded in T001)

- **Table names**: `bronze_odoo_id_snapshots` and `gold_crm_deleted_records` (plus the `crm_latest_snapshot` view) instead of `bronze_odoo_ids` and `deleted_crm_records`.
- **Archived records**: the domain `active in [True, False]` replaces `active_test: false` in the context. Same outcome, and it matches the domain the incremental extract already uses.
- **`search` wins** over the `search_read(fields=["id"])` fallback: `OdooClient.search_ids` calls `search` with `domain`, `order="id"`, `limit` and `offset`, which is the documented Odoo `search` signature. Not yet confirmed against a live Odoo 19 (none was available when implementing); if it rejects the call, switch the one method to `search_read(fields=["id"])`.
- **Detection date**: capture time of the first snapshot that lacks the record (R5). Decided in T001 (no reply from the coordinator): snapshot capture time is kept; spec Assumptions already match.

## Complexity Tracking

No constitution violations to justify.
