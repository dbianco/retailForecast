---

description: "Task list for F15: Ask the Catalog (semantic product search)"
---

# Tasks: Ask the Catalog (F15)

**Input**: Design documents in `specs/015-vector-search-catalog/`: spec.md, plan.md, research.md (R1 to R8),
data-model.md, contracts/, quickstart.md, reviews/plan-review.md

**Tests**: Included (plan "Testing"). In each phase, write the tests first and see them fail.

**Layout**: follows the F14 `tasks.md`. `.specify/` has no scripts or templates; do not reinitialise it.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/015-vector-search-catalog`.

Rules for every task:

- Code, comments, messages and test names in English (Spanish only in sample queries and product names). Python stays 3.9
  compatible.
- CI tests need no workspace, Spark, Vector Search client or `databricks-sdk`: libraries take clients as arguments, and
  notebooks, scripts and backends import those packages only where they are used.
- No command, script or example uses the `DEFAULT` Databricks profile.
- A workspace step that was not run is listed in the "Unverified items" section of `FEATURE/gates.md` as `NOT RUN`, and
  its task is ticked `[X] NOT RUN` with a pointer to that line (FR-017). Ticking it never means it passed.
- Verify `databricks-vectorsearch` and `ai_query` calls against current Databricks documentation before writing them;
  none has been tried here.
- Do not commit unless the owner asks.

## Decisions taken here (plan review warnings)

| # | Point | Decision | Tasks |
| --- | --- | --- | --- |
| D1 | Fallback vectors live in a table, not a column (plan Deviation) | One task amends spec FR-013, User Story 3, the plan's "Open items" and `quickstart.md` to say "table `dim_product_embedding` beside the product dimension", before any code | T003 |
| D2 | A task with no dependents still fails the `retail_daily` run | No job task `catalog_index` and no change to `databricks.yml`; the notebook is run by hand. `deployment.md` and the plan structure are amended to say so | T003, T020, T024 |
| D3 | Who creates `dim_product_catalog` | The notebook creates it (`CREATE TABLE IF NOT EXISTS` with change data feed, then `INSERT OVERWRITE`). `07_catalog_documents.sql` holds only the marked SELECT. The notebook reads that file, cuts the text between `-- text rule begin` and `-- text rule end` with `extract_text_rule` from `catalog_search_lib`, and runs it as the `INSERT` source. It never runs the whole file | T005, T006, T015 |
| D4 | Form of the mode switch | A notebook widget `mode` (`index` or `fallback`, default `index`); no command-line flag anywhere | T003, T015 |
| D5 | `databricks-vectorsearch` has no pinned version when the smoke test is NOT RUN | Rule: pin it to the client version recorded by T001's run in `gates.md`; if V1 is NOT RUN, `requirements.txt` carries the line unpinned with the comment `# unpinned: smoke test NOT RUN (gates.md U1)`, the import is lazy so CI and offline use never need it, and `gates.md` lists the unpinned requirement as an Unverified item. A pinned line without a recorded run is not allowed | T001, T014, T022 |
| D6 | The offline `LocalBackend` is not in the spec | The spec Assumptions get a bullet saying the app has an offline demo mode that is labelled as such and never answers a gate, so the offline banner has a requirement behind it | T003, T013 |

---

## Phase 1: User Story 1 - Know whether the platform can do it (P1)

**Goal**: one run says whether the managed index works on Free Edition, or records that it was not run.

**Independent test**: read `FEATURE/gates.md`: every gate V1 to V5 has a result or `NOT RUN`.

- [X] T001 [US1] **First task.** Create `scripts/f15_smoke_test.py`, a serverless notebook (`# Databricks notebook
  source`) with widgets for catalog, schema and Vector Search endpoint name. It checks gates V1 to V5 of `FEATURE/research.md`
  R8 using only objects prefixed `_smoke_f15` (the one exception is the scratch endpoint, `smoke-f15`: endpoint names may not start with an underscore): V1 scratch endpoint provisions; V2 two scratch documents indexed and the
  expected top result; V3 repeat query under 1 s; V4 scratch source with a row filter, queried as a non-admin user; V5 the
  embedding endpoint answers `ai_query`. Each gate prints `PASS` or `FAIL` with the error; cleanup runs in a `finally` and
  removes every scratch object. Print the `databricks-vectorsearch` version in use (D5) and the embedding model name.
  Add the file to `per-file-ignores` in `pyproject.toml` (E402, E501). Update `FEATURE/gates.md` (it exists; its U1 line
  says the script was not yet written).
