# Quickstart: validate Ask the Catalog

## A. Offline (no workspace)

1. `pip install -r requirements-dev.txt -r apps/catalog_search/requirements.txt`
2. `pytest tests/catalog_search` — expect: text rule cases, ranking and "why?" cases, service states, bundle check all pass.
3. `cd apps/catalog_search && cp .env.example .env` (leave the mode at `offline`), then `streamlit run app.py`.
4. Search "productos para desayuno": a grid of at most 10 products with scores, the offline banner, the note about searched fields. An empty query asks for text.

Expected: SC-006. The offline path proves the app and the rules, not meaning-based quality.

## B. Workspace (NOT RUN until a profile is named; see `gates.md`)

1. Run `scripts/f15_smoke_test.py` as a notebook with the profile the user names (never `DEFAULT`). Record V1 to V5 in `gates.md`.
2. If V1 and V2 pass: run `src/07_catalog_vector_index.py` by hand with the widget `mode=index`; wait for sync. Set `CATALOG_SEARCH_MODE=index` in `.env`, start the app, run the 20 sample queries (SC-002, SC-003).
3. If V1 or V2 fails: run the notebook by hand with the widget `mode=fallback` (vectors go to the table `dim_product_embedding`), set `CATALOG_SEARCH_MODE=fallback`, check the banner and the skipped count.
4. As a non-admin test user, repeat one query and compare with the administrator's results (SC-004).

Contracts: [search-api.md](./contracts/search-api.md), [deployment.md](./contracts/deployment.md); data: [data-model.md](./data-model.md).
