# Quickstart — validating F3 (detect records deleted in Odoo)

Phase 1 output for [plan.md](./plan.md). This guide shows how to prove the feature works. Contracts: [cli](./contracts/cli.md), [snapshot files](./contracts/snapshot-files.md), [log events](./contracts/log-events.md), [pipeline tables](./contracts/pipeline-tables.md). Formulas: [data-model.md](./data-model.md).

Everything in sections 1–3 runs offline: no Odoo, no Databricks, no credentials. Section 4 is the required manual Databricks verification, run by the operator after implementation, with recorded evidence.

## 1. Setup

```bash
python -m pip install -r requirements-test.txt   # now includes duckdb
python -m pip install -r requirements-lint.txt
```

## 2. Automated checks (what CI runs)

```bash
ruff check .
sqlfluff lint src
python -m pytest -q --durations=5 --cov
```

Expected outcome:
- All three commands pass.
- Coverage of `odoo/odoo_client.py` and `odoo/odoo_extract.py` stays at or above 80%.
- The new tests add less than 10 s.
- No test makes a network call.

New test files:

| File | Tests |
|---|---|
| `tests/odoo/test_reconcile.py` | extractor reconcile and approve modes against the fake Odoo and the fake uploader |
| `tests/pipeline/conftest.py` | DuckDB harness: loads `crm_pipeline.sql`, applies the translation table (research R12), creates fixture tables |
| `tests/pipeline/test_crm_deletes.py` | snapshot decision, silver, dimension, gold and audit behaviour on fixture data |

## 3. Scenario → test map

Each spec scenario has at least one automated test. Test names are indicative; `/speckit-tasks` fixes them.

### Extractor (`tests/odoo/test_reconcile.py`)

| Scenario | Setup | Expected |
|---|---|---|
| US4-1, SC-003 budget | fake Odoo with 700 leads (some archived) and 150 companies; `--reconcile --volume V`; fake clock adds 2 s per request | 2 files uploaded under `odoo_reconcile/snapshots/…`; exactly 4 requests (`search_count` and `search` per model); no `fields_get` or `search_read`; `snapshot_result` ids 700 and 150; `run_summary.duration_s < 30`; exit 0 |
| FR-002, US2-3 | archived records in both models | their ids are in the files; requests carry `context.active_test = false` and the F2 domain |
| US4-2, SC-007 | existing state file; reconcile with and without `--volume`, success and failure | state file bytes unchanged; state file never opened (also when missing) |
| US4-3 | `--reconcile` without `--volume` | local files only; `make_uploader` never called; `upload = skipped_no_volume` |
| US2-1 | `ID_PAGE = 2`; second `search` page fails until retries are exhausted | no final-named file and no temporary file left for `crm.lead`; nothing uploaded; `res.partner` not attempted; exit 1; `snapshot_result.status = failed` |
| FR-004 | `search_count` says 701 but 700 ids come back; duplicate ids | model fails with `SnapshotIncomplete`; nothing published |
| Never overwrite | final-named snapshot file already exists for the run's stamp | model fails; the existing file is unchanged; nothing uploaded; exit 1 |
| Edge: model completed earlier | `res.partner` fails after `crm.lead` was uploaded | the `crm.lead` file stays uploaded; exit 1 |
| FR-005 | successful run | every row carries the same metadata; the last row is `end`; ascending ids; empty scope gives one `end` row with counts 0 |
| FR-007 | 503 then 200 on `search`; 401 on `search_count` | one `odoo_retry` then success; auth failure is immediate, exit 1; API key never in logs |
| FR-009, SC-008 | any run | `run_start(mode=reconcile)`, one `snapshot_result` per attempted model, `run_summary` with `snapshots_published`; all lines valid JSON |
| FR-010 | existing F2 tests | still pass unchanged; no `mode` or `snapshots_published` in incremental `run_summary` |
| FR-016 helper | `--approve-snapshot crm_lead_ids_20261224T060000Z --volume V --reason x` with no `ODOO_API_KEY` | approval file uploaded to `odoo_reconcile/approvals/`; no Odoo request; exit 0 |
| CLI rules | `--reconcile --full`; approve without `--volume`; bad id; `--reason` alone | exit 2, no Odoo request, no upload |

