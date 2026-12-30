---

description: "Task list for F3 Detect records deleted in Odoo — reconcile mode, id snapshots, safe deletion in the pipeline and audit"
---

# Tasks: Detect records deleted in Odoo

**Input**: Design documents from `specs/003-detect-odoo-deletes/`

**Prerequisites**: plan.md, spec.md, research.md (R1–R17), data-model.md, contracts/ (cli.md, snapshot-files.md, log-events.md, pipeline-tables.md), quickstart.md, reviews/plan-review.md

**Tests**: Requested. FR-025 makes automated tests part of the feature, and quickstart.md §3 maps every scenario to a test. In each story phase, write the tests first and make sure they fail before you implement. Name tests after the quickstart scenario id so `pytest -k` finds them, for example `test_us2_5_over_threshold_held_back`, `test_f1_frozen_previous_snapshot_basis`, `test_a3_restore_then_new_streak`.

**Organization**: Tasks are grouped by user story so each story can be implemented and tested on its own. The pipeline decision view `crm_reconcile_snapshot_status` is built in two steps: US1 gives it completeness, order and the deciding snapshot; US2 adds the safety threshold, sticky hold, approval and out-of-order exclusion.

**Constraints for whoever implements this list**: work on the current branch `nsandrin-clean`; do not create or switch branches and do not commit unless the coordinator asks. Do not edit anything under `specs/001-ci-pipeline/` or `specs/002-reliable-odoo-extractor/`. Make no live Odoo or Databricks calls: extractor tests use the `responses`-backed `FakeOdoo` and `FakeUploader` in `tests/odoo/conftest.py`; pipeline tests run the real `src/pipeline/crm_pipeline.sql` in DuckDB. `odoo/odoo_client.py` does not change (research R1). `.specify/memory/constitution.md` is an unfilled template and imposes nothing.

**Citations**: field constraints live in `data-model.md`. Tasks cite them as `data-model.md §N Entity.field` and do not repeat them.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: the user story the task belongs to (US1–US4)

## Path Conventions

Single repository, flat layout. Extractor: `odoo/odoo_extract.py`. Pipeline: `src/pipeline/crm_pipeline.sql`. Generator: `src/01_generate_data.py`. Tests: `tests/odoo/` (extractor) and `tests/pipeline/` (DuckDB, new, no `__init__.py`). Docs: `README.md`.

## How the plan-review warnings are handled

| Warning (reviews/plan-review.md) | Task(s) |
|---|---|
| `uploaded_at` taken from a truncated first copy lets a later full copy jump ahead in the order | T030 changes the rule: completeness is judged per `source_file` first, and `uploaded_at(S)` is the earliest `source_modified_at` of a file that is complete on its own. T026 (`test_f7b_truncated_first_copy`) tests it. T040 updates data-model.md §4.1 and contracts/snapshot-files.md to match. |
| "Settings changes never release it" holds only if operators add rows with a later `effective_from` | T040 qualifies the guarantee in contracts/pipeline-tables.md (as snapshot-files.md does for re-uploads); T041 states the rule and its consequence in the README; T027 (`test_f8b_backdated_settings_row_documented`) pins the documented behaviour so a future change is visible. No pipeline check is added: a backdated row cannot be told from a legitimate one without a deployment time the pipeline does not have. |
| pipeline-tables.md points to data-model §4.3 for columns; the list is §4.4 | T040 corrects the reference. |
| R17 residual risk (Auto Loader ingests an earlier-uploaded file in a later refresh) not covered offline | T044 makes V6 record one refresh started while a second snapshot is being uploaded; T045 states the residual risk in the implementation report. |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Test dependency, test folder and the frozen pre-F3 SQL used as the golden "no snapshot" reference.

- [X] T001 Add `duckdb==2.0.1` to `requirements-test.txt`, keeping every existing pin. Do not touch `odoo/requirements.txt` (no new runtime dependency; plan Technical Context).
- [X] T002 Check the T001 pin on Python 3.11 before writing any pipeline test: create a throwaway 3.11 virtual environment (`py -3.11 -m venv .venv311` or `python3.11 -m venv .venv311`), run `pip install -r requirements-test.txt` and `python -c "import duckdb; duckdb.sql('select 1').fetchall()"`, then delete the environment. If no 3.11 interpreter is available, say so in the T045 report and treat the first CI run as the check. If the pin fails, choose the newest version with 3.11 wheels and update `requirements-test.txt` and `specs/003-detect-odoo-deletes/contracts/cli.md` "Test check" to match.
- [X] T003 [P] Create `tests/pipeline/` (no `__init__.py`) and `tests/pipeline/fixtures/`. Copy the current `src/pipeline/crm_pipeline.sql` byte for byte to `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql`. It is the golden reference for US1-4 and FR-022 and must never be edited afterwards.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The DuckDB harness, the extended Odoo fakes, the refactor of today's "latest version" logic into temporary views, the new bronze and settings objects, the CLI argument rules and the empty folders. Everything here is needed by more than one story.

**⚠️ CRITICAL**: Finish this phase before starting any user story.

