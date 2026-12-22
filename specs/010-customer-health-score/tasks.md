---
description: "Task list for F10: customer health score written back to Odoo"
---

# Tasks: Customer Health Score Written Back to Odoo

**Input**: design documents in `specs/010-customer-health-score/`: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/writeback-cli.md](./contracts/writeback-cli.md), [quickstart.md](./quickstart.md), [reviews/plan-review.md](./reviews/plan-review.md)

**Tests**: included (plan.md "Testing": both new scripts are tested, CI requires 80% coverage of `odoo/`). Write each story's tests first and see them fail.

**Rules for every task**: source, comments, logs and test names in English; Python 3.9-compatible; no key or token in the repository or in logs; paths are relative to the repository root; `databricks.yml` is not changed (research D6). Import `databricks.sdk` only inside the function that connects, so tests do not need it.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: different file from the other [P] tasks of the same group and no dependency on an unfinished task
- **[US1]–[US3]**: user story of spec.md

---

## Phase 1: Setup

**Purpose**: the test harness and fixtures the SQL tasks need. No new dependency and no new project structure.

- [X] T001 [P] In `tests/sql_harness.py` (`_translate_spark_functions`), translate Spark `array_except(a, b)`, with `a` and `b` plain column references, to a DuckDB `list_filter` that keeps the order of `a` and treats a NULL `b` as empty (DuckDB `list()` over no rows is NULL); add a focused test of this translation to `tests/test_sql_harness.py`
- [X] T002 [P] Create overlay fixtures in `tests/fixtures/sql/health/odoo/` (`crm_lead/`, `res_partner/`, `res_partner_category/`, `ids_crm_lead/`, `ids_res_partner/`; file names that do not collide with `tests/fixtures/sql/odoo/`; same record fields as there). Do not edit the shared fixtures, other tests assert their rows. Cover: the three `Health: <level>` categories; a company whose first `category_id` is a health tag followed by an industry tag; companies that reach 0 to 4 points; never won; open opportunities only; lost and archived deals; a period with no decided deal; 0% against 0%; closing dates exactly 89/90, 179/180/181 and 359/360 days before the reference date; an opportunity on an individual contact; a company with no opportunity; a deleted opportunity (absent from the latest snapshot); store tags for S04, S01, both, and none. Tests copy the shared fixtures, delete the copied `odoo/ids_*` folders (their snapshots would drop the new records), then copy this overlay

---

## Phase 2: Foundational (blocks the write-back)

**Purpose**: research D5. Without it a health tag changes a company's industry, so it MUST be deployed before any health tag reaches Odoo (FR-013).

- [X] T003 Write `tests/test_customer_health_sql.py` with the industry cases, using `build_database` over the fixtures of T002: a health tag listed first leaves `industry` unchanged in `dim_crm_customer` and `gold_crm_opportunities`; a company with only a health tag has NULL industry; `dim_crm_industry` has no health name
- [X] T004 In `src/pipeline/crm_pipeline.sql`, apply data-model.md "Changes to existing tables" (`dim_crm_industry`, `dim_crm_customer.industry`). Collect the health tag ids in a one-row CTE from the latest version of each `res_partner_category` record, remove them with `array_except` into a column of the `latest` CTE, and keep `try_element_at(<column>, 1)` on that plain column (the harness translates only that form). The T003 tests and the existing SQL tests pass

**Checkpoint**: industry is the same with and without health tags.

---

## Phase 3: User Story 1 - A health score per business customer (Priority: P1) 🎯 MVP

**Goal**: `gold_customer_health` holds one explainable row per company with opportunities, filtered by region.

**Independent test**: refresh the data and recompute a few companies' figures and levels by hand with FR-004; a region user sees only companies with opportunities in that region.

### Tests

- [X] T005 [US1] Extend `tests/test_customer_health_sql.py` with hand-computed expectations for every column of data-model.md `gold_customer_health` over the T002 cases, including the window boundaries, one row per company, no row for an individual contact or a company without opportunities, deleted records not counted, and identical results when built twice (FR-006)
- [X] T006 [P] [US1] Update `tests/test_access_control_sql.py` (add `gold_customer_health` to `PIPELINE_TABLES`; expect the `retail_can_see_any_region` filter on `regions`; treat it like `dim_crm_customer` in the regional-only and regional-sum tests; raise the contract filter count from 12 to 13) and add it to `EXPECTED_TABLES` in `tests/test_sql_harness.py`

### Implementation

