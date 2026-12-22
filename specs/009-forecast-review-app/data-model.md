# Data Model

## Review line (computed, not stored)

Key: `store_id`, `category`, `week_start` (a Monday).

| Field | Source |
| --- | --- |
| model_value, low, high | `SUM(forecast_units / forecast_p10 / forecast_p90)` over the week in `gold_demand_forecast` |
| b2b_units | `SUM(b2b_units)`, shown beside, never added |
| forecast_run_id | `run_id` |
| region | `dim_store.region` |
| current_value | `new_value` of the latest record, else model_value |
| version | `version` of the latest record, else 0 |
| status | `approved` if an approve record exists, else `adjusted` if any record, else `open` |

A week is reviewable when the run has all 7 of its dates. The default is the earliest one.

## Change record: Postgres `forecast_review.change_record` (append-only)

| Column | Type | Rule |
| --- | --- | --- |
| id | bigint identity | primary key |
| request_id | uuid | unique; a repeated submit returns the first record |
| store_id, region, category | text | not null; taken from the server's own line, not the request |
| week_start | date | Monday (check) |
| version | int | unique with store, category, week; must be latest + 1 (trigger) |
| action | text | `adjust` or `approve` |
| original_value | numeric(12,1) | not null |
| new_value | integer | 0 to 100,000 for `adjust` (check); not negative for `approve` |
| model_value, model_low, model_high | numeric(12,1) | not null |
| reason | text | `adjust`: 1 to 500 characters after trim; `approve`: null |
| forecast_run_id | text | not null |
| created_by | text | not null; `current_user()` of the user's token |
| created_at | timestamptz | `default now()` |

Enforced in the database:
- partial unique index on (store_id, category, week_start) where `action = 'approve'`;
- insert trigger: no row after an approve; version is consecutive;
- trigger rejecting `UPDATE`, `DELETE` and `TRUNCATE`.

The 100,000 limit applies to typed values. An approval without adjustment keeps the rounded model value.

## State transitions

```text
open --adjust--> adjusted --adjust--> adjusted
open --approve--> approved
adjusted --approve--> approved (final)
```

## View `forecast_review.approved_line`

One row per approve record, joined to the line's latest `adjust` record (if any) for `latest_reason`, `adjusted_by`, `adjusted_at`.

## Approved forecast: `workspace.retail_demo.gold_forecast_approved`

Key: `store_id`, `category`, `week_start`. Row filter `retail_can_see_region(region)`. Insert-only.

Columns: `store_id STRING, region STRING, category STRING, week_start DATE, model_value DOUBLE, forecast_p10 DOUBLE, forecast_p90 DOUBLE, approved_value BIGINT, was_adjusted BOOLEAN, latest_reason STRING, adjusted_by STRING, adjusted_at TIMESTAMP, approved_by STRING, approved_at TIMESTAMP, forecast_run_id STRING, synced_at TIMESTAMP`.