- [X] T004 Write the DuckDB harness in `tests/pipeline/conftest.py` (research R12). As built, the harness lives in `tests/pipeline/pipeline_harness.py` and `tests/pipeline/conftest.py` holds only the fixtures, because several `conftest` modules share one module name (implementation-report §1):
  - Read a SQL file (default `src/pipeline/crm_pipeline.sql`; a parameter allows `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql`), strip `--` comments, and split on statement-ending `;`.
  - Translate each statement with one explicit table: `CREATE OR REFRESH MATERIALIZED VIEW name [(constraints)] [COMMENT '…'] AS q` and `CREATE TEMPORARY VIEW name AS q` become `CREATE VIEW name AS q`; `CREATE OR REFRESH STREAMING TABLE` statements and the `read_files` materialized views (`dim_crm_tag`, `dim_crm_industry`) are skipped and replaced by fixture tables; `try_element_at` becomes a DuckDB macro; `explode(` becomes `unnest(`; two-argument `DATEDIFF(a, b)` becomes `datediff('day', b, a)`. Fail loudly on any `read_files`, `STREAM` or `${` left after translation.
  - Keep the constraint text of each materialized view in a dict, so tests can evaluate an expectation predicate (for example `snapshot_not_held_back`) against the view.
  - Fixture builders that create typed tables for every source the SQL reads that it does not create: `bronze_odoo_crm_lead`, `bronze_odoo_res_partner`, `dim_crm_tag`, `dim_crm_industry`, `dim_store`, `gold_daily_sales`, and (from T008) `bronze_odoo_ids` and `bronze_odoo_snapshot_approvals`. The default baseline is a handful of leads (open, won, archived lost, one of `type = 'lead'`), companies (one referenced by an open opportunity), tags, industries and stores, as quickstart §3 describes; helpers add record versions with a given `write_date` and `_extracted_at`.
  - Helpers `add_snapshot(model, started_at, ids, uploaded_at, source_file=None, drop_end_row=False, override=...)` that write rows shaped like `data-model.md §1 Id snapshot` (fields `row_type`, `snapshot_id`, `model`, `started_at`, `expected_count`, `actual_count`, `id`) plus `source_file` and `source_modified_at` from `data-model.md §3.1 bronze_odoo_ids`, and `add_approval(snapshot_id, model)` shaped like `data-model.md §2 Snapshot approval`.
  - `run(con)` (re)creates every view; `rows(con, table)` returns sorted tuples. Every test uses a fresh in-memory connection.
- [X] T005 In `tests/pipeline/test_crm_deletes.py`, add `test_pre_f3_golden_matches_current_sql`: run the T004 harness once with `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql` and once with `src/pipeline/crm_pipeline.sql` on the same baseline fixtures, and assert identical row sets for `silver_crm_opportunities`, `dim_crm_customer`, `gold_crm_opportunities` and `gold_store_b2b_monthly`. It must pass before T007. Add `test_fr023_bronze_unchanged`: snapshot every bronze fixture table before `run(con)` and assert it is unchanged after all views are queried.
- [X] T006 [P] Extend `tests/odoo/conftest.py` (keeping every F2 test green):
  - `FakeOdoo` answers `search` with ids filtered by the request `domain` (at least the F2 `MODELS` domains: `active in [True, False]`, `is_company = True`), `order = "id asc"`, `offset` and `limit`, and `search_count` with the scoped count; seed helpers `seed_ids(model, ids, archived=..., companies=...)`; queued outcomes (503, 401, short page, wrong count) still override the default answer per call, so tests can fail one page.
  - Record each request's method, `domain` and `context` so tests can assert `context.active_test = false` and the domain.
  - `FakeUploader.fail_on` also matches `odoo_reconcile/...` relative paths.
  - A fake monotonic clock fixture that advances a fixed number of seconds per Odoo request (for the R13 budget test).
- [X] T007 In `src/pipeline/crm_pipeline.sql`, move today's "latest version" logic unchanged into two temporary views, `crm_lead_latest` and `res_partner_latest` (`data-model.md §3.4`), and make `silver_crm_opportunities` read `FROM crm_lead_latest` and `dim_crm_customer` use `res_partner_latest` instead of its `latest` CTE. Columns, comments, expectations and archived rows stay exactly as they are. T005 must still pass.
- [X] T008 In `src/pipeline/crm_pipeline.sql`, add a "RECONCILIATION" section with:
  - `bronze_odoo_ids`: `CREATE OR REFRESH STREAMING TABLE … FROM STREAM read_files('/Volumes/workspace/retail_demo/raw/odoo_reconcile/snapshots/', format => 'json', schema => '…')` with an explicit schema (research R14) covering every `data-model.md §1 Id snapshot` field (`row_type`, `snapshot_id`, `model`, `started_at`, `expected_count`, `actual_count`, `id`, `_extracted_at`), plus `source_file`, `source_modified_at` (`_metadata.file_modification_time`) and `_ingested_at` from `data-model.md §3.1 bronze_odoo_ids`.
  - `bronze_odoo_snapshot_approvals` from `…/odoo_reconcile/approvals/` with an explicit schema for `data-model.md §2 Snapshot approval` (`snapshot_id`, `model`, `approved_at`, `approved_by`, `reason`) plus `source_file` (`data-model.md §3.2`).
  - `crm_reconcile_settings` as a `VALUES` list whose first row is the default in `data-model.md §3.3 crm_reconcile_settings` (`effective_from`, `max_removal_share`, `clock_margin_minutes`), with a comment that rows are only appended, never edited (research R16).
  - Table comments for all three. Update the T004 harness so the two bronze tables are fixture tables with the same columns, and keep the statements passing `sqlfluff lint src` (LT01, LT02).