### Pipeline (`tests/pipeline/test_crm_deletes.py`, DuckDB)

The fixture baseline is a handful of leads (open, won, archived-lost, one lead of type `lead`), companies, tags and stores.

| Scenario | Snapshot fixtures | Expected |
|---|---|---|
| US1-4, FR-022 | none | silver, dimension and gold row sets equal those of the pre-F3 SQL (kept as a golden copy in the test); `deleted_crm_records` empty |
| US1-3 | complete snapshot listing every id | nothing removed; status `applied` |
| US1-1, SC-001 | complete snapshot lacking opportunity 42 (latest write before `started_at − 10 min`) | 42 absent from `silver_crm_opportunities`, `gold_crm_opportunities` and its store's `gold_store_b2b_monthly` counts; every other row unchanged |
| US1-2, edge | snapshot lacking company 7, which an open opportunity references | 7 absent from `dim_crm_customer`; the opportunity stays, with null `industry` |
| US2-2, SC-004 | id count ≠ `expected_count`; no `end` row; inconsistent metadata | `incomplete_ignored`; nothing removed |
| US2-3, SC-002 | snapshot including an archived lost opportunity | it stays, with `status = lost` and `active = false` |
| US2-4, SC-005 | lead created or changed 5 min before `started_at`, absent from the snapshot | not removed |
| US2-5 | snapshot lacking 20% of leads | `held_back`, with a reason; nothing removed; the previous snapshot stays `applied` |
| US2-5, empty | complete snapshot with counts 0 | `held_back` (`empty snapshot`) |
| R7 sticky hold | two consecutive snapshots each lacking the same 20% | both `held_back`; nothing removed |
| US2-6, FR-016 | approval naming the held-back snapshot | it becomes `applied`; its removals happen; an approval naming another or unknown id changes nothing |
| Edge: 1 of N | snapshot lacking one record out of 700 fixture ids | applied (below the 10% threshold) |

#### Frozen threshold verdict (regressions for the round-1 plan review; research R7, R16, R17)

Each row is a sequence of pipeline runs in one test. After **every** run the test asserts the full status table, the silver and dimension row sets and `deleted_crm_records`. Every row also runs the views twice on the same inputs and asserts identical output (rerun stability).

