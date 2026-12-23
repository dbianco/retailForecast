# F15 gates

## Unverified items

Anything listed here was **not run**. A ticked task that names one of these does not mean it passed. No workspace was
touched: no profile (other than `DEFAULT`, which is never used), Vector Search endpoint, embedding endpoint, group or
non-admin user was named for this work (coordinator, 2026-12-23).

- U1 (T001, T002): smoke test `scripts/f15_smoke_test.py`, gates V1 to V5: **NOT RUN**. The script is written and lint-clean (2026-12-23) but no profile, Vector Search endpoint, embedding endpoint or non-admin user was named, so no client version and no embedding model name are recorded. The scratch endpoint is named `smoke-f15` (endpoint names may not start with an underscore, the one deviation from the `_smoke_f15` prefix); this is itself unchecked. `databricks-vectorsearch` is therefore **unpinned** in `apps/catalog_search/requirements.txt` and in both notebooks (decision D5): pin it to the version the first run prints.
- U2 (SC-002): 95% of 20 warm queries under 1 s: **NOT RUN**. No task records it; run the 20 sample queries of quickstart section B after V1 and V2 pass (checked by T028).
- U3 (SC-003): 8 of 10 sample queries with a matching product in the top 3: **NOT RUN**. Same run as U2.
- U4 (T021; SC-004, FR-016): non-admin end-to-end run compared with the administrator: **NOT RUN**. No document claims access rules reach the search.
- U5 (T016; FR-013): fallback vectors generated with `ai_query` (`mode=fallback`), including the query-time `ai_query` call of `VectorBackend` with `returnType => 'ARRAY<FLOAT>'`: **NOT RUN**.
- U6 (T016; FR-005): `07_catalog_vector_index.py` re-run without error or duplicates in both modes, and its reading of `07_catalog_documents.sql` from the working directory (does that path work in a workspace Git folder?): **NOT RUN**.
- U7 (FR-015, D2): no `databricks.yml` change, so there is nothing to validate; `tests/catalog_search/test_catalog_bundle.py` checks that the bundle names no task, vector resource or identity for F15. **Not applicable** (was `bundle validate`).
- U10 (T019, D2): the `05c` completeness check makes the `apply_access` task of `retail_daily` fail when `dim_product_catalog` is non-empty and differs in size from `dim_product` (empty passes), a coupling with notebook `07` that D2 does not otherwise have; accepted because the product list is fixed by the generator, and written in the README. Tested in DuckDB only: **NOT RUN** in a workspace.
- U11 (FR-019): the app writes no log and no store (tested), but in `fallback` mode the typed text is a parameter of an `ai_query` statement, which the SQL warehouse's query history may record: **not checked**.
- U12 (T015): `sync_when_idle` waits for a ready index before `index.sync()`; the wait after the sync starts at once and may end early if the status has not yet left `ready`: **NOT RUN** (part of U9).
- U8 (D5): the unpinned `databricks-vectorsearch` requirement: **open** until U1 runs.
- U9 (code written from documentation, never executed): the `databricks-vectorsearch` calls (`list_endpoints`, `create_endpoint_and_wait`, `create_delta_sync_index`, `index_exists`, `sync`, `describe`, `similarity_search` and the shape of its answer), the `describe()` status fields used to tell `ready`, `syncing` and `failed`, and the default managed embedding model `databricks-gte-large-en`: **NOT RUN**.

## Gates

| Gate | Check | Result |
| --- | --- | --- |
| V1 | scratch endpoint provisions | NOT RUN |
| V2 | two documents indexed, expected top result | NOT RUN |
| V3 | repeat query under 1 s | NOT RUN |
| V4 | filtered scratch source, non-admin query hides rows | NOT RUN |
| V5 | embedding endpoint answers `ai_query` | NOT RUN |

## Checks that ran (2026-12-23, local, no workspace)

- T024: `git diff --stat` shows `databricks.yml`, `data/`, `src/pipeline/` and `src/forecast_lib.py` unchanged; a search of the F15 files for token-like strings found none; `apps/catalog_search/.env` is ignored by the root `.gitignore`.
- T027: `ruff check .` passed, `sqlfluff lint src` passed, `pytest --cov --cov-fail-under=80`: 975 passed, 61 skipped (Postgres tests, no `REVIEW_TEST_DSN`), coverage 93.3% (`apps/catalog_search/` 88% to 100% per module).
- Offline quickstart section A: the app was run with Streamlit's test runner in `offline` mode (ten results, the offline label, empty query message). `streamlit run` in a browser was not done.

## FR-017 check (T028)

| Item | Evidence or pointer |
| --- | --- |
| Smoke test | U1, NOT RUN |
| Index build | U6, NOT RUN |
| Latency (SC-002) | U2, NOT RUN |
| Relevance (SC-003) | U3, NOT RUN |
| Non-admin run | U4, NOT RUN |
| Fallback vectors | U5, NOT RUN |
| Bundle validate | U7, not applicable |
