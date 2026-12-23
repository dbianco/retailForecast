---

description: "Task list for F17: Unity Catalog lineage walkthrough"
---

# Tasks: Unity Catalog Lineage Walkthrough (F17)

**Input**: Design documents in `specs/018-uc-lineage-walkthrough/`: spec.md, plan.md, research.md (R1 to R8),
data-model.md, contracts/, gates.md, quickstart.md, reviews/

**Tests**: Included (spec FR-016, plan Design 6). In each story, write the tests first and see them fail.

**Layout**: follows the F15 and F16 `tasks.md`. `.specify/` does not exist: do not create it; no constitution check.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/018-uc-lineage-walkthrough`.

Rules for every task:

- Code, comments, documents and test names in English. Python stays 3.9 compatible.
- Tests need no network, workspace or Spark: DuckDB and file reads only (`requirements-test.txt`, no new dependency).
- No command, script or example uses the `DEFAULT` Databricks profile.
- Nothing in the platform is created, changed or granted: no existing `.sql` file, `databricks.yml`, bundle, grant or
  schema file (`.avsc`, `.schema.json`) is edited. Grant statements appear only as text for an administrator.
- Both access modes (F7b) work with the same files. No text claims regional access control on Free Edition or in `open`
  mode (FR-014).
- No text says that dashboards, Genie spaces or models appear in lineage, or that Kafka can never be recorded: they are
  "not guaranteed" and "not recorded automatically".
- No image is drawn, edited, generated or borrowed. An image file is added only when taken from a real workspace.
- A workspace step that was not run is `NOT RUN` in `FEATURE/gates.md` (section "Unverified items"), and its task is
  ticked `[X] NOT RUN` with a pointer to that line (FR-017). Ticking it never means it passed.
- Do not commit unless the owner asks.

## Plan review warnings

The numbers below are those of the first plan review, which was redone later. Where a design document was wrong, it was corrected when this list was written.

| # | Warning | How it is settled | Tasks |
| --- | --- | --- | --- |
| W1 | `dim_product_catalog`, `dim_product_embedding` and `dim_product_catalog_index` are not in the SQL files the drift test reads | The test lists their parents by hand and checks that the builder notebook still names them (plan.md Design 6 corrected) | T006 |
| W2 | The drift check scans only `src/` and only for unclassified files | Scan widened to `apps/`, `scripts/`, `observability/`, `stream/`, `serving/`, `odoo/`, `adapters/`, and the graph read from every `src/**/*.sql`; the remaining limit is stated in plan.md Design 6 and in the test (FR-016 now states that limit) | T006 |
| W3 | "open mode, so (a) is empty" was unconditional | The condition is the missing retail groups, not the mode: no `retail-hq`, no view; missing region groups, no `v_sales_stream_status` (spec Edge Cases, contracts/documents.md, contracts/queries.md, gates.md L9 corrected) | T005, T009, T014 |
| W4 | Self-steps were dropped only in query (b) | Dropped in (a), (c) and the smoke test too (contracts/queries.md, contracts/smoke-test.md corrected; tried in DuckDB 1.4.5 on made-up rows) | T002 to T005 |
| W5 | The derived rows of (c) do not say which object they come from | The text says that the two names read forward from `gold_daily_sales` come from the definitions; only reader rows can be picked by `reads` (contracts/queries.md corrected) | T005, T011 |

## Tasks review findings

| # | Finding | How it is settled | Tasks |
| --- | --- | --- | --- |
| B1 | `bronze_sales_stream` is created only by Python, so the drift test's stream closure is empty | Added to the known objects by hand, with an assertion that `retail_stream_pipeline.py` still names it (plan.md Design 6, research R8) | T006 |
| W6 | No static check of the three notebook queries against FR-003 and FR-008 | Added to the query tests | T004 |

---

## Phase 1: Setup and foundational

None. No dependency, project file or shared code is needed; each story creates its own files.

---

## Phase 2: User Story 1 - Know whether the platform records lineage here (P1)

**Goal**: one query says whether lineage of `gold_daily_sales` can be read on this workspace, or records that it was not
run.

**Independent test**: read `FEATURE/gates.md`: L1 has a result or `NOT RUN`.

- [X] T001 [US1] NOT RUN (gates L1: `FEATURE/gates.md`, "Unverified items") **First task, before any code (docs/plan.md).** Free Edition entitlement smoke test, gate L1 in
  `FEATURE/gates.md`. If the owner names a workspace (never `DEFAULT`) where `retail_daily` has run once, run the query of
  `FEATURE/contracts/smoke-test.md` in its SQL editor and record the outcome as that contract's table says (date, rows
  with direction and edge type, and separately whether a dashboard shows). Pass: at least one upstream and one downstream
  edge; if `system.access` is unavailable, only a real Catalog Explorer screenshot of both edges, saved under
  `docs/lineage/`, passes, and the recipe (US3) is the committed path. Without a workspace, keep L1 `NOT RUN` and tick
  `[X] NOT RUN` with a pointer to "Unverified items". NOT RUN does not stop T002 onwards.
- [X] T002 [US1] Tests first: `tests/lineage/test_lineage_documents.py`. Read the `sql` block of `docs/lineage/README.md`
  and check that it names only the columns of research R1; run it in DuckDB on made-up rows (table name replaced): one
  upstream and one downstream row, a self-step on `gold_daily_sales` not returned, a reader with no target kept. Check
  that the permission statements of research R6 are present and that no file of this feature passes `DEFAULT` as a
  profile.
- [X] T003 [US1] Create `docs/lineage/README.md` with its first part per `FEATURE/contracts/documents.md`: the permission
  and who grants it, the warning that it exposes the lineage of the whole metastore, the grant statements as text for an
  administrator, and the smoke test query and outcome rule of `FEATURE/contracts/smoke-test.md`. T002 passes.

**Checkpoint**: the smoke test is recorded and can be repeated by a walker.

---

## Phase 3: User Story 2 - Trace the chain with three ready-made queries (P1)

**Goal**: one notebook with the queries (a), (b) and (c) and the text beside each.

**Independent test**: `pytest tests/lineage/test_lineage_queries.py tests/lineage/test_lineage_expected.py`.

- [X] T004 [US2] Tests first: `tests/lineage/test_lineage_queries.py`. Load the three statements of
  `src/10_lineage_walkthrough.sql` with `sql_harness.split_notebook_statements`, replace
  `system.access.table_lineage` with a test table and `array(` with `list_value(` (research R8), and run them in DuckDB
  on made-up rows with the columns of `data-model.md`. Cases: empty table gives no rows; depth of 3; shortcut edge
  through a view gives the smaller distance; a cycle ends and repeats nothing; a self-step is in no result and does not
  move `last_seen`; many runs give one row per step with the latest time; two writers and a null writer
  (`unrecorded`) in (b), where `source_kind` is never the writer; a file step shows its path; a reader with no target
  name and kind is listed by (c) once per object read; a write to a path is not a reader; the same name in another schema
  is not mixed in. Static checks on the same three statements (FR-003, FR-008): the test table has exactly the eight
  columns of research R1 and no statement names another column of the system table (`target_path`, `entity_run_id`,
  `entity_metadata`, `event_date`, `direct_access`); each starts with `WITH`, reads no table but
  `system.access.table_lineage`, and holds no write, DDL, grant or `USE` keyword; the notebook uses no widget.
- [X] T005 [US2] Create `src/10_lineage_walkthrough.sql` (`-- Databricks notebook source`, `-- COMMAND ----------`,
  markdown in `-- MAGIC` cells): the three queries exactly as in `FEATURE/contracts/queries.md`, one per cell, with the
  text of its section "Text beside the queries" before and after each (FR-002, FR-009, FR-013, FR-014), and the
  expected lists of spec "Expected traces". No widget, `USE`, write or grant; no `;` or `--` inside a string literal.
  Do not add it to `databricks.yml`. T004 passes; `sqlfluff lint src` passes.
- [X] T006 [US2] Create `tests/lineage/test_lineage_expected.py` (FR-016; review W1 and W2).
  (1) Graph: from every `CREATE` of a table or view in `src/**/*.sql`, take as parents the known object names after
  `FROM` or `JOIN` (also inside `STREAM(...)`; strip `--` comments first), and for the metric view its `source:` line; an object created in two
  files keeps the union of parents. Add `bronze_sales_stream` to the known names by hand (no parent: it reads the
  topic) and assert that `src/pipeline/retail_stream_pipeline.py` still names it. Add by hand `dim_product_catalog` (from `dim_product`), `dim_product_embedding` and
  `dim_product_catalog_index` (from `dim_product_catalog`), and assert that `src/07_catalog_vector_index.py` still names
  all three.
  (2) Lists: parse the backticked names of the table "Expected lists" in `FEATURE/data-model.md` (skip names ending in
  `*`); for each start, the closure equals recorded-expected plus possible and holds no expected-absent name.
  (3) Consumers: every `.py`, `.sql`, `.json`, `.yml` or `.yaml` file under `src/`, `apps/`, `scripts/`,
  `observability/`, `stream/`, `serving/`, `odoo/` and `adapters/` that names `bronze_sales_stream`, `gold_daily_sales`, `dim_product` or a
  name of a closure (whole word) is in one of three lists in the test: builds (both pipeline `.sql` files,
  `retail_stream_pipeline.py`, `01c`, `02`, `05_stock_cover.sql`, `07_catalog_vector_index.py`), Python writer or local
  copy (`01b`, `04`, `08_build_feature_table.py`, `stream_ingest_lib.py`), only reads (the rest, found by running the
  scan). A stale entry also fails. Show with a made-up file name and content passed to the scan function that an unlisted
  consumer is reported. The module docstring states the limit of plan.md Design 6.

**Checkpoint**: the walkthrough works offline.

---

## Phase 4: User Story 4 - Know where lineage stops (P1)

**Goal**: the README and a contract document name the manual step topic → `bronze_sales_stream`.

**Independent test**: read README "Reading lineage" and answer the three questions of SC-005.

- [X] T007 [US4] Tests first, in `tests/lineage/test_lineage_documents.py`: `contracts/events/retail.sales.line.v1.md`
  names the topic, `workspace.retail_demo.bronze_sales_stream`,
  `src/stream_lag_lib.py`, `observability/local/exporters/lag_exporter.py`, `src/pipeline/retail_stream_pipeline.py`, both schema
  files and the four views, and says the step is maintained by hand; README has the section "Reading lineage" with the
  subsection "What lineage covers and doesn't"; every relative link of the section and of the two documents resolves.
- [X] T008 [P] [US4] Create `contracts/events/retail.sales.line.v1.md` with the four sections of
  `FEATURE/contracts/documents.md` (FR-012). The schema files do not change.
- [X] T009 [P] [US4] Add the section "Reading lineage" to `README.md`, the five items of
  `FEATURE/contracts/documents.md` (FR-011, FR-013, FR-014): how to run, what lineage covers and does not with the
  expected-absent list, the Kafka boundary with a link to the contract document and that the stream does not feed
  `gold_daily_sales`, streaming step against batch extract step, and access modes (as contracts item 5: `01c` is expected
  to create no view without `retail-hq`, and not all four without all seven groups, in either mode). T007 passes.

**Checkpoint**: no reader concludes that lineage covers the broker.

---

## Phase 5: User Story 3 - Finish the exercise without querying the lineage record (P2)

**Goal**: a Catalog Explorer recipe that answers the same three questions.

**Independent test**: follow only `docs/lineage/README.md`; in a workspace this is gate L7.

- [X] T010 [US3] Tests first, in `tests/lineage/test_lineage_documents.py`: the recipe has one numbered section for each
  of (a), (b) and (c), links to `../../contracts/events/retail.sales.line.v1.md`, mentions `masked` objects, references
  no image file that does not exist, and each pending screenshot is one line "Screenshot pending: ... (NOT RUN,
  gates.md)".
- [X] T011 [US3] Add the recipe to `docs/lineage/README.md` per `FEATURE/contracts/documents.md` and research R7
  (FR-010): for each question the object to open, **See Lineage Graph**, direction, how far to expand and what to
  expect; (b) names the writer in the edge's details; (c) includes reading forward from `gold_daily_sales`
  (`gold_store_b2b_monthly` and `sales_metrics` from the definitions, a dashboard only if recorded); who sees hidden
  objects (`bronze_sales` and `silver_sales` are granted to no reader group); the Kafka link; one pending-screenshot line
  per missing image, no placeholder file. T010 passes.
- [X] T012 [US3] NOT RUN (gates L7: `FEATURE/gates.md`, "Unverified items") Gate L7: in a named workspace, follow the recipe, add the real screenshots under `docs/lineage/` and
  replace their pending lines. Without a workspace: keep the pending lines and L7 `NOT RUN`; tick `[X] NOT RUN` with the
  pointer.

---

## Phase 6: Polish and cross-cutting

- [X] T013 NOT RUN (gates L2 to L6, L8: `FEATURE/gates.md`, "Unverified items") Gates L2 to L6 and L8: run `src/10_lineage_walkthrough.sql` on a SQL warehouse as in `FEATURE/quickstart.md`
  B, compare with `data-model.md`, record each in `FEATURE/gates.md` (SC-002 to SC-004; L8 needs a person who did not
  build the demo). Correct any expected list or text that the run contradicts. Without a workspace: tick `[X] NOT RUN`
  with the pointer.
- [X] T014 NOT RUN (gates L9: `FEATURE/gates.md`, "Unverified items") Gate L9: workspace stream plus `01c`, run query (a); on a workspace without `retail-hq` check that `01c`
  stops before creating a view. Record in `FEATURE/gates.md`. Without a workspace: tick `[X] NOT RUN` with the pointer.
- [X] T015 [P] Add one Architecture bullet for F17 to `CLAUDE.md` (notebook run by hand, recipe, contract document,
  drift test and its limit, nothing verified in a workspace, `FEATURE/gates.md`), and list the new files in `README.md`
  "Files and next steps" if that section lists files of this kind.
- [X] T016 Run `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`; check with `git status` that no
  existing `.sql` file, `databricks.yml` or schema file changed, and follow `FEATURE/quickstart.md` A. Every unrun gate is
  `NOT RUN` in `FEATURE/gates.md` (SC-006). Report failures as they are.

---

## Dependencies and order

- T001 first. Then US1 (T002, T003), US2 (T004 to T006), US4 (T007 to T009), US3 (T010 to T012), polish.
- US2 does not depend on US1's files. T006 comes after T005 (the notebook must be classified).
- US4: T009 links `docs/lineage/README.md`, so it needs T003. US3 needs T003 (same file) and T008 (link target).
- T002, T007 and T010 edit one test file: never in parallel.
- T012 needs T011. T013 and T014 need T005. T016 is last.

## Parallel opportunities

- After T007: T008 and T009 together.
- US2 (T004 to T006) can run beside US1 (T002, T003).
- T015 can run beside T013 and T014.

## Implementation strategy

**MVP**: T001 and User Story 2 (T004 to T006): the smoke test record and the three tested queries. User Story 1's
document (T002, T003) makes the test repeatable, User Story 4 adds the Kafka boundary, which the feature should not ship
without, and User Story 3 adds the fallback, which becomes the primary path if L1 fails.
