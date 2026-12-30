# Implementation Plan: Detect records deleted in Odoo

**Branch**: `nsandrin-clean` (spec directory `003-detect-odoo-deletes`; no new branch, per the spec header and coordinator instruction) | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Make records deleted in Odoo disappear from the CRM tables, without ever risking a mass deletion. The plan has five parts:

1. **Reconcile mode in the extractor.**
   - `python odoo/odoo_extract.py --reconcile [--volume …]` reads only the ids of `crm.lead` and of the companies in `res.partner`. It uses the F2 domains plus `active_test: false`, with one `search_count` and paged `search` calls per model.
   - It publishes one self-describing JSON Lines snapshot per model, only when the ids read equal Odoo's count.
   - It never touches the watermark state, and reuses F2's retries, logging and masking (research R1–R6).
2. **Pipeline decision.**
   - A new `bronze_odoo_ids` streaming table feeds `crm_reconcile_snapshot_status`, which classifies every snapshot as `applied`, `superseded`, `held_back` or `incomplete_ignored`.
   - `crm_reconcile_snapshot_status` also has `bypassed` (held, then overtaken by a later approval) and `out_of_order_ignored` (uploaded after a newer snapshot).
   - The rules: completeness checks; a record is removed only if its latest version predates `started_at − 10 min` (FR-014); a snapshot that drops more than 10% of the ids the previous complete snapshot listed (or, for a model's first snapshot, of its own count, measured against lakehouse records old enough to judge) is held back, and every later snapshot waits until the operator approves one (sticky hold).
   - The threshold verdict is **frozen**: it uses only immutable evidence (snapshot files, upload times, settings in force when the snapshot started, append-only approvals), so lakehouse growth, edits, late record versions and late snapshot files can never release a hold. Settings are versioned in `crm_reconcile_settings` (R7, R15–R17).
3. **Exclusion and audit.**
   - `silver_crm_opportunities` and `dim_crm_customer` filter out records that the deciding snapshot (and every later complete snapshot) lacks. Gold tables inherit the exclusion unchanged.
   - `deleted_crm_records` keeps one audit row per record: a stable detection date, the detecting snapshot, a restored state and a `removal_reason` that says plainly when a company may have only left the companies scope (R10, R11).
4. **Operator controls.**
   - Approval is a one-line file in `odoo_reconcile/approvals/`, written and uploaded by `--approve-snapshot SNAPSHOT_ID`.
   - Held-back snapshots show up as a warn-expectation count on `crm_reconcile_snapshot_status` in the pipeline UI and in a documented SQL query (R8, R9).
5. **Offline verification.**
   - Extractor tests use the F2 fake Odoo and fake uploader.
   - Pipeline SQL tests run the real `crm_pipeline.sql` statements in DuckDB on fixture data.
   - SC-003 is guarded by a request-budget test.
   - A required manual verification task (quickstart §4, V1–V8) runs the pipeline on Databricks and the timing against the local Docker Odoo, with evidence recorded in `verification/databricks-run.md` (R12, R13).

## Technical Context

**Language/Version**: Python 3.11 (CI and ruff target); Databricks SQL for Lakeflow Spark Declarative Pipelines (serverless, channel `CURRENT`).

**Primary Dependencies**:
- Runtime is unchanged: `requests` and optional `databricks-sdk` for uploads (`odoo/requirements.txt`). Standard library only for the new code (`getpass`, `re`, `tempfile`, `os`).
- Test-only addition: `duckdb` pinned in `requirements-test.txt` (2.0.1 is the latest on PyPI on 2026-12-24).

**Storage**:
- Local JSON Lines files, uploaded to the Unity Catalog volume `/Volumes/workspace/retail_demo/raw/odoo_reconcile/{snapshots,approvals}/`.
- Delta tables managed by the pipeline in `workspace.retail_demo`.

**Testing**:
- pytest with `responses` (fake Odoo JSON-2) and `FakeUploader`, as in F2.
- DuckDB in-process for pipeline SQL (research R12).
- `ruff check .` and `sqlfluff lint src` unchanged.

**Target Platform**:
- The extractor runs on the operator's machine or scheduler that can reach Odoo: weekly for `--reconcile`, daily for the incremental extract.
- The pipeline runs on Databricks Free Edition serverless.
- CI runs on `ubuntu-latest`.

**Project Type**: CLI script plus declarative SQL pipeline inside an existing data and analytics repository.

**Performance Goals**:
- Reconciliation of 700 opportunities and 150 companies in under 30 s (SC-003). By design that is 4 Odoo requests, guarded by a request-budget test and one manual timing run (R13).
- New tests add under 10 s, and the CI test step keeps its 1-minute timeout.

**Constraints**:
- An incomplete, failed, empty or over-threshold snapshot never removes data (US2).
- Watermarks are byte-for-byte unchanged by reconciliation (SC-007).
- The daily extract's behaviour and logs are unchanged (FR-010).
- Bronze record tables are never altered (FR-023).
- No new runtime dependency.
- No live Odoo or Databricks calls during development or tests.
- No branch creation or commits; `specs/001-ci-pipeline` and `specs/002-reliable-odoo-extractor` are not modified.

**Scale/Scope**:
- 2 reconciled models, about 850 ids per weekly snapshot, so about 45k id rows a year in `bronze_odoo_ids`.
- Decision views cross snapshots with records per model: 52 × 850 a year, which is trivial.
- Touches 3 source files plus a small folder-creation addition to the generator, 2 config/test files and the README, and adds 3 test files.

No `NEEDS CLARIFICATION` remains. Every open point in the spec and the review is settled in [research.md](./research.md).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

**Status: no constitutional gates to evaluate.** `.specify/memory/constitution.md` is still the unfilled Spec Kit template: every principle, section and governance rule is a `[PLACEHOLDER]` token, and it has no version or ratification date. It is not approved project policy, so this plan derives no gates from it and invents none. The spec records the same thing (Assumptions, last bullet).

The checks below come from the spec, the operator constraints and repository conventions already in force. They are not constitutional principles.

| Check | Source | Pre-design | Post-design |
|---|---|---|---|
| No new runtime dependency | F2 FR-021 convention, `odoo/requirements.txt` | Pass | Pass: standard library only; `duckdb` is test-only (R12) |
| Daily extract unchanged | FR-010 | Pass | Pass: separate code path; F2 tests unchanged; F2 log fields unchanged ([contracts/log-events.md](./contracts/log-events.md)) |
| No mass deletion from bad snapshots | operator constraint, US2 | Pass | Pass: completeness in both extractor and pipeline, write-date guard, frozen threshold verdict with sticky hold, versioned settings, out-of-order exclusion, explicit per-snapshot approval (R2, R3, R7, R8, R16, R17) |
| Offline tests only, inside the existing CI `test` job | FR-025, operator constraint | Pass | Pass: fake Odoo, fake uploader, DuckDB; SC-003 live timing is a manual release check (R13) |
| Existing lint rules pass with no new per-file ignores | `pyproject.toml` comment | Pass | Pass: nothing in the design needs an ignore; new SQL keeps the LT01 and LT02 layout |
| Required CI check names unchanged | `.github/workflows/ci.yml` comment, CONTRIBUTING.md | Pass | Pass: no workflow change is needed (the test command is unchanged) |
| Prior feature specs untouched | operator constraint | Pass | Pass: only `specs/003-detect-odoo-deletes/` is written |

No violations, so Complexity Tracking is empty. Once a real constitution is ratified (`/speckit-constitution`), this check should be re-run against it.

## Project Structure

### Documentation (this feature)

```text
specs/003-detect-odoo-deletes/
├── spec.md                 # Feature specification (input)
├── plan.md                 # This file
├── research.md             # Phase 0: decisions R1–R17 (settles the specify-review and round-1 plan-review findings)
├── data-model.md           # Phase 1: snapshot, approval, bronze, decision formulas, audit, silver changes
├── quickstart.md           # Phase 1: offline validation guide, scenario → test map, manual Databricks verification
├── contracts/
│   ├── cli.md              # --reconcile, --approve-snapshot, exit codes, test check
│   ├── snapshot-files.md   # snapshot and approval file layout and guarantees
│   ├── log-events.md       # run_start / snapshot_result / approval_result / run_summary additions
│   └── pipeline-tables.md  # new and changed tables, statuses, comments, guarantees
├── checklists/
│   └── requirements.md     # (from /speckit-specify)
├── reviews/
│   ├── specify-review.md
│   ├── plan-review.md      # written by the next review-plan run
│   └── round-1/
│       └── plan-review.md  # round-1 plan review (ISSUES), archived unchanged
├── verification/
│   └── databricks-run.md   # evidence of the manual Databricks verification (quickstart §4; created by that task)
└── tasks.md                # Phase 2 output (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
odoo/
├── odoo_extract.py        # CHANGED: --reconcile / --approve-snapshot / --reason options and argument rules;
│                          #   RECONCILE_MODELS, ID_PAGE, SNAPSHOT_ID_RE, SnapshotIncomplete;
│                          #   read_ids(), write_snapshot() (temp + fsync + rename), run_reconcile(), run_approve();
│                          #   snapshot_result / approval_result events; docstring: hard-delete note replaced
├── odoo_client.py         # UNCHANGED (search and search_count are already read methods with retries)
└── .env.example           # UNCHANGED

src/
├── pipeline/crm_pipeline.sql  # CHANGED: bronze_odoo_ids, bronze_odoo_snapshot_approvals, crm_reconcile_settings,
│                              #   temporary views crm_lead_latest / res_partner_latest / crm_deleted_ids,
│                              #   crm_reconcile_snapshot_status (warn expectation), deleted_crm_records;
│                              #   silver_crm_opportunities and dim_crm_customer filter deleted ids
└── 01_generate_data.py        # CHANGED (small): create empty odoo_reconcile/snapshots and approvals folders (R14)

tests/
├── odoo/
│   ├── conftest.py        # CHANGED: FakeOdoo answers `search` (domain, offset, limit, order) and scoped
│   │                      #   `search_count`; FakeUploader.fail_on also matches odoo_reconcile paths
│   └── test_reconcile.py  # NEW
└── pipeline/              # NEW (no __init__.py)
    ├── conftest.py        # DuckDB harness: statement split, translation table, fixture tables
    └── test_crm_deletes.py

requirements-test.txt      # CHANGED: + duckdb (pinned)
README.md                  # CHANGED: Pipeline section (reconcile mode, weekly schedule, snapshot location,
                           #   safeguards, status table query, approval, audit table and removal_reason meaning,
                           #   CRM tables list); replaces the one "Hard deletes in Odoo are not captured" sentence
                           #   (README.md line 91; the other such sentence is the odoo_extract.py docstring, line 33);
                           #   How-to-run step 8 mentions the weekly --reconcile; Files table unchanged paths
```

Not changed: `databricks.yml` (same pipeline files; reconciliation runs where Odoo is reachable, not in the job), `.github/workflows/ci.yml`, `pyproject.toml` (coverage scope already covers `odoo_extract.py`; `tests/pipeline` is under `testpaths`), dashboard and Genie files (FR-017).

**Structure Decision**: Keep the existing flat layout. Reconciliation lives in `odoo_extract.py` because the F3 entry asks for a mode of the extractor and that file already holds logging, upload and the per-model loop pattern (R5). The pipeline logic stays in `crm_pipeline.sql` as more statements in the same pipeline, so `databricks.yml` and README step 9 do not change. Pipeline tests get their own `tests/pipeline/` folder, because their fixtures (DuckDB) have nothing in common with the Odoo HTTP fakes.

## Implementation outline (for `/speckit-tasks`)

The steps are ordered so every step is testable:

1. **Test scaffolding.**
   - Pin `duckdb`.
   - Write the `tests/pipeline/conftest.py` harness. A first characterisation test runs today's `crm_pipeline.sql` on fixtures and saves its silver, dimension and gold output as the golden "no snapshot" result (US1-4).
   - Extend `FakeOdoo` with `search` and scoped `search_count`.
2. **Extractor: reconcile mode.**
   - Argument rules.
   - `read_ids` with paging and the count check.
   - `write_snapshot` (temp, fsync, rename).
   - `run_reconcile` with upload and `snapshot_result`.
   - The `run_start` and `run_summary` additions.
   - Tests: `test_reconcile.py`, extractor rows of the quickstart map, the request-budget and timing test.
3. **Extractor: approval helper.** `run_approve`, the id validation, the no-Odoo path and `approval_result`, with their tests.
4. **Pipeline: bronze, settings and status.**
   - The two bronze streaming tables with explicit schemas.
   - `crm_reconcile_settings`.
   - The latest-record temporary views, moved unchanged from silver and the dimension.
   - `crm_reconcile_settings` as a versioned list (R16) and `source_modified_at` in `bronze_odoo_ids` (R17).
   - `crm_reconcile_snapshot_status` with completeness, ordering and out-of-order exclusion, the frozen threshold measure (`previous_snapshot` and `lakehouse_first` bases), sticky hold, approval and `bypassed`.
   - Tests: the pipeline rows for US2 and the sticky hold, and every "Frozen threshold verdict" row F-1 to F-10 in quickstart §3.
5. **Pipeline: exclusion and audit.**
   - `crm_deleted_ids`, the `NOT EXISTS` filters in silver and the dimension, and `deleted_crm_records`.
   - Tests: US1, US3, the edge cases and the "Audit stability" rows A-1 to A-4; the golden no-snapshot comparison still passes.
6. **Folders and docs.**
   - `01_generate_data.py` folder creation.
   - README Pipeline section and step 8; replace the hard-delete sentence at README line 91. The README describes the threshold as "ids the previous complete snapshot listed and this one no longer lists, as a share of the previous snapshot's count (for a model's first snapshot: lakehouse records it lacks, as a share of its own count)", and explains `held_back`, `bypassed`, `out_of_order_ignored`, approval, versioned settings and the rule never to re-upload snapshot files.
   - The `odoo_extract.py` docstring (line 33, the other hard-delete sentence).
   - Run `ruff check .`, `sqlfluff lint src` and `python -m pytest -q --durations=5 --cov`.
7. **Manual Databricks verification (required task, operator, outside CI).** Run checks V1–V8 of quickstart §4 and record the evidence in `specs/003-detect-odoo-deletes/verification/databricks-run.md`. This is its own task in tasks.md with that file as its output. Until every check is recorded as `PASS`, the feature is reported as "offline-verified, Databricks verification pending", not complete. It covers SC-001 end to end, SC-003 timing, the R14 empty-folder safety and the Lakeflow-only syntax (R12).

Requirement → design trace:

| Requirements | Where |
|---|---|
| FR-001–FR-003 | R1; [cli.md](./contracts/cli.md); `RECONCILE_MODELS` takes domains from `MODELS` |
| FR-004, FR-005 | R2, R3; [snapshot-files.md](./contracts/snapshot-files.md); data-model §1 |
| FR-006, FR-010 | R5 |
| FR-007 | R1 (F2 client unchanged) |
| FR-008 | R3 (`odoo_reconcile/` locations) |
| FR-009 | R6; [log-events.md](./contracts/log-events.md) |
| FR-011 | data-model §3.1 |
| FR-012–FR-016, FR-022 | R7, R8, R16, R17; data-model §4; [pipeline-tables.md](./contracts/pipeline-tables.md) |
| FR-017, FR-018, FR-023 | data-model §6 |
| FR-019–FR-021 | R10, R11; data-model §5 |
| FR-024 | README changes listed above |
| FR-025 | R12, R13; [quickstart.md](./quickstart.md) §2–3 |
| SC-001 end to end, SC-003 timing, Lakeflow-only syntax | R12, R13; quickstart §4 (required manual Databricks verification, V1–V8) |

## Review warnings settled

| Warning in `reviews/specify-review.md` | Resolution |
|---|---|
| Tool names and lakehouse layer names in the spec | Kept as project context, as the review allows. No design impact. |
| How SC-003 is checked without live Odoo | R13: an automated 4-request budget with a simulated-latency timing assertion in CI, plus a manual `duration_s` measurement against the local Docker Odoo after implementation, recorded as check V3 in `verification/databricks-run.md` (quickstart §4). |
| Approval mechanism and where held-back snapshots are shown | R8: an approval file naming one snapshot, written by `--approve-snapshot`. R9: `crm_reconcile_snapshot_status`, with a warn expectation visible in the pipeline UI, and a README query. |
| Audit rows for companies that leave the reconciled scope | R11: `removal_reason = deleted_or_left_scope` for `res.partner`, explained in the table and column comments and the README. |

## Spec interpretations and stricter choices

The approved spec is unchanged. Where the design reads a spec sentence in a specific way, or is stricter than its wording, it is recorded here so that tasks and tests follow this plan, not a looser reading of the spec.

| # | Spec text | Design | Why | Stricter? |
|---|---|---|---|---|
| I1 | FR-015: "would remove more than the safety threshold of a model's current records in the lakehouse" | The threshold measures, for every snapshot but a model's first, the ids that the **previous ordered complete snapshot** (held back or not; out-of-order snapshots excluded, I4) listed and this one no longer lists, as a share of the **previous snapshot's count**. For a model's first snapshot: lakehouse records whose earliest version predates `started_at − margin` and that it lacks, as a share of **its own count**. The share and margin are those in force when the snapshot started (R16). The README and the status table use these words ("dropped compared with the previous snapshot"), not "newly missing". | The lakehouse count keeps changing, so a verdict computed on it drifts: 72 of 700 (10.3%, held) becomes 72 of 725 (9.9%) and would be applied with no approval (round-1 plan review). Snapshot counts are fixed. | Yes in the normal case: the lakehouse also holds deleted-but-not-yet-removed records, so its count is usually larger than a snapshot's and gives a smaller share. Removals of records created after the previous snapshot are not counted, a bounded, documented gap (R7). |
| I2 | Key Entities: held-back snapshot is "a complete snapshot that would remove more than the safety threshold … visible to the operator until approved or superseded"; edge case "Several snapshots": "only the latest complete, non-held-back snapshot … decides" | A snapshot that follows a held-back one is held back too, even if it does not exceed on its own (sticky hold). A held-back snapshot is never "superseded" by a newer complete snapshot on its own; it leaves `held_back` only when it or a later snapshot is approved. Held snapshots overtaken by a later approval are shown as `bypassed`. | Comparing with the previous snapshot alone would let a second bad snapshot that lacks the same records through (R7). | Yes: more snapshots wait for approval; none is applied that the spec's wording would hold. |
| I3 | FR-020: the detection date "MUST NOT change on later refreshes" | Detection dates never change on reruns, full refreshes, lakehouse growth, edits of other records, later snapshots, settings changes or approvals (data-model §5.2; quickstart A-1). One fail-safe exception: if record versions written before a model's **first** snapshot started arrive after it and push it over the threshold, that snapshot turns `held_back` (with its `lakehouse_first` reason), its removals are undone and their audit rows disappear until the operator approves it, which restores the same dates. | FR-015 forbids applying a snapshot that would remove more than the threshold; when the late evidence shows that it does, FR-015 must win. The movement is only ever towards keeping records, and the warn expectation shows it (quickstart F-5). | Yes (safety over audit continuity in one visible case). |
| I4 | FR-013: "the latest complete snapshot that is not held back" | Complete snapshots that reached the volume after a newer snapshot of the same model are `out_of_order_ignored`: they never decide, are never a predecessor and cannot be approved, though their ids still protect records from removal. | A late, older snapshot inserted into the history would change a held snapshot's predecessor and could release it (R17). | Yes. |
| I5 | FR-015: "an empty snapshot for a model with records always counts as exceeding the threshold" | "A model with records" is judged on frozen evidence: the predecessor listed ids, or the lakehouse holds a record whose earliest version predates `started_at − margin`. | Keeps the empty-snapshot rule monotone. | Equal or stricter. |
| I6 | Assumptions: "both are configurable by the operator" (threshold and margin) | Configurable by adding a row with a later `effective_from` to `crm_reconcile_settings`; existing rows are never edited. | Editing the single value would re-judge past snapshots and release holds in general, which FR-016 forbids (R16). | Yes. |

## Round-1 plan review findings addressed

The round-1 review is archived unchanged at [reviews/round-1/plan-review.md](./reviews/round-1/plan-review.md).

| Finding | Severity | Resolution |
|---|---|---|
| Threshold recomputed against a growing, changing lakehouse; held-back snapshots can be applied without approval; R10 and Risks claims wrong | blocking | Frozen threshold verdict: R7 (rewritten), R16 (versioned settings), R17 (out-of-order snapshots), data-model §3.1, §3.3, §3.4 and §4 (monotonicity guarantees), pipeline-tables contract ("Threshold verdict (frozen)"), R10 and Risks corrected. Regressions F-1 to F-10 and A-1 to A-4 in quickstart §3, including 72/700 then 725 on both bases, edits, late record versions, late and duplicate snapshot files, settings changes, explicit approval and audit stability. |
| Sticky hold changes the spec's held-back definition | warn | Recorded as interpretation I2; new status `bypassed`; data-model §4.5. |
| "Newly missing compared with the previous snapshot" wording for operators | warn | Superseded by the frozen measure, recorded as interpretation I1; the README and status table wording is fixed in the implementation outline (step 6) and the pipeline-tables contract. |
| README has one hard-delete sentence, not two | warn | Project Structure and implementation step 6 now name README line 91 and the `odoo_extract.py` docstring line 33 separately. |
| Lakeflow-only constructs verified only by parsing | warn | R12 decision and implementation step 7: a required manual Databricks verification task with checks V1–V8 and recorded evidence in `verification/databricks-run.md` (quickstart §4). |

## Risks and follow-ups

- **Lakeflow-only syntax is not executed offline.** This covers temporary views, the warn expectation on a materialized view, `read_files` with an explicit schema on empty folders, and `_metadata.file_modification_time`. `sqlfluff` parses it and DuckDB runs the query bodies; the required manual Databricks verification (quickstart §4, V1–V2) runs it for real (R12).
- **Sticky hold delays good snapshots after a bad one.** This is deliberate (R7, I2). The README explains how to approve the newest reviewed snapshot.
- **Held-back status is recomputed on each refresh, but frozen.** For every snapshot except a model's first, the verdict depends only on snapshot files and settings in force, so it cannot change. For a model's first snapshot it can only turn towards `held_back` when older record versions arrive late (fail-safe, I3). No held-back snapshot is ever released without an approval (data-model §4.5).
- **Upload times are evidence.** Out-of-order detection relies on snapshot files never being re-uploaded or overwritten. The extractor never overwrites; the README and the snapshot-files contract tell operators not to re-upload by hand (R17).
- **`res.partner` removals cannot separate a deletion from a company turned into a contact.** The label says so (R11). Classifying them precisely is a README next step.
- **Out-of-scope follow-up:** `specs/002-reliable-odoo-extractor/contracts/cli.md` and its log-events contract do not mention the new options. They stay untouched per the operator constraint, and this feature's contracts extend them.

## Complexity Tracking

No Constitution Check violations; nothing to justify.
