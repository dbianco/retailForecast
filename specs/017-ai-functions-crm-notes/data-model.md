# Data model: F16

All objects are in `workspace.retail_demo`. Settings view and request shape: [contracts/ai-settings.md](./contracts/ai-settings.md).

## Changed pipeline columns

| Object | Column | Notes |
| --- | --- | --- |
| `bronze_odoo_crm_lead` | `description STRING` | raw HTML from Odoo, added to `schemaHints` |
| `silver_crm_opportunities` | `description_text STRING` | plain text, NULL when blank; never copied to a gold table |

Neither object gets an F16 filter or grant.

## F16 access

Row filters are set in `09_crm_ai_setup.sql`; grants are in `09c_crm_ai_grants.sql`, or in `09c_crm_ai_grants_open.sql` in
open access mode. The caches are the access class "region filter, not granted" of the F7 access contract, in both modes. In
open mode the filters stay attached and allow every row.

## `gold_opportunity_sentiment_cache` (Delta, row filter on `region`, no grant)

| Column | Type | Notes |
| --- | --- | --- |
| `opportunity_id` | BIGINT | key part |
| `content_hash` | STRING | key part: `sha2` of the text sent |
| `model_pin` | STRING | key part |
| `sentiment` | STRING | `positive`, `neutral` or `negative` |
| `region` | STRING | current region, refreshed by each fill; NULL = no store |
| `labelled_at` | TIMESTAMP | |

## `gold_weekly_at_risk_digest_cache` (Delta, row filter on `region`, no grant)

| Column | Type | Notes |
| --- | --- | --- |
| `week_start` | DATE | key part: Monday of the ISO week in Cordoba time |
| `region` | STRING | key part |
| `input_hash` | STRING | key part: `sha2` of the ranked input text |
| `model_pin` | STRING | key part |
| `digest` | STRING | model text |
| `customer_names` | STRING | the customers covered, in rank order |
| `produced_at` | TIMESTAMP | |

## `crm_ai_run_log` (Delta, chain-wide counts; granted to the seven groups, to `account users` in open mode)

`run_at TIMESTAMP`, `model_pin STRING`, `sentiment_calls`, `digest_calls`, `reused`, `removed`, `failed` (all BIGINT).
One row per fill that passed the guard, written also when items failed.

## Rules

- Insert only when the key is absent, so a repeated or interrupted run adds no duplicate.
- Prune: delete every cache row whose `model_pin` differs from the current one, before any call (FR-011).
- Rows of older texts, deleted opportunities and earlier weeks may stay; no view shows them.
