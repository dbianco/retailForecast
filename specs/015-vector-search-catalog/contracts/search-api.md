# Contract: search service and app settings

## `search_service.search(backend, query, mode, limit=10) -> SearchOutcome`

- `mode` (`index`, `fallback` or `offline`) is copied to `outcome.mode`, also when the status is `empty` or `too_long`. `limit` is capped at 10.

- `query` is stripped; empty after that: `outcome.status = "empty"`, no backend call.
- Longer than 200 characters: `status = "too_long"`, no backend call.
- Otherwise the backend returns up to 10 `SearchResult` sorted by descending score; ties by `product_id`.
- `status` is one of `ok`, `empty`, `too_long`, `syncing`, `unavailable`, `expired`. Only `ok` carries results; an earlier ranking is never returned with another status.
- `outcome.skipped` counts products without a vector (fallback only); `outcome.mode` is `index`, `fallback` or `offline`.

## Backend interface

`query(text: str, limit: int) -> BackendResult` with `rows`, `skipped`, `state`. Errors map to `syncing`, `unavailable` or `expired`; messages carry no stack trace and no query text.

## Screen rules

- A note next to the search box: only product name, category and description are searched.
- Banner on every screen with results when `mode` is `fallback`: "a lesson about embeddings, not a Vector Search replacement"; `offline` adds "word overlap, not semantic".
- Grid: product, category, score (3 decimals). "Why?": the embedded text and the fields sharing words with the query, plus the sentence that ranking comes from meaning, not those words alone.

## Settings (`apps/catalog_search/.env`, out of version control; `.env.example` committed)

`DATABRICKS_HOST`, `DATABRICKS_PROFILE` (rejected when `DEFAULT` or empty), `WAREHOUSE_ID`, `CATALOG_SEARCH_MODE` (`index`, `fallback`, `offline`; default `offline` with no host), `CATALOG`, `SCHEMA`, `VS_ENDPOINT`, `VS_INDEX`. Catalog and schema must match `^[A-Za-z0-9_]+$`.
