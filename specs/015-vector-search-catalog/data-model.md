# Data model: Ask the Catalog

## dim_product_catalog (Delta table, change data feed on; primary path source)

| Column | Type | Rule |
| --- | --- | --- |
| product_id | STRING | key, from `dim_product` |
| product_name | STRING | as in `dim_product` |
| category | STRING | as in `dim_product` |
| description | STRING | null until the sample data has one |
| search_text | STRING | name, category, description joined by single spaces; blank description left out; no leading or trailing space; never null (name is required) |

Built with `INSERT OVERWRITE` by the notebook; rows removed from `dim_product` disappear at the next build and, after sync, from the index.

## dim_product_catalog_index (Vector Search, Delta Sync, managed embeddings)

Primary key `product_id`; embedded column `search_text`; returned columns `product_id`, `product_name`, `category`, `search_text`; score comes from the service.

## dim_product_embedding (Delta table; fallback)

| Column | Type | Rule |
| --- | --- | --- |
| product_id | STRING | key |
| search_text | STRING | same rule as above |
| embedding | ARRAY<FLOAT> | fixed length per model |
| model | STRING | embedding endpoint name |
| built_at | TIMESTAMP | build time |

A product with a null embedding is skipped in ranking and counted in the app ("N products skipped").

## In memory (app only)

- **SearchResult**: `product_id`, `product_name`, `category`, `score` (float, shown to 3 decimals), `search_text`, `matched_fields` (subset of name, category, description).
- **SearchSession**: query text and at most 10 results, kept in Streamlit session state only; never written to a store or log (FR-019).

## State

The index has states `provisioning`, `syncing`, `ready`, `failed`. Only `ready` returns a ranking; the others show a message and no result.

Access: both tables carry no region and are chain-wide; they are granted to the seven groups in `05c`, like `dim_product`.