- [X] T002 NOT RUN (gates.md U1) [US1] Ask the user for a profile (never `DEFAULT`), the Vector Search endpoint name and a non-admin test user.
  If given, run the notebook and record each gate (command, output, verdict, date), the client version and the embedding
  model in `FEATURE/gates.md`. Otherwise record V1 to V5 as `NOT RUN` (U1). **A `FAIL` on V1 or V2 stops the
  primary-path tasks (T015, T016, T024) until the user chooses a scope**; `NOT RUN` does not stop local work (FR-001).

## Phase 2: Foundational (blocks US2, US3, US4)

**Purpose**: spec and contract amendments, the text rule and the shared library.

- [X] T003 [P] Amend the spec and contracts before any code (plan review warnings; D1, D2, D4, D6). In `FEATURE/spec.md`:
  FR-013 and User Story 3 say the vectors are stored in a table `dim_product_embedding` beside the product dimension,
  not as a column on it (the dimension is a pipeline materialized view); the Key Entity "Product vector" follows; the
  Assumptions get the D6 bullet about the offline demo mode. In `FEATURE/quickstart.md` keep `mode=index` and
  `mode=fallback` as notebook widget values, say the fallback vectors are in `dim_product_embedding`, and say the
  notebook is run by hand. In `FEATURE/research.md` R4 replace `--mode fallback` with the widget `mode=fallback`. In
  `FEATURE/contracts/deployment.md` replace the optional `catalog_index` task with: "No job task; the notebook is run by
  hand, so `retail_daily` is unchanged (decision D2)". In `FEATURE/plan.md` remove the `databricks.yml` line from Project
  Structure and the first two "Open items". Do not edit the F15 entry in `docs/plan.md` here (T023).
- [X] T004 [P] In `pyproject.toml` add `apps/catalog_search` to the pytest `pythonpath` and the coverage sources, as
  `apps/forecast_review` is (`app.py` excluded); update `.github/workflows/ci.yml` only if it names the coverage globs.
- [X] T005 [P] [US2] Tests first: `tests/catalog_search/test_catalog_text.py`, running the marked SELECT of
  `src/07_catalog_documents.sql` in DuckDB through `tests/sql_harness.py`. Cases: name plus category; null description;
  empty description; whitespace-only description; extra spaces inside fields; no leading or trailing space; `search_text`
  never null. Add a case for `extract_text_rule` (D3): text before the begin marker and after the end marker is dropped,
  and a missing marker raises.
- [X] T006 [US2] Create `src/07_catalog_documents.sql`: a header comment, then the one SELECT between `-- text rule
  begin` and `-- text rule end` building `product_id`, `product_name`, `category`, `description` (`CAST(NULL AS STRING)`
  until the dimension has one) and `search_text` as `TRIM(CONCAT_WS(' ', name, category, NULLIF(TRIM(description), '')))`
  (plan Design 1). No `CREATE` or `INSERT` in the file (D3). T005 passes.
- [X] T007 [P] [US2] Tests first: `tests/catalog_search/test_catalog_lib.py`: `build_text` equals the DuckDB result of T006
  on the same rows (R2); the hashing embedder is deterministic, unit length and accent-insensitive; cosine order; top 10;
  fewer than 10 rows returns what exists; products with a null embedding are skipped and counted; `matched_fields`
  lower-cases and folds accents; `extract_text_rule` per T005.
- [X] T008 [US2] Create `src/catalog_search_lib.py` (numpy only; no pyspark, no network): `build_text`, `extract_text_rule`,
  the hashing embedder of R5 (512 buckets), `rank`, `matched_fields`. T007 passes.

## Phase 3: User Story 2 - Search the catalog in plain language (P1) - MVP

**Goal**: a local app shows the top 10 with a "why?" expander, over the offline backend now and the workspace backends
once they exist.

**Independent test**: `pytest tests/catalog_search`, then the offline quickstart.

### Tests (write first)

- [X] T009 [P] [US2] `tests/catalog_search/test_search_service.py` with fake backends: empty and whitespace query asks for
  text and calls no backend; a query over the length cap is rejected with a message; at most 10 results sorted by
  descending score; scores to 3 decimals; the skipped count is passed through; an unreachable service or expired token
  gives a message and no results, and an earlier result is not shown as current; an index in `provisioning`, `syncing` or
  `failed` shows its message and no ranking (data-model "State"); queries are not written to any log (FR-019).