| Scenario | Sequence | Expected |
|---|---|---|
| F-1: 72/700 then 725 (previous-snapshot basis) | S1 lists 700 leads, applied. S2 lists 628: drops 72 of S1's 700 (10.3%). Run. Then add 25 new leads to bronze (lakehouse 725), all written after S2 started, and run again. Then add 25 more written more than 10 min *before* S2 started (so they would count against the current lakehouse) and run again. | S2 `held_back` after every run; `threshold_count = 72`, `threshold_base = 700`, `threshold_basis = previous_snapshot` unchanged; nothing removed; S1 stays `applied`. |
| F-2: 72/700 then 725 (first-snapshot basis) | No earlier snapshot. Lakehouse holds 772 leads written more than 10 min before S1 started; S1 lists 700 of them (72 absent: 10.3% of 700). Run. Then add 25 leads written after S1 started (lakehouse 797) and run. Then add 25 leads written more than 10 min before S1 started that S1 lacks, as late arrivals, and run. | S1 `held_back` after every run; `threshold_base = 700` fixed; `threshold_count` 72, then 72, then 97 (only grows); nothing removed. |
| F-3: edits after a hold | S2 held as in F-1. Then add new bronze versions, written after S2 started, for 40 of the 72 records S2 lacks (they were wrongly missing and are edited in Odoo), and for 100 unrelated leads. Run. | S2 still `held_back` with the same threshold columns; `missing_count` for S2 drops by 40 (FR-014 protection, informational); nothing removed. Same sequence on the F-2 setup: S1 still `held_back`, `threshold_count` unchanged (`first_write` does not move). |
| F-4: late record versions | S2 held as in F-1. Then add, for 30 of the 72 records, an older version (earlier `write_date` than any present) as if a late-uploaded extract file. Run. | S2 unchanged (`previous_snapshot` basis ignores the lakehouse). On the F-2 setup: `threshold_count` does not drop. |
| F-5: late record versions push an applied first snapshot over (fail-safe) | S1 is the first snapshot, lacks 50 of 700 (7.1%), `applied`; 50 records removed and audited. Then add 30 leads that S1 lacks, written more than 10 min before S1 started, arriving late (not in the lakehouse before). Run. | S1 turns `held_back` with `threshold_count = 80`, `threshold_base = 700` and a `lakehouse_first` reason; the 50 records return to silver and their audit rows disappear; no record is removed; S1's row violates the warn-expectation predicate. Then an approval naming S1; run: S1 `applied`, the 80 records removed, the 50 earlier audit rows back with their original `detected_at`. Documented as plan interpretation I3. |
| F-6: late snapshot file | S1 applied, S2 `held_back` (drops 72 of 700). Then ingest S1b, complete, with `started_at` between S1 and S2, lacking 70 of the 72, whose `source_modified_at` is later than S2's. Run. | S1b `out_of_order_ignored`; S2 still `held_back` with `predecessor_snapshot_id = S1`; nothing removed. Control: the same S1b with an upload time *before* S2's is part of the ordered history: S1b drops 70 of 700 (10.0%, not over) and S2 drops 2 of 630, so both are judged on their own predecessors. The control asserts the ordering rule (R17) and shows why it is needed: without it, the late S1b would have released S2. |
| F-7: duplicate snapshot | S2 held; the same S2 rows ingested again from a second file name with a later upload time. Run. | identical status table; `uploaded_at` is the earliest. |
| F-8: settings change | S2 held at 10.3%. Add a settings row `effective_from` after S2 started with `max_removal_share = 0.20`. Run. Then S3, started after the new row, drops 15% of S2's ids. | S2 still `held_back` (judged with 0.10); S3 judged with 0.20 but still `held_back` by the sticky hold from S2. |
| F-9: explicit approval | From F-1: approval naming S2. Run. Then S3 drops 5% of S2's ids; run. Then S4 drops 12% of S3's ids; run. Then an approval naming S4; run. | After the first approval: S2 `applied`, its 72 records removed except those protected by FR-014, audit rows dated S2's `started_at`. S3 `applied`, S2 `superseded`. S4 `held_back` (approval of S2 does not disable the safeguard). After S4's approval: S4 `applied`. Approvals naming S1 (never held), an unknown id, an incomplete snapshot or an out-of-order snapshot change nothing. |
| F-10: approval of a later snapshot bypasses an earlier hold | S2 held, S3 held by the sticky hold. Approval naming S3. Run. | S3 `applied`; S2 `bypassed`; no audit row is created or dated by S2; the warn-expectation predicate is no longer violated. |

#### Audit stability (FR-019 to FR-021, US3)

| Scenario | Sequence | Expected |
|---|---|---|
| A-1 | Lead 42 removed by S1 (`detected_at = S1.started_at`). Then in turn: rerun; add 25 new leads; edit 100 other leads; S2 also lacks 42 (applied); S3 lacks 42 and is `held_back`; S3 approved; S4 lacks 42 and is ingested twice; an out-of-order S2b lacking 42 arrives. Run after each step. | After every run: exactly one row for 42; `detected_at`, `detection_date` and `detected_by_snapshot_id` equal S1's; `is_deleted = true`. |
| A-2 | Lead 43 is missing only from a `held_back` snapshot, then from a `bypassed` one. | no audit row for 43 and 43 stays in silver. |
| A-3 | Lead 42 removed by S1; S2 lists 42 again (restored); S3 lacks 42 again. | after S2: `is_deleted = false`, `restored_by_snapshot_id = S2`; after S3: one row, `detected_at = S3.started_at` (new streak), `restored_*` null. |
| A-4 | Lead 42 removed by S1; S2, which lists 42, is `held_back` because of other drops. | 42 returns to silver, because a later complete snapshot lists it (data-model §5.1) whatever that snapshot's status; the audit row shows `is_deleted = false` and `restored_by_snapshot_id = S2`. |
| US3-1, FR-019 | lead 42 and company 7 removed | one audit row each, with model, id, name, revenue and status (lead only), `detection_date = started_at` date, `detected_by_snapshot_id`, `removal_reason` (`deleted` / `deleted_or_left_scope`) |
| US3-2, FR-020 | a second, later snapshot also lacking 42 | still one row; `detected_at` unchanged |
| US3-3, FR-021 | a later complete snapshot lists 42 again | 42 back in silver with its latest version; audit row `is_deleted = false`, `restored_at` set |
| Edge: duplicate upload | same snapshot rows ingested twice from two file names | identical result to one ingestion |
| FR-023 | any | bronze fixture tables unchanged after all views are queried |