- [X] T009 In `tests/pipeline/test_crm_deletes.py`, add `test_r16_settings_rows_valid`: the first row of `crm_reconcile_settings` equals the default in `data-model.md §3.3`, `effective_from` values strictly increase in `VALUES` order, every `max_removal_share` is in `(0, 1]` and every `clock_margin_minutes` is ≥ 0.
- [X] T010 [P] In the new file `tests/odoo/test_reconcile.py`, write `test_cli_rules` (quickstart §3 "CLI rules"; contracts/cli.md "Argument rules"): `--reconcile --full`, `--reconcile --approve-snapshot X`, `--approve-snapshot` without `--volume`, a bad snapshot id, and `--reason` alone each exit 2 with no Odoo request and no upload. Add `test_reconcile_and_approve_never_open_state`: with `--state` pointing at a missing path and at an existing file, the file is never opened or created (patch `load_state`/`save_state` to fail if called).
- [X] T011 In `odoo/odoo_extract.py`, add the module constants `RECONCILE_MODELS`, `ID_PAGE` and `SNAPSHOT_ID_RE` with the values in contracts/cli.md "Module constants", the exception `SnapshotIncomplete(Exception)`, and the options `--reconcile`, `--approve-snapshot SNAPSHOT_ID` and `--reason TEXT` with the argument rules in contracts/cli.md (argparse errors, exit 2, before any Odoo client is built). `main(argv)` dispatches to `run_reconcile` / `run_approve` stubs that raise `NotImplementedError`, and never reaches `load_state`/`save_state` in those modes. Without the new options, `run()` and all F2 behaviour stay identical (FR-010). T010 passes.
- [X] T012 [P] In `src/01_generate_data.py`, create the empty folders `odoo_reconcile/snapshots/` and `odoo_reconcile/approvals/` under the output folder with `os.makedirs(..., exist_ok=True)` (research R14). In `tests/test_generator.py`, add `test_reconcile_folders_created` asserting both exist and are empty after a run; `test_runs_are_byte_identical` and `test_data_dir_untouched` must still pass.

**Checkpoint**: harness and fakes in place; pipeline output unchanged; new tables exist and are empty; CLI accepts the new options.

---

## Phase 3: User Story 1 - Opportunities deleted in Odoo disappear from the dashboard (Priority: P1) 🎯 MVP

**Goal**: A complete id snapshot that lacks a record removes it from `silver_crm_opportunities` or `dim_crm_customer`, and therefore from the gold tables; with no snapshot or a snapshot listing everything, nothing changes. The extractor writes such snapshots.

**Independent Test**: Run `python -m pytest -q tests/pipeline -k "us1 or us2_2 or us2_3 or us2_4 or superseded or fr014 or duplicate_upload"` (the T014 safety tests are part of this checkpoint; tasks-review warning 3) and `tests/odoo/test_reconcile.py -k "us1 or fr005 or fr002"`. A snapshot lacking opportunity 42 removes it from silver, gold and its store's B2B month; every other row is unchanged.

### Tests for User Story 1 ⚠️ write first, make sure they fail

- [X] T013 [P] [US1] In `tests/pipeline/test_crm_deletes.py`, add `test_us1_4_no_snapshot_equals_pre_f3` (no snapshot rows: silver, dimension and gold equal the T003 golden SQL's output; FR-022), `test_us1_3_full_snapshot_removes_nothing` (complete snapshot listing every lead and company: nothing removed, status `applied`), `test_us1_1_deleted_opportunity_removed` (snapshot lacking lead 42 whose latest `write_date` is before `started_at − 10 min`: 42 absent from `silver_crm_opportunities`, `gold_crm_opportunities` and its store's `gold_store_b2b_monthly` counts; every other row equal to the no-snapshot run) and `test_us1_2_deleted_company_removed` (snapshot lacking company 7, referenced by an open opportunity: 7 absent from `dim_crm_customer`; the opportunity stays with its `customer_id`/`customer_name` and null `industry`; data-model §6).
- [X] T014 [P] [US1] In `tests/pipeline/test_crm_deletes.py`, add `test_us2_2_incomplete_snapshot_ignored` (count ≠ `expected_count`; no `end` row; inconsistent metadata across rows; unknown model or mismatched id prefix: each `incomplete_ignored` with a reason, nothing removed), `test_us2_3_archived_lost_kept` (archived lost lead listed in the snapshot stays with `status = lost` and `active = false`; SC-002), `test_us2_4_recent_write_protected` (lead written 5 min before `started_at` and absent: not removed; SC-005), `test_superseded_older_snapshot` (two complete snapshots: newest `applied`, older `superseded`), `test_fr014_later_snapshot_protects` (record absent from the deciding snapshot but present in a later complete snapshot of any status stays; data-model §5.1) and `test_edge_duplicate_upload_identical` (same snapshot rows from two file names give the same result as one). These pipeline safety cases live in US1 because they are part of the deciding rule built here; US2 adds the threshold.
- [X] T015 [P] [US1] In `tests/odoo/test_reconcile.py`, add `test_fr005_snapshot_file_format` (successful `--reconcile` without `--volume`: one file per model at the path in contracts/snapshot-files.md "Locations", both sharing the run stamp; every row carries the same metadata; ascending ids; last row `end`; `snapshot_id` equals the file stem), `test_fr005_empty_scope_end_row_only` (empty scope: one `end` row with both counts 0), `test_fr002_archived_ids_included` (archived leads and companies are in the files; every request carries `context.active_test = false` and the F2 domain from `MODELS`), `test_us1_paging` (`ID_PAGE = 2`, 5 ids: three `search` calls with offsets 0, 2, 4, all ids in the file) and `test_reconcile_upload_paths` (with `--volume`: each file uploaded to `odoo_reconcile/snapshots/<model_folder>/…`, `crm.lead` uploaded before `res.partner` is read, nothing under `odoo/`; FR-008).

