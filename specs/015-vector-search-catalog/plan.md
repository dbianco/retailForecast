# Implementation Plan: Ask the Catalog (semantic product search)

**Branch**: `feature/F15-vector-search-ask-catalog` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows the F14 plan (coordinator decision, 2026-12-23).

## Summary

A text rule builds one search document per product (name, category, description). Primary path: a Delta table of those
documents feeds a managed Vector Search index `dim_product_catalog_index`, created by notebook `src/07_catalog_vector_index.py`.
Fallback path: one vector per product in a table beside the dimension, ranked by cosine similarity in memory. A local
Streamlit app (`apps/catalog_search/`) shows the top 10 with a "why?" expander over either path. The fallback also has an
offline embedder, so the whole app runs and is tested with no workspace. The workspace steps are unproven: a smoke test
with five gates comes first, and each step not run goes to `gates.md`. Decisions: [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3 (3.9 locally, 3.11 in CI), SQL (Databricks dialect)

**Primary Dependencies**: `streamlit==1.69.0`, `databricks-sql-connector==4.11.0`, `databricks-sdk==0.179.0` (same pins as F9);
`databricks-vectorsearch` (workspace notebook and app primary path; version pinned at the smoke test); `numpy` (already a dependency of the forecast code)

**Storage**: Delta table `dim_product_catalog` (documents, change data feed on), Delta table `dim_product_embedding` (fallback vectors), one Vector Search index

**Testing**: pytest and DuckDB in CI for the text rule, the embedder, ranking and "why?"; app tests with fakes; `bundle validate`; quickstart in a workspace

**Target Platform**: local Streamlit app against Databricks Free Edition (serverless); Vector Search availability unknown (research R1)

**Performance Goals**: warm query under 1 s at the app (SC-002)

**Constraints**: never the `DEFAULT` profile; no principal or group named in the main bundle; no query stored or logged; `retail_daily` unchanged on a workspace without Vector Search

**Scale/Scope**: 40 products; top 10 results

## Constitution Check

There is no constitution. The gates are the rules of `CLAUDE.md`, checked before research and again after design.

| Rule | Result |
| --- | --- |
| Code, comments, messages and tests in English | pass; Spanish only in sample queries and product names |
| Per-store tables have a row filter and a region column; grants object by object | pass: the catalog is chain-wide (R6); both new tables are granted to the seven groups, listed in `05c` |
| Never sum `expected_revenue` with retail revenue | not touched |
| Logic testable without a workspace | pass: `catalog_search_lib.py` is pure Python and numpy |
| Free Edition limits considered | open: gates V1 to V5 |
| No principal named in the main bundle | pass: the index is built by the notebook, not declared (R3) |

| Deviation | Why needed | Simpler alternative rejected because |
| --- | --- | --- |
| Fallback vectors in `dim_product_embedding`, not a column on `dim_product` (spec FR-013) | `dim_product` is a pipeline materialized view; a column cannot be added outside the pipeline | adding it to the pipeline SQL would make `retail_daily` call an embedding model (R4). The spec is amended at task time |

## Project Structure

```text
specs/015-vector-search-catalog/
├── plan.md, research.md, data-model.md, quickstart.md, gates.md
└── contracts/            search-api.md, deployment.md

src/
├── catalog_search_lib.py              new: text rule, embedders, cosine ranking, "why?" fields (no pyspark, no network)
├── 07_catalog_documents.sql           new: the one SELECT that builds the document text (marked block), table dim_product_catalog
├── 07_catalog_vector_index.py         new: notebook, endpoint and index create-if-absent, sync and wait; mode=index|fallback
└── 05c_apply_access.sql               changed: the two tables, grants to the seven groups
apps/catalog_search/
├── app.py                             new: Streamlit UI, banner, note of FR-011, "why?" expander
├── search_service.py                  new: rules (empty query, length cap, ten results, skipped count, messages)
├── backends.py                        new: IndexBackend (Vector Search), VectorBackend (fallback), LocalBackend (offline)
├── requirements.txt, .env.example     new: F9 style
tests/catalog_search/
├── test_catalog_text.py               new: DuckDB over the marked SQL: name, category, null and empty description, spacing
├── test_catalog_lib.py                new: embedder determinism, cosine order, top 10, fewer than 10, skipped products, why fields
├── test_search_service.py             new: empty query, long query, unavailable service, no stale results, syncing state
└── test_catalog_bundle.py             new: bundle names no principal or group; CI-validatable without the service
scripts/f15_smoke_test.py              new: workspace notebook, gates V1 to V5
README.md, CLAUDE.md, docs/plan.md     changed
.github/workflows/ci.yml               changed only if coverage globs need `apps/catalog_search/`
```

**Structure Decision**: the flat `src/` layout with logic in a library beside the notebooks (as `forecast_lib.py`), and the
F9 layout for the app (`service`, `backends`, `app.py`; `app.py` is excluded from coverage like F9's).

## Design

1. **Text rule** (FR-003, FR-006): one `SELECT` in `07_catalog_documents.sql` between `-- text rule begin/end` markers builds
   `search_text` as `TRIM(CONCAT_WS(' ', name, category, NULLIF(TRIM(description), '')))`. The notebook and the DuckDB test
   run the same text. `catalog_search_lib.build_text` repeats the rule in Python for the offline path; a test feeds both the
   same rows and compares (research R2). `dim_product` has no description: the `description` input is `CAST(NULL AS STRING)`
   until a column exists (spec FR-004 default).
2. **Primary path** (FR-002, FR-005): the notebook creates `dim_product_catalog` with change data feed, endpoint
   `retail-demo-vs`, and a Delta Sync index with managed embeddings keyed by `product_id`, then syncs and waits (research R3).
3. **Fallback** (FR-013, FR-014): `mode=fallback` in the same notebook calls `ai_query` with an embedding endpoint and
   writes `dim_product_embedding` (R4). The app ranks it with `catalog_search_lib.rank`.
4. **Offline path**: `LocalBackend` reads `data/products/products.csv` and uses the hashing embedder of research R5. It is
   labelled "offline demo" and is never the answer to a gate.
5. **App** (FR-007 to FR-012, FR-019): `search_service` takes a backend and returns at most 10 results with score, product,
   category and embedded text. "Why?" lists query words found in each field (lower-cased, accents folded) and says the
   ranking comes from meaning. Queries live in session state only. Settings and sign-in follow F9 ([contracts/search-api.md](./contracts/search-api.md)).
6. **Access** (FR-016): the app calls the index with the signed-in user's token. The index is built by the notebook owner, so
   whether F7 reaches results is gate V4 (R6); nothing says it does until V4 has run.
7. **Bundle and CI** (FR-015): [deployment contract](./contracts/deployment.md).
8. **README** (FR-018): run order, active path, fallback differences, the access statement held back until V4 passes.

## Task order and unverified items

T001 is the smoke test script and `gates.md` (run, or recorded NOT RUN). Then the text rule and its tests, the library and
tests, the service and backends, the notebook, the app, access SQL, documentation (no bundle change, D2). A failed gate makes the fallback
the committed path and stops the primary-path tasks until the user picks a scope; NOT RUN does not stop local work (FR-001).
All workspace steps go to the Unverified section of `gates.md`, ticked `[X] NOT RUN` (FR-017): smoke test, index build,
latency (SC-002), top-3 relevance (SC-003), non-admin run (SC-004), fallback vectors. No profile is named for this work.