- [X] T007 [US1] Add the materialized view `gold_customer_health` to `src/pipeline/crm_pipeline.sql` (research D1–D4): `silver_crm_opportunities` with `type = 'opportunity'` inner-joined to `dim_crm_customer`, `WITH ROW FILTER ${catalog}.${schema}.retail_can_see_any_region ON (regions)`, all windows and limits in one `params` CTE (FR-005). Columns: data-model.md `gold_customer_health.customer_id`, `gold_customer_health.customer_name`, `gold_customer_health.won_value_90d`, `gold_customer_health.open_pipeline_value`, `gold_customer_health.win_rate_recent`, `gold_customer_health.win_rate_previous`, `gold_customer_health.win_rate_trend`, `gold_customer_health.days_since_last_won`, `gold_customer_health.points`, `gold_customer_health.health_level`, `gold_customer_health.as_of_date`, `gold_customer_health.regions`. Write every date difference as `DATEDIFF(CAST(x AS DATE), CAST(y AS DATE))` with plain column references, the only form the harness translates
- [X] T008 [P] [US1] Add `GRANT SELECT ON MATERIALIZED VIEW workspace.retail_demo.gold_customer_health TO \`account users\`;` to the filtered objects in `src/05c_apply_access.sql`
- [X] T009 [P] [US1] Add the `gold_customer_health` row (pipeline, any-region filter, pipeline SQL) to `specs/008-region-row-filters/contracts/access-matrix.md`; the tests parse this table
- [X] T010 [P] [US1] Add `gold_customer_health` to the table list of `genie/genie_space_setup.md`, noting that its amounts are monthly contract values, never added to retail revenue, and that `low` means at risk

**Checkpoint**: `ruff check . && sqlfluff lint src && pytest` pass; story 1 is usable on its own.

---

## Phase 4: User Story 2 - The salesperson sees the health level in Odoo (Priority: P1)

**Goal**: a run leaves every scored company with exactly one matching health tag and writes only differences.

**Independent test**: against a fake Odoo (later a duplicate database), each company's health tag equals the score table and a second run sends no `write`.

**Depends on**: Phase 2, and the columns of T007.

### Tests

- [X] T011 [P] [US2] Create `tests/odoo/test_writeback.py` with a fake table reader and a fake Odoo that really evaluates the `res.partner` domain and applies `write` commands (`FakeOdoo` in `tests/odoo/conftest.py` ignores those leaves, so keep this fake in the test file). Cover every row of data-model.md "Change plan"; other tags untouched; wrong or double tags corrected; duplicate tag names (research D10); health tag removed from an unscored company but not from an individual contact; archived companies; a scored company missing in Odoo is `skipped`; a second run sends no `write`; an interrupted run is completed by the next; a missing tag, an empty, failed, truncated or partial read, duplicate ids, an unknown level or a non-`retail-hq` identity stop the run with no `write` (exit 1)
- [X] T012 [P] [US2] Add tests in `tests/odoo/test_client_retry.py` for `OdooClient.write` (body has `ids` and `vals`, temporary errors are retried) and for `OdooAuthError.status` being 401 or 403

### Implementation

- [X] T013 [P] [US2] In `odoo/odoo_client.py` add `write(model, ids, vals)` through `call` with retry on (the tag commands are idempotent, research D7) and give `OdooAuthError` a `status` attribute (research D8); make its message valid for any API key variable; the extract's behaviour and tests stay unchanged
- [X] T014 [US2] Create `odoo/odoo_writeback.py` with the score reader (research D6): statement execution on a warehouse through the SDK, first `SELECT is_account_group_member('retail-hq')`, then `customer_id` and `health_level`; wait for a terminal state (a cold warehouse stays pending), fetch every chunk, and apply every completeness condition of D6. Validate `--catalog` and `--schema` as plain identifiers. Field rules: data-model.md `gold_customer_health.customer_id`, `gold_customer_health.health_level`
- [X] T015 [US2] In `odoo/odoo_writeback.py` add tag lookup and partner read: look up the three tags by name (data-model.md "Odoo records", `res.partner.category.name`; a missing one stops the run naming it, several use the lowest id, research D10); read partners, archived included, that are scored or are companies (`is_company = true`) carrying any health tag id (plan-review finding 1; FR-012)
- [X] T016 [US2] In `odoo/odoo_writeback.py` add the change plan (pure function, data-model.md "Change plan") and apply it with one `write` per differing company using `[3, id]` and `[4, id]` commands on health tag ids only (research D7; data-model.md `res.partner.category_id`)
- [X] T017 [US2] In `odoo/odoo_writeback.py` add `main`: `--warehouse-id` (or `DATABRICKS_WAREHOUSE_ID`), `--catalog`, `--schema`, `--db`, the order, events and exit codes of contracts/writeback-cli.md, logging through `jsonlog.setup_logging` and `emit` with logger `odoo.writeback`. Take the key only from `ODOO_WRITEBACK_API_KEY` (load `odoo/.env` first) and exit 2 when it is empty, before building `OdooClient`, which would otherwise fall back to `ODOO_API_KEY` (FR-018)

**Checkpoint**: the T011 tests pass. Do not run against a real Odoo yet (story 3 first).

---

## Phase 5: User Story 3 - The operator writes safely (Priority: P2)

**Goal**: preview, per-company failure handling, and a dedicated low-rights account.

**Independent test**: a dry run against a duplicate database changes nothing and lists what the live run then updates; the dedicated account is refused `crm.lead` writes and user management.