### Implementation for User Story 1

- [X] T016 [US1] In `src/pipeline/crm_pipeline.sql`, add the temporary view of complete snapshots and the first version of `crm_reconcile_snapshot_status` (materialized view):
  - de-duplicate `bronze_odoo_ids` on `(snapshot_id, row_type, id)`; judge completeness per `data-model.md §4.1` using `Id snapshot.row_type`, `.model`, `.started_at`, `.expected_count`, `.actual_count`, `.id` and `.snapshot_id` from `data-model.md §1`; incomplete snapshots get `status = 'incomplete_ignored'` and a `reason` (`no end row`, `count mismatch 699/700`, …);
  - order complete snapshots per model by `(started_at, snapshot_id)` into `seq`; join each to the `crm_reconcile_settings` row in force at `started_at` (`data-model.md §3.3`), using minute arithmetic both engines accept (research R12);
  - deciding `D(m)` = highest `seq`; status `applied` for it and `superseded` for older complete snapshots;
  - informational `records_in_lakehouse`, `records_judged`, `missing_count` (`data-model.md §4.3`) and the columns of `data-model.md §4.4` that exist at this stage; the remaining §4.4 columns come in US2.
- [X] T017 [US1] In `src/pipeline/crm_pipeline.sql`, add the temporary view `crm_deleted_ids` (`data-model.md §5.1`): records of `crm_lead_latest`/`res_partner_latest` in `missing(D(m))` (latest `write_date` before `started_at − margin`, id absent) and not listed by any later complete snapshot of the model, whatever its status. Add `WHERE NOT EXISTS (…crm_deleted_ids…)` to `silver_crm_opportunities` and `dim_crm_customer` (data-model §6). Gold statements are not changed (FR-017). T013 and T014 pass.
- [X] T018 [US1] In `odoo/odoo_extract.py`, implement `read_ids(odoo, model) -> (started_at, expected_count, ids)` per research R1–R2: take `started_at` (UTC, format of `data-model.md §1 Id snapshot.started_at`) just before one `search_count` call, then page `search` with the `MODELS[model][0]` domain, `context = {"active_test": False}`, `order = "id asc"`, `limit = ID_PAGE` and increasing `offset` until a short page. Raise `SnapshotIncomplete` with the message format in contracts/log-events.md (`crm.lead read 500 of 700 ids`) when `len(ids) != expected_count` or ids repeat. Call `odoo.call` directly; `odoo_client.py` does not change.
- [X] T019 [US1] In `odoo/odoo_extract.py`, implement `write_snapshot(ids, out, model, stamp, started_at, expected_count, extracted_at) -> Path`: rows per `data-model.md §1 Id snapshot` (`row_type`, `snapshot_id`, `model`, `started_at`, `expected_count`, `actual_count`, `id`, `_extracted_at`) at the path in contracts/snapshot-files.md; write `.<name>.tmp` in the same folder with `encoding="utf-8"`, flush, `os.fsync`, then `os.replace`; if the final-named file already exists, fail without touching it; remove the temp file on any failure.
- [X] T020 [US1] In `odoo/odoo_extract.py`, implement `run_reconcile(args, odoo, results)`: one run stamp for both models; for each model in `RECONCILE_MODELS`, `read_ids` → `write_snapshot` → upload with `make_uploader(volume)` to the same relative path when `--volume` is set; append a result dict with the fields in `data-model.md §7` (`snapshot_result`) to `results`; stop at the first failing model (later models get no result); never call `load_state` or `save_state`. Wire it into `main()` in place of the T011 stub. T015 passes.

**Checkpoint**: US1 delivers the core value. A good snapshot removes deleted records; no snapshot, a full snapshot, incomplete snapshots, archived records and recently written records remove nothing.

---

## Phase 4: User Story 2 - A bad snapshot never wipes the pipeline (Priority: P1)

**Goal**: Failed or partial extractor runs publish nothing; the pipeline holds back snapshots that would remove more than the threshold (frozen verdict, sticky hold), ignores out-of-order snapshots, and releases a hold only on an explicit approval naming that snapshot or a later one.

**Independent Test**: `python -m pytest -q tests/odoo/test_reconcile.py -k "us2 or fr004 or overwrite or fr007 or approve"` and `tests/pipeline -k "us2 or f1 or f2 or f3 or f4 or f5 or f6 or f7 or f8 or f9 or f10 or sticky or one_of_n"`: none of the crafted snapshots removes a record that should stay, and each is reported as held back or ignored.

### Tests for User Story 2 ⚠️ write first, make sure they fail