## 4. Manual Databricks verification (required task; live systems; not part of CI)

This is a required task in tasks.md (research R12), run by the operator after the offline checks pass. Development and CI never run it. Record the evidence in `specs/003-detect-odoo-deletes/verification/databricks-run.md`, one section per check, with:

- date and time (UTC), operator, git commit hash of the code deployed;
- pipeline id and pipeline update id, and the snapshot ids used;
- the exact commands and SQL run, and their output (copied text, not a summary);
- event-log rows for the `snapshot_not_held_back` expectation (`SELECT … FROM event_log(...) WHERE …`);
- the result: `PASS` or `FAIL`, with the reason for any failure.

Until every check below is recorded as `PASS`, the feature's status is "offline-verified, Databricks verification pending", and the implementation report says so. A failure is fixed and the check rerun; the failing record is kept.

| # | Check | Pass condition | Evidence |
|---|---|---|---|
| V1 | First pipeline update with the new SQL, on a volume with empty `odoo_reconcile/snapshots/` and `approvals/` folders (R14) | update succeeds; `bronze_odoo_ids` and `bronze_odoo_snapshot_approvals` exist and are empty; silver, dimension and gold row counts equal those before the change; `crm_reconcile_snapshot_status` is empty | update id; row counts before and after |
| V2 | Lakeflow-only syntax on serverless | temporary views resolve; the warn expectation is listed on `crm_reconcile_snapshot_status`; `source_modified_at` is populated from `_metadata.file_modification_time`; the settings join and interval arithmetic work | pipeline graph screenshot or event-log rows; one row of `bronze_odoo_ids` |
| V3 | SC-003 timing against the local Docker Odoo seeded per README steps 5–7: `python odoo/odoo_extract.py --reconcile --out ./extract` | two `snapshot_result` lines with `ids` 700 and 151 (the 150 seeded companies plus the company Odoo creates with the database; the README's res.partner count is 151); `run_summary.duration_s < 30` | the three log lines |
| V4 | SC-001 end to end: delete one opportunity in Odoo, run `--reconcile --volume /Volumes/workspace/retail_demo/raw`, refresh the pipeline | the new snapshot is `applied`; the opportunity is absent from `gold_crm_opportunities`; one `deleted_crm_records` row with that day's detection date and `is_deleted = true` | snapshot ids; query outputs |
| V5 | Held-back path, in the demo workspace after V4: upload by hand a complete snapshot, with a later `started_at` than V4's, lacking more than 10% of the ids V4's snapshot listed | `held_back` with a `previous_snapshot` reason; warning count on `crm_reconcile_snapshot_status` in the pipeline UI and event log; nothing removed | status row; event-log row; silver count |
| V6 | Frozen verdict on Databricks: after V5, run one daily extract that adds records, then refresh twice, once as a full refresh of the CRM tables | the V5 snapshot stays `held_back` with identical `threshold_count`, `threshold_base` and `threshold_share` after both refreshes | status rows before and after |
| V7 | Approval: `--approve-snapshot <V5 id> --volume …`, then refresh | the snapshot becomes `applied`; its removals appear in `deleted_crm_records`; after a second refresh the detection dates are unchanged | approval file path; status row; audit rows from both refreshes |
| V8 | Restore after the deliberate V7 approval: run a real `--reconcile --volume …` and refresh (no file is deleted or overwritten) | the new snapshot is `applied`; the records V7 removed are back in silver and the dimension; their audit rows show `is_deleted = false` and `restored_by_snapshot_id` = the new snapshot; CRM counts match Odoo | status rows; audit rows; final row counts |