**Depends on**: T017 for the write-back options; `setup_writeback.py` depends only on Phase 1.

### Tests

- [X] T018 [P] [US3] Extend `tests/odoo/test_writeback.py`: a dry run sends no `write`, emits `would_update` for exactly the companies the following live run updates, and counts them as `updated`; a 403 or other error on one `write` marks that company `failed`, the others proceed, exit 1; a 401 during writes stops the run with exit 2; 401 or 403 on the reads exits 2; missing Odoo or Databricks credentials exit 2 without any `write`; `ODOO_API_KEY` alone is not accepted; the key never appears in the output
- [X] T019 [P] [US3] Create `tests/odoo/test_setup_writeback.py` with a fake session: creates three tags, one group and two access rows when absent; a second run creates nothing; creates no user and no key; exit codes 0, 1, 2

### Implementation

- [X] T020 [US3] In `odoo/odoo_writeback.py` add `--dry-run` and the failure handling of research D8 and contracts/writeback-cli.md (`failed` events with `customer_id`, `status`, `error`; `run_aborted` with `reason`; exit 2 for rejected or missing Odoo or Databricks credentials)
- [X] T021 [P] [US3] Create `odoo/setup_writeback.py` (contracts/writeback-cli.md, research D9) using the admin `ODOO_API_KEY` and `--db`: create only when absent the three tags (data-model.md `res.partner.category.name`), the group `Health write-back` and its `ir.model.access` rows (`res.partner`: read, write; `res.partner.category`: read; no create, no unlink)
- [X] T022 [P] [US3] Add `ODOO_WRITEBACK_API_KEY` and `DATABRICKS_WAREHOUSE_ID`, with one comment line each, to `odoo/.env.example`

**Checkpoint**: `pytest --cov --cov-fail-under=80` passes.

---

## Phase 6: Polish and live gates

- [X] T023 [P] Add an F10 section to `README.md` (FR-020): the score rule of FR-004 including the 0% against 0% case; D4 (region users see company totals); the dedicated account, an internal user with only `Health write-back`, and what it can still do (research D9); duplicating the database for tests with `docker compose` commands for both the database and its filestore, since `--no-database-list` hides the manager page (plan-review finding 5); how to run, dry-run and schedule, with a cron line that runs after the extract and the pipeline refresh; the fact that there is no job task; the new table and files in the data model and file lists
- [X] T024 [P] Update `CLAUDE.md`: one architecture bullet for the score and write-back, and the two new commands
- [X] T025 [P] Fix the live steps of `specs/010-customer-health-score/quickstart.md` (plan-review finding 4): deploy the industry change before any write; move the "extract and pipeline leave industries unchanged" check after the first write to the real database; before that write, run `odoo/setup_writeback.py` there and create the write-back user and its key; link the duplication commands of T023
- [X] T026 Run `ruff check .`, `sqlfluff lint src` and `pytest --cov --cov-fail-under=80` from the repository root and fix what fails (depends on all earlier code tasks)
- [X] T027 (NOT RUN: no live Databricks workspace or Odoo in the implement environment; deferred to the first F10 real-env dry-run after merge, same pattern as F3 T030, F4 T026, F6 T021, F7 T001-T007, F8 T011/T013/T025 and F9 T001-T009; ticked by coordinator decision, see gates.md) Operator, live: gates G1–G6 of research.md through `specs/010-customer-health-score/quickstart.md` "Live", first on a duplicate database. It needs an Odoo instance, a Databricks workspace and a profile chosen by the user; an agent without them leaves this task unticked and records what was not run in `specs/010-customer-health-score/gates.md`. No write to the real database before G1–G6 pass

---

## Dependencies and execution order

```text
Phase 1 (T001, T002) → Phase 2 (T003 → T004) → US1 (T005–T010) → US2 (T011–T017) → US3 (T018–T022) → Phase 6
```

- US1 is independent of the other stories.
- US2 code can be written against the fake reader once Phase 2 is done; a real run needs T007 deployed.
- US2 and US3 ship together: spec.md says the write-back is not switched on without story 3.
- Same-file sequences, never in parallel: `crm_pipeline.sql` (T004 → T007), `odoo_writeback.py` (T014 → T015 → T016 → T017 → T020), `test_customer_health_sql.py` (T003 → T005).
- T006 edits `tests/test_sql_harness.py`, as T001 does, so it follows T001.

## Parallel opportunities

- Setup: T001 and T002.
- US1: T005 with T006; then T008, T009 and T010 beside T007.
- US2: T011 with T012; T013 before T017.
- US3: T018 with T019; T021 and T022 beside T020.
- Polish: T023, T024; T025 after T023.

## Implementation strategy

1. **MVP**: Phases 1–3. The sales team can check the rule and the scores before anything is written to Odoo.
2. **Write-back**: Phases 4 and 5 together, tested only against fakes.
3. **Go live**: Phase 6, with the industry fix deployed first and the gates passed on a duplicate database.