- [X] T021 [P] [US2] In `tests/odoo/test_reconcile.py`, add `test_us2_1_failed_page_publishes_nothing` (`ID_PAGE = 2`; the second `search` page fails until retries are exhausted: no final-named and no temp file for `crm.lead`, nothing uploaded, `res.partner` not attempted, exit 1, result `status = failed`), `test_fr004_count_mismatch` (`search_count` 701, 700 ids) and `test_fr004_duplicate_ids` (both fail with `SnapshotIncomplete`, nothing published), `test_never_overwrite_existing_snapshot` (final-named file already exists for the run stamp: model fails, file bytes unchanged, nothing uploaded, exit 1), `test_edge_earlier_model_stays_published` (`res.partner` upload fails after `crm.lead` uploaded: `crm.lead` file stays, exit 1) and `test_fr007_retry_and_auth` (503 then 200 on `search`: one `odoo_retry` then success; 401 on `search_count`: immediate failure, exit 1; the API key never appears in any log line).
- [X] T022 [P] [US2] In `tests/odoo/test_reconcile.py`, add `test_fr016_approve_helper` (`--approve-snapshot crm_lead_ids_20261224T060000Z --volume V --reason x` with no `ODOO_API_KEY`: `approve_<id>.jsonl` written locally and uploaded to `odoo_reconcile/approvals/`, one row with the fields of `data-model.md §2 Snapshot approval`, `model = crm.lead` derived from the prefix, `approved_by` from `getpass.getuser()`, no Odoo request, exit 0) and `test_fr016_approve_upload_fails` (upload fails: exit 1).
- [X] T023 [P] [US2] In `tests/pipeline/test_crm_deletes.py`, add `test_us2_5_over_threshold_held_back` (S1 applied, S2 lacks 20% of S1's leads: S2 `held_back` with a `previous_snapshot` reason, nothing removed by S2, S1 stays `applied`, the `snapshot_not_held_back` predicate is violated by S2's row), `test_us2_5_empty_snapshot_held_back` (complete snapshot with counts 0 while the model has old-enough records: `held_back`, reason `empty snapshot`), `test_sticky_hold_two_bad_snapshots` (two consecutive snapshots lacking the same 20%: both `held_back`, nothing removed), `test_us2_6_approval_applies` (approval naming the held snapshot: `applied`, its removals happen; approvals naming another snapshot, an unknown id, an incomplete snapshot or an out-of-order snapshot change nothing) and `test_edge_one_of_n_applied` (700 fixture ids, snapshot lacks one: applied).
- [X] T024 [P] [US2] In `tests/pipeline/test_crm_deletes.py`, add a helper `assert_run_state(con, expected_status, expected_silver_ids, expected_dim_ids, expected_audit)` that also runs the views a second time on the same inputs and asserts identical output (rerun stability), then add `test_f1_frozen_previous_snapshot_basis`, `test_f2_frozen_first_snapshot_basis`, `test_f3_edits_after_hold` (both the F-1 and F-2 setups) and `test_f4_late_record_versions` (both setups), each following the exact sequences and expectations of quickstart §3 "Frozen threshold verdict" rows F-1 to F-4. Assert the full status table after every run. Audit expectations that need `deleted_crm_records` are added in T036; until then assert silver and dimension only.
- [X] T025 [P] [US2] In `tests/pipeline/test_crm_deletes.py`, add `test_f5_first_snapshot_fail_safe`, `test_f6_late_snapshot_file_out_of_order` (with its control case), `test_f7_duplicate_snapshot_file`, `test_f8_settings_change`, `test_f9_explicit_approval` and `test_f10_approval_bypasses_earlier_hold`, following quickstart §3 rows F-5 to F-10 exactly, with the T024 helper.
- [X] T026 [P] [US2] In `tests/pipeline/test_crm_deletes.py`, add `test_f7b_truncated_first_copy` (plan-review warning 1): S1 applied; a truncated copy of S2 (no `end` row) lands at time t1; S3 (complete, later `started_at`) lands at t2 > t1; a full copy of S2 under another file name lands at t3 > t2. Expected: S2's `uploaded_at` is t3 (the earliest file complete on its own), so S2 is `out_of_order_ignored`; S3's `predecessor_snapshot_id` is S1; S3's verdict equals that of a run without any S2 file.
- [X] T027 [P] [US2] In `tests/pipeline/test_crm_deletes.py`, add `test_f8b_backdated_settings_row_documented` (plan-review warning 2): S2 held at 10.3% with the default row; add a settings row with `effective_from` before S2's `started_at` and `max_removal_share = 0.20` (breaking the R16 operator rule). Assert the behaviour the contract documents after T040: S2 is re-judged with 0.20 and released. The test's docstring says it pins a documented limitation, so a later safeguard that changes the outcome must update the contract, the README and this test together.

### Implementation for User Story 2 (extractor)

- [X] T028 [US2] In `odoo/odoo_extract.py`, make `run_reconcile` meet T021: on `SnapshotIncomplete`, `OdooError` or an upload error, record `status = failed`, the redacted `error`, `file = null` when not published and the right `upload` value (`failed` or `not_attempted`), remove any temp file, stop the loop and make `main` return 1; reuse the F2 client's retries and masking unchanged (FR-007). An earlier model's published and uploaded file is left as it is.
- [X] T029 [US2] In `odoo/odoo_extract.py`, implement `run_approve(args)` per contracts/cli.md and research R8: validate with `SNAPSHOT_ID_RE`, derive `model` from the prefix, write `<out>/odoo_reconcile/approvals/approve_<snapshot_id>.jsonl` with the fields of `data-model.md §2 Snapshot approval` (`snapshot_id`, `model`, `approved_at` in the `YYYY-MM-DD HH:MM:SS` UTC form, `approved_by`, `reason`), upload it to the same relative path, build no Odoo client and read no `ODOO_*` setting. Return 0 on upload success, 1 on failure. T021 and T022 pass.

