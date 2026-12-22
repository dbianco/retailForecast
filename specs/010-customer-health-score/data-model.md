# Data Model: Customer Health Score

## `gold_customer_health` (materialized view, `crm_pipeline.sql`)

One row per company with at least one opportunity. Row filter `retail_can_see_any_region ON (regions)`.

| Column | Type | Rule |
|---|---|---|
| `customer_id` | BIGINT | Odoo `res.partner` id; unique |
| `customer_name` | STRING | from `dim_crm_customer` |
| `won_value_90d` | DOUBLE | sum of `expected_revenue` of won opportunities closed in the last 90 days; 0 if none |
| `open_pipeline_value` | DOUBLE | sum of `expected_revenue` of pending, active opportunities; 0 if none |
| `win_rate_recent` | DOUBLE | days 0 to 179; NULL with no decided deal |
| `win_rate_previous` | DOUBLE | days 180 to 359; NULL with no decided deal |
| `win_rate_trend` | STRING | `up`, `flat`, `down`, or `unknown` when either rate is NULL |
| `days_since_last_won` | INT | NULL if never won |
| `points` | INT | 0 to 4, one per FR-004 condition |
| `health_level` | STRING | 3-4 `high`, 2 `medium`, 0-1 `low` |
| `as_of_date` | DATE | greatest opened or closed date of all opportunities (same on every row) |
| `regions` | ARRAY<STRING> | `dim_crm_customer.regions`; empty means `retail-hq` only |

Amounts are expected monthly contract values in USD and are never added to retail revenue.

## Changes to existing tables

- `dim_crm_industry`: excludes `Health: high`, `Health: medium`, `Health: low`.
- `dim_crm_customer`: same columns; `industry` is the first contact tag that is not a health tag.

## Access

`SELECT` on `gold_customer_health` to `account users` in `05c_apply_access.sql`; add it to the F7 access matrix
(`specs/008-region-row-filters/contracts/access-matrix.md`), which the tests read.

## Odoo records

| Record | Fields | Written by |
|---|---|---|
| `res.partner.category` x3 | `name` = `Health: <level>` | setup, once |
| `res.partner` | `category_id` (health tag ids only) | write-back |
| group `Health write-back` and its access rows | see research D9 | setup, once |

## Change plan (in memory, per run)

`current` = health tag ids the company carries; `wanted` = the canonical id of its level, or none without a score.

| State | Action | Outcome |
|---|---|---|
| `current == {wanted}`, or both empty | no write | `unchanged` |
| differs | unlink `current - {wanted}`, link `wanted` if missing | `updated` or `failed` |
| scored, not found in Odoo | no write | `skipped` |