- [X] T010 [P] [US2] `tests/catalog_search/test_backends.py`: `LocalBackend` over `data/products/products.csv` ranks and
  reports itself as "offline demo (word overlap, not semantic)"; `VectorBackend` over fake rows from
  `dim_product_embedding` skips null embeddings; `IndexBackend` over a fake client maps rows and states; none of them
  imports `databricks` at module load.

### Implementation

- [X] T011 [US2] Create `apps/catalog_search/search_service.py`: the rules of T009 and the `SearchResult` shape of
  `FEATURE/data-model.md`, per `FEATURE/contracts/search-api.md`.
- [X] T012 [US2] Create `apps/catalog_search/backends.py`: `LocalBackend` (offline, default), `VectorBackend` (reads
  `dim_product_embedding` with the signed-in user's token through the SQL connector, ranks with `catalog_search_lib.rank`)
  and `IndexBackend` (Vector Search client, imported inside the method; passes the user's token). T010 passes.
- [X] T013 [US2] Create `apps/catalog_search/app.py` (excluded from coverage like F9's): search box, grid with product,
  category and score, the FR-011 note next to the box, the "why?" expander of FR-010, the mode banner. Clicking search
  sends the text on screen through a callback (as F9's `app.py` does). Queries live in session state only (FR-019).
- [X] T014 [P] [US2] Create `apps/catalog_search/requirements.txt` (`streamlit==1.69.0`, `databricks-sql-connector==4.11.0`,
  `databricks-sdk==0.179.0`, `numpy`) and `.env.example` in the F9 style: `CATALOG_SEARCH_MODE=offline|index|fallback`
  (default `offline`), host, warehouse id, profile name (never `DEFAULT`). `databricks-vectorsearch` follows rule D5: pinned
  to the version recorded in `gates.md` by T002, else unpinned with the NOT RUN comment.

**Checkpoint**: the app runs and passes its tests with no workspace.

## Phase 4: User Story 3 - Embedding-only fallback and the notebook (P2)

**Goal**: one notebook builds either the index or the fallback vectors from the same documents.

**Independent test**: DuckDB and unit tests for the pure parts; in a workspace, quickstart section B.

- [X] T015 [US3] Create `src/07_catalog_vector_index.py`, a notebook with a widget `mode` (`index` or `fallback`, D4) and
  catalog and schema widgets. Common step (D3): `CREATE TABLE IF NOT EXISTS dim_product_catalog` with
  `delta.enableChangeDataFeed = true`, read `07_catalog_documents.sql`, cut the SELECT with `extract_text_rule` and run
  `INSERT OVERWRITE dim_product_catalog` from it, reading `dim_product` for the inputs. `mode=index`: create endpoint
  `retail-demo-vs` and the Delta Sync index `dim_product_catalog_index` (managed embeddings, key `product_id`, embedded
  column `search_text`) only when absent, trigger a sync, wait with a timeout, print the final state (R3).
  `mode=fallback`: call `ai_query` with the embedding endpoint from a widget, write `dim_product_embedding`
  (`product_id`, `search_text`, `embedding ARRAY<FLOAT>`, `model`, `built_at`) with `INSERT OVERWRITE` after
  `CREATE TABLE IF NOT EXISTS` (R4). Re-running must not fail or duplicate (FR-005). Keep the pyspark and
  `databricks-vectorsearch` imports inside functions. Add the file to `per-file-ignores` if needed.
- [X] T016 NOT RUN (gates.md U5, U6) [US3] Workspace check: run the notebook twice in each mode, confirm no duplicates,
  record the index state, the row counts and the notebook's reading of the SQL file (does the path work in the workspace?)
  in `FEATURE/gates.md`; otherwise record U5 and U6 as `NOT RUN`.
- [X] T017 [US3] In the app and `README.md` (T026) the fallback banner reads "a lesson about embeddings, not a Vector
  Search replacement" wherever results from `VectorBackend` appear (FR-014); a test in `test_search_service.py` covers the
  banner text per mode.

## Phase 5: User Story 4 - Access rules (P1)

**Goal**: the new tables are granted correctly, and nothing claims access rules reach the search before the run.

- [X] T018 [P] [US4] Add `dim_product_catalog` and `dim_product_embedding` (chain-wide, no region) to
  `specs/008-region-row-filters/contracts/access-matrix.md` and to the allowed statements in
  `tests/test_access_control_sql.py`.
- [X] T019 [US4] In `src/05c_apply_access.sql` add both tables to the completeness check and grant `SELECT` on each,
  object by object, to the seven groups, as for `dim_product`. Both tables must exist before the grants: the notebook
  creates them, so the `05c` text creates them with `CREATE TABLE IF NOT EXISTS` and the same columns as the notebook
  (one column list, copied; a test in T020 compares the two).
- [X] T020 [P] [US4] `tests/catalog_search/test_catalog_bundle.py`: `databricks.yml` is unchanged by F15 (no
  `catalog_index` task, no vector search resource), names no principal, group or run-as identity, and the column lists of
  `dim_product_catalog` and `dim_product_embedding` in `05c` match the ones in `07_catalog_vector_index.py`.
- [X] T021 NOT RUN (gates.md U4) [US4] Non-admin end-to-end run (SC-004, FR-016): same query as administrator and as a
  non-admin test user, compare, record in `FEATURE/gates.md`; otherwise `NOT RUN`. Until it has run, no file says access
  rules reach the search.

## Phase 6: Polish

- [X] T022 [P] Update `FEATURE/gates.md`: list the unpinned `databricks-vectorsearch` requirement (D5) and the unverified
  reading of `07_catalog_documents.sql` by the notebook (T016) as Unverified items; keep U1 to U7 and point each
  NOT RUN task at its line. U7 (`bundle validate`) now reads "no `databricks.yml` change, nothing to validate" (D2).
- [X] T023 [P] Update `docs/plan.md`, F15 entry: the notebook is run by hand (no job task), fallback vectors are in
  `dim_product_embedding`, the app has an offline mode. Keep the changes already in the file.
- [X] T024 Confirm with `git diff` that `databricks.yml`, `data/`, the pipeline SQL and `src/forecast_lib.py` are unchanged
  (D2) and that no token or `.env` value is in any file. Record in `FEATURE/gates.md`.
- [X] T025 [P] Update `CLAUDE.md` (commands: notebook widget `mode`, app start; an F15 architecture bullet; what is not
  verified) and `CONTRIBUTING.md` if the app tests need `REVIEW_TEST_DSN`-style settings (they should not).
- [X] T026 [P] Update `README.md` (FR-018): run order, how to run the notebook by hand with `mode=index` or
  `mode=fallback`, how to start the app, which path is active, the offline demo label, what the fallback lacks (managed
  index sync, approximate retrieval, filtering, a serving endpoint, access-rule propagation), and no statement that access
  rules reach the search (T021). Add the "Files and next steps" row.
- [X] T027 Run `ruff check .`, `sqlfluff lint src` and `pytest --cov --cov-fail-under=80`; record in `FEATURE/gates.md`.
- [X] T028 Check `FEATURE/gates.md` against FR-017: smoke test, index build, latency, non-admin run and fallback vectors each
  have recorded evidence or a `NOT RUN` line that its task points to.

---

## Dependencies & Execution Order

- T001, then T002. A `FAIL` on V1 or V2 stops T015, T016 and the index path of T012 until the user picks a scope.
- Phase 2: T003, T004, T005 and T007 in parallel; T005 → T006; T007 → T008 (T008 also needs T006 for the comparison test).
- US2: needs Phase 2. T009 and T010 first; T011 → T012 → T013; T014 beside T011.
- US3: T015 after T006 and T008; T016 after T015; T017 after T013.
- US4: T018 → T019 (T019 needs the notebook column lists from T015) → T020; T021 last in the phase.
- Polish: after the stories; T022, T023, T025 and T026 in parallel, then T024, T027, T028.

## Parallel Examples

- Phase 2: T003, T004, T005, T007.
- US2: T009, T010 (tests); T014.
- Polish: T022, T023, T025, T026.

## Implementation Strategy

MVP is Phases 1 to 3: the smoke test (or its `NOT RUN` record) and the offline app with its tests. Stop and validate there
with quickstart section A. Then the notebook (US3), the access SQL (US4) and polish. Workspace tasks (T002, T016, T021)
stay `NOT RUN` until the user names a profile and a non-admin test user. Commit only when the owner asks.