### Implementation for User Story 2 (pipeline)

- [X] T030 [US2] In `src/pipeline/crm_pipeline.sql`, extend `crm_reconcile_snapshot_status` with out-of-order exclusion (`data-model.md §4.1`): judge completeness per `(snapshot_id, source_file)` with the rules of `data-model.md §4.1` and set `uploaded_at(S)` to the earliest `source_modified_at` among files of `S` that are complete on their own (plan-review warning 1; a snapshot with no complete file stays `incomplete_ignored`), set `is_out_of_order` and `status = 'out_of_order_ignored'` with the `uploaded after newer …` reason, and number `seq` over ordered complete snapshots only. Out-of-order snapshots keep protecting records in `crm_deleted_ids` (they are complete snapshots).
- [X] T031 [US2] In `src/pipeline/crm_pipeline.sql`, add the frozen threshold verdict of `data-model.md §4.2` to `crm_reconcile_snapshot_status`: `predecessor_snapshot_id`, `threshold_basis` (`previous_snapshot` / `lakehouse_first`), `threshold_count` (`dropped` from the predecessor's ids, or for `seq = 1` lakehouse records with `first_write < started_at − margin` that it lacks, `first_write` being `MIN(write_date)` over all bronze versions per `data-model.md §3.4`), `threshold_base`, `threshold_share`, `has_evidence`, `exceeds_threshold`, and the settings columns `max_removal_share`, `clock_margin_minutes`, `settings_effective_from` from the row in force at `started_at` (`data-model.md §3.3 crm_reconcile_settings.max_removal_share`, `.clock_margin_minutes`, `.effective_from`). No input may be the current lakehouse count.
- [X] T032 [US2] In `src/pipeline/crm_pipeline.sql`, add approval and the sticky hold (`data-model.md §4.2`, §4.5): `is_approved` from `bronze_odoo_snapshot_approvals` matching `(snapshot_id, model)` of an ordered complete snapshot (`data-model.md §2 Snapshot approval.snapshot_id`, `.model`); `blocks`; running `MAX(...) OVER (PARTITION BY model ORDER BY seq)` for `last_block_seq` and `last_approval_seq`; `held`; `held_by_snapshot_id`; `D(m)` = highest `seq` not held; statuses `applied`, `superseded`, `held_back` (held and newer than `D(m)`, or no `D(m)`), `bypassed` (held and older than `D(m)`); the `reason` texts listed in `data-model.md §4.4`. Add the warn-only expectation `CONSTRAINT snapshot_not_held_back EXPECT (status <> 'held_back')` and the table comment from contracts/pipeline-tables.md. `crm_deleted_ids` keeps using `D(m)`, so held, bypassed and out-of-order snapshots remove nothing. T023 to T027 pass (audit assertions follow in US3).

**Checkpoint**: US1 and US2 together are the safe MVP: deletions apply only from complete, in-order, non-held snapshots, and the operator approves exceptions by snapshot id.

---

## Phase 5: User Story 3 - Every removal leaves an audit trail (Priority: P2)

**Goal**: `deleted_crm_records` holds one row per removed record with a stable detection date, the detecting snapshot, restored state and a plain `removal_reason`.

**Independent Test**: `python -m pytest -q tests/pipeline -k "us3 or a1 or a2 or a3 or a4"`: after a run that removes lead 42 and company 7, the audit table holds one row each with the fields of `data-model.md §5.2`; detection dates never move.

### Tests for User Story 3 ⚠️ write first, make sure they fail

- [X] T033 [P] [US3] In `tests/pipeline/test_crm_deletes.py`, add `test_us3_1_audit_rows` (lead 42 and company 7 removed: one row each with every column of `data-model.md §5.2 deleted_crm_records`; `expected_revenue` and `status` set for the lead and null for the company; `removal_reason` `deleted` / `deleted_or_left_scope`; `detection_date` = date of `started_at`), `test_us3_2_detection_date_stable` (a later applied snapshot also lacking 42: still one row, `detected_at` unchanged) and `test_us3_3_restored` (a later complete snapshot lists 42: 42 back in silver with its latest version; `is_deleted = false`, `restored_at` and `restored_by_snapshot_id` set).
- [X] T034 [P] [US3] In `tests/pipeline/test_crm_deletes.py`, add `test_a1_audit_stability`, `test_a2_held_or_bypassed_no_audit`, `test_a3_restore_then_new_streak` and `test_a4_restored_by_held_snapshot`, following quickstart §3 "Audit stability" rows A-1 to A-4 exactly, with the T024 helper asserting `deleted_crm_records` after every run.

### Implementation for User Story 3

- [X] T035 [US3] In `src/pipeline/crm_pipeline.sql`, add the materialized view `deleted_crm_records` per `data-model.md §5.2`: rows only from snapshots with status `applied` or `superseded`; `L(r)`, `last_seen_before(r)`, `detected_at`, `detection_date`, `detected_by_snapshot_id`, `is_deleted` (equal to membership in `crm_deleted_ids`), `restored_at`, `restored_by_snapshot_id`, `record_name`, `expected_revenue`, `status`, `last_odoo_write_date` and `removal_reason` (`data-model.md §5.2 deleted_crm_records.removal_reason`). Add the table comment and the `removal_reason` column comment from contracts/pipeline-tables.md. Exactly one row per `(model, record_id)`. Any helper (per-snapshot missing ids) is a temporary view. T033 and T034 pass.
- [X] T036 [US3] In `tests/pipeline/test_crm_deletes.py`, add the `deleted_crm_records` assertions that T024 and T025 deferred (F-5 rows disappearing and returning with their original `detected_at`, F-9 audit dates, F-10 no row from S2) and make them pass.

**Checkpoint**: removals are explainable from the audit table alone.

---

## Phase 6: User Story 4 - Operators can run and schedule reconciliation (Priority: P2)

**Goal**: Reconcile and approve runs log in the F2 JSON-lines format with the new events and fields; watermarks are untouched; the README explains the whole operation.

**Independent Test**: `python -m pytest -q tests/odoo/test_reconcile.py -k "us4 or fr009 or fr010 or budget"` and a read of the README Pipeline section against US4-4.

### Tests for User Story 4 ⚠️ write first, make sure they fail

- [X] T037 [P] [US4] In `tests/odoo/test_reconcile.py`, add `test_us4_1_sc003_request_budget` (fake Odoo with 700 leads, some archived, and 150 companies; `--reconcile --volume V`; the T006 clock adds 2 s per request: 2 files uploaded under `odoo_reconcile/snapshots/…`; exactly 4 requests, `search_count` and `search` per model; no `fields_get` or `search_read`; `snapshot_result` ids 700 and 150; `run_summary.duration_s < 30`; exit 0; research R13), `test_us4_2_sc007_state_bytes_unchanged` (existing state file; reconcile with and without `--volume`, succeeding and failing: file bytes identical), `test_us4_3_no_volume_local_only` (`make_uploader` never called; `upload = skipped_no_volume`) and `test_fr009_sc008_log_events` (`run_start` with `mode = reconcile` and no `state_path`; one `snapshot_result` per attempted model with every field of contracts/log-events.md, INFO when ok and ERROR when failed; `approval_result` and `mode = approve` for an approve run; `run_summary` last with `snapshots_published`, `records_total` = ids read and `files_uploaded`; every line valid JSON).
- [X] T038 [P] [US4] In `tests/odoo/test_reconcile.py`, add `test_fr010_incremental_unchanged`: an incremental run's `run_start` keeps exactly the F2 fields (F2 already emits `mode: "incremental"|"full"` there), its `run_summary` contains no `mode` or `snapshots_published`, and the existing F2 test modules pass unchanged (`python -m pytest -q tests/odoo`).

### Implementation for User Story 4

- [X] T039 [US4] In `odoo/odoo_extract.py`, emit the events of contracts/log-events.md for reconcile and approve runs: `run_start` (`mode`, `volume`, `models` and `retry` for reconcile, `snapshot_id` for approve, no `state_path`), one `snapshot_result` per result dict from `run_reconcile` (INFO/ERROR by status), `approval_result`, and the `run_summary` additions (`mode`, `models_processed`, `models_total`, `records_total`, `files_uploaded`, `snapshots_published` for reconcile, `duration_s` from run start). Keep F2's summary-on-interrupt behaviour and masking. Incremental and full runs emit exactly the F2 fields. Replace the hard-delete sentence in the module docstring (line 33) with a pointer to `--reconcile`. T037 and T038 pass.

**Checkpoint**: all four stories work offline.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Contract fixes from the plan review, the README, full checks, the manual Databricks verification and the report.

- [X] T040 [P] Update the F3 design docs to match the implementation (only files under `specs/003-detect-odoo-deletes/`): in `data-model.md` §4.1 and `contracts/snapshot-files.md` ("What the pipeline accepts as complete"), state the per-file completeness rule for `uploaded_at`; in `contracts/pipeline-tables.md`, change "Columns are listed in data-model §4.3" to §4.4, and qualify "settings changes never release it" with "provided every new settings row has an `effective_from` later than its deployment (research R16); a backdated row re-judges snapshots that started after it", mirroring the re-upload rule in snapshot-files.md.
- [X] T041 Update `README.md` Pipeline section (FR-024; plan implementation outline step 6): reconcile mode and its weekly schedule next to the daily incremental extract (How-to-run step 8 mentions the weekly `--reconcile`); snapshot and approval locations; the completeness safeguards; the threshold in the plan's exact words ("ids the previous complete snapshot listed and this one no longer lists, as a share of the previous snapshot's count (for a model's first snapshot: lakehouse records it lacks, as a share of its own count)"), the 10% / 10-minute defaults and how to add a settings row (never edit one; a backdated row breaks the guarantee); statuses `applied`, `superseded`, `held_back`, `bypassed`, `out_of_order_ignored`, `incomplete_ignored`; the operator query from contracts/pipeline-tables.md; how to approve with `--approve-snapshot`; the rule never to re-upload, rename or delete snapshot files; `deleted_crm_records` and what `deleted_or_left_scope` means; the new tables in the CRM tables list. Replace the "Hard deletes in Odoo are not captured" sentence (line 91).
- [ ] T042 Run `ruff check .`, `sqlfluff lint src` and `python -m pytest -q --durations=5 --cov` from the repository root. All pass; coverage of `odoo/odoo_client.py` and `odoo/odoo_extract.py` stays ≥ 80%; new tests add under 10 s in total; no test makes a network call. Fix any failure in the owning task's file.
  - Latest run (2026-12-28, after repair round 1, Windows, Python 3.11.18, duckdb 2.0.1): ruff and sqlfluff pass; 296 tests pass in 33.53 s; coverage 100% for both files; no network. **Not met: the time budget.** The 103 new extractor and pipeline tests take 20.17–20.63 s (extractor tests under 1 s; implementation-report §2.3). The floor is DuckDB planning the full pipeline SQL, about 0.1 s per refresh, over about 125 refreshes. The whole suite stays inside the 1-minute CI step. Left open for a decision: accept the budget, or adopt parallel test execution.
- [X] T043 Walk through quickstart.md §2–3 and confirm every scenario row has a test with the named id (extractor rows, pipeline rows, F-1 to F-10, F-7b, F-8b, A-1 to A-4). List any gap and add the missing test.
- [ ] T044 Manual Databricks verification (required; operator; live systems; outside CI; research R12, quickstart §4). Run checks V1–V8 exactly as quickstart §4 describes and record each in `specs/003-detect-odoo-deletes/verification/databricks-run.md` with date/time (UTC), operator, commit hash, pipeline and update ids, snapshot ids, the exact commands and SQL with copied output, `snapshot_not_held_back` event-log rows, and `PASS`/`FAIL`. For V6, also record one pipeline refresh started while a second snapshot file is being uploaded, and the status rows after it (plan-review warning 4; research R17 residual risk). A failure is fixed and rerun; the failing record is kept. This task is done only when every check is `PASS`.
- [ ] T045 Write `specs/003-detect-odoo-deletes/implementation-report.md`: tasks done, test and lint results with timings and coverage, the T002 Python 3.11 check, how each plan-review warning was handled (table above), the R17 residual risk (Auto Loader listing order) as accepted or as covered by T044 V6, the out-of-scope drift in `specs/002-reliable-odoo-extractor/contracts/` (plan Risks), and the feature status: "offline-verified, Databricks verification pending" until T044 is complete. Report the same status to the coordinator; do not commit.


---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (T001–T003)**: no dependencies. T002 after T001.
- **Foundational (T004–T012)**: after Setup. Blocks every story. Inside it: T004 → T005 → T007 → T008 → T009; T006, T010, T012 in parallel with the pipeline chain; T011 after T010.
- **US1 (T013–T020)**: after Foundational. Pipeline (T013, T014 → T016 → T017) and extractor (T015 → T018 → T019 → T020) chains are independent.
- **US2 (T021–T032)**: after US1 (extends `crm_reconcile_snapshot_status` and `run_reconcile`). Extractor (T021, T022 → T028 → T029) and pipeline (T023–T027 → T030 → T031 → T032) chains are independent.
- **US3 (T033–T036)**: after US2's pipeline chain (audit rows depend on statuses).
- **US4 (T037–T039)**: after US1's extractor chain and T028–T029; independent of US2's and US3's pipeline work.
- **Polish (T040–T045)**: T040 and T041 after US2–US4; T042–T043 after all stories; T044 after T042 and a deployment; T045 last.

### User story dependencies

```text
Setup → Foundational ─┬─ US1 (P1, MVP) ─┬─ US2 (P1) ─── US3 (P2)
                      │                 └──────────── US4 (P2, needs US2 extractor tasks T028–T029)
                      └─ (T012 generator folders, any time before T044)
```

### Within each story

Tests first and failing → SQL/extractor implementation → re-run the story's `pytest -k` selection.

## Parallel Opportunities

- Setup: T003 alongside T001–T002.
- Foundational: T006 (Odoo fakes), T010 → T011 (CLI) and T012 (generator) alongside the pipeline chain T004 → T009.
- US1: T013, T014 (pipeline tests) and T015 (extractor tests) together; then the pipeline chain T016 → T017 alongside the extractor chain T018 → T020.
- US2: T021, T022, T023, T024, T025, T026, T027 are all test-writing tasks in two files; T021/T022 (`tests/odoo/test_reconcile.py`) can go to one person and T023–T027 (`tests/pipeline/test_crm_deletes.py`) to another. Then T028 → T029 alongside T030 → T031 → T032.
- US3 and US4 can run in parallel once US2 is done (different files: SQL vs extractor).
- Polish: T040 and T041 together.

### Parallel example: User Story 1

```text
Developer A: T013 + T014 (tests/pipeline/test_crm_deletes.py) → T016 → T017 (src/pipeline/crm_pipeline.sql)
Developer B: T015 (tests/odoo/test_reconcile.py) → T018 → T019 → T020 (odoo/odoo_extract.py)
```

### Parallel example: User Story 2

```text
Developer A: T021 + T022 → T028 → T029 (odoo/odoo_extract.py)
Developer B: T023–T027 → T030 → T031 → T032 (src/pipeline/crm_pipeline.sql)
```

## Implementation Strategy

### MVP first (US1 + US2)

1. Phase 1 and Phase 2: harness, fakes, refactor (golden test green), new tables, CLI options.
2. Phase 3 (US1): deletions apply from complete snapshots; the extractor writes them. Validate with `pytest -k us1`.
3. Phase 4 (US2): never ship US1 to Databricks without US2. US1 alone has no threshold, so a complete but wrong snapshot could remove many records. US1 + US2 is the smallest deployable increment.

### Incremental delivery

1. US1 + US2 → offline checks (T042) → deployable MVP.
2. US3 → audit trail.
3. US4 → logs and README; the README (T041) must be in place before the weekly schedule is set up.
4. T044 manual Databricks verification → only then report the feature as complete.

### Status reporting

Until T044 records `PASS` for V1–V8, the feature is "offline-verified, Databricks verification pending" (plan step 7, research R12).
