# Research: Ask the Catalog

Nothing here was verified in a workspace. "Known" means stated in Databricks documentation as read at planning; each item that matters is a gate in `gates.md`.

## R1. Is managed Vector Search on Free Edition?

**Decision**: treat availability as unknown; gate V1 (endpoint provisions) and V2 (index syncs and answers) come first.
**Rationale**: `docs/plan.md` flags it as unconfirmed. The fallback must ship whatever V1 says.
**Alternatives**: assume available (rejected: the F14 pattern shows how long a wrong assumption stays).

## R2. One text rule, two implementations

**Decision**: the rule lives as one marked SQL `SELECT` (run by the notebook and by DuckDB tests); `build_text` in Python mirrors it for the offline path, and a test runs both on the same rows including null, empty and blank descriptions.
**Rationale**: FR-003 and FR-006 require one rule; the offline path cannot run Spark SQL. The comparison test keeps them equal.
**Alternatives**: Python only (rejected: the notebook then builds text a different way); SQL only (rejected: the local path has no SQL engine, though DuckDB is a test dependency, running it in the app would add a dependency to the app).

## R3. Index type and how it is created

**Decision**: Delta Sync index, managed embeddings, primary key `product_id`, source `dim_product_catalog` (a Delta table with change data feed; a materialized view such as `dim_product` is not a valid sync source as far as known). The notebook creates endpoint and index with `databricks-vectorsearch` when absent, triggered sync, waits with a timeout. Not a bundle resource.
**Rationale**: FR-015 allows scripts for steps the bundle cannot declare; keeping it out of the bundle also keeps `bundle validate` independent of the service and names no principal.
**Alternatives**: bundle resource (rejected: no principal-free declaration known to work on Free Edition, and a failure would break the deploy of everything else); Direct Access index (rejected: loses managed sync, the lesson).
**Embedding model**: a managed multilingual-capable model if the workspace offers one, else the English default; Spanish queries are a recorded quality risk checked by SC-003. Name pinned at the smoke test.

## R4. Fallback vectors

**Decision**: `ai_query` with a Databricks embedding endpoint, written to `dim_product_embedding(product_id, search_text, embedding ARRAY<FLOAT>, model, built_at)` by `07_catalog_vector_index.py` with the widget `mode=fallback`, `INSERT OVERWRITE`.
**Rationale**: `dim_product` belongs to the pipeline; a column added there is dropped by the next refresh. A sibling table, granted like the dimension, keeps the pipeline free of AI calls.
**Alternatives**: column in the pipeline SQL (rejected above); `ALTER TABLE` on the materialized view (not supported).

## R5. Offline embedder

**Decision**: a deterministic hashing embedder in `catalog_search_lib.py`: lower-case, strip accents, word unigrams plus character 3-grams, hashed into 512 buckets with signed counts, L2-normalised. No download, no network, same output every run.
**Rationale**: the coordinator requires the fallback to run offline; this makes app, ranking and tests runnable on a laptop. It captures spelling overlap, not meaning, so the UI labels it "offline demo (word overlap, not semantic)". It never stands in for a gate.
**Alternatives**: a local sentence-transformer (rejected: large download, torch dependency, not reproducible in CI); TF-IDF via scikit-learn (rejected: vocabulary depends on the corpus, vectors would not be storable per product).

## R6. F7 and the index

**Decision**: the product dimension is chain-wide and has no row filter, so nothing is hidden today. Gate V4 still runs as the brief demands: a scratch source table with a row filter, indexed, queried as a non-admin user. Until V4 has run the README and app say nothing about access rules reaching the search.
**Rationale**: a Delta Sync index copies rows with the owner's rights; whether results honour source filters is documented only partly. FR-016 forbids a claim without the end-to-end run.
**Alternatives**: filter in the app after retrieval (rejected: the F7 rule says filters belong at the table; a post-filter would hide the gap V4 should expose).

## R7. App identity and credentials

**Decision**: F9 style: `.env` outside version control with host, warehouse id and profile name (never `DEFAULT`); the Streamlit user token is passed to the index client and to the SQL connector. No stored per-user secret.
**Alternatives**: a shared service token in the app (rejected: breaks FR-012 and FR-016).

## R8. Smoke test

**Decision**: `scripts/f15_smoke_test.py`, a workspace notebook, gates V1 endpoint provisions; V2 two scratch documents indexed and the query's top result is the expected one; V3 a repeat query returns in under 1 s; V4 scratch filtered source queried as a non-admin user; V5 embedding endpoint answers `ai_query` for the fallback. Scratch objects use the prefix `_smoke_f15` and are removed at the end.
**Rationale**: `docs/plan.md` F15 pass criterion plus the two fallback inputs.
