# Contract: fill step and job

## Tasks of `retail_daily` (schedule stays PAUSED)

| Task | Depends on | Runs |
| --- | --- | --- |
| `crm_ai_setup` | `apply_access`, `apply_access_open`; `run_if: AT_LEAST_ONE_SUCCESS` | `src/09_crm_ai_setup.sql`: tables, views and the cache row filters; no grant |
| `access_is_open_crm_ai` | `crm_ai_setup` | condition task: `${var.access_mode}` equals `open` |
| `crm_ai_grants` | `access_is_open_crm_ai`, outcome `false` | `src/09c_crm_ai_grants.sql` |
| `crm_ai_grants_open` | `access_is_open_crm_ai`, outcome `true` | `src/09c_crm_ai_grants_open.sql` |
| `crm_ai` | `crm_ai_setup` | `src/09b_crm_ai_fill.py`; no task depends on it |

`apply_access`, `apply_access_open` and both `05c` notebooks are unchanged, and no existing task depends on an F16 task, so
a failure of an F16 task cannot stop the existing grants or serving tasks (FR-016). The filters of F16 are in
`09_crm_ai_setup.sql` and its grants in the two `09c` notebooks, which run after it; an object is unreadable until one of
them grants it. No F16 task names a group. An invalid `access_mode` is stopped earlier by `access_mode_check`.

## Grants

| Object | `09c_crm_ai_grants.sql` | `09c_crm_ai_grants_open.sql` |
| --- | --- | --- |
| `gold_opportunity_sentiment` | `account users` | `account users` |
| `gold_weekly_at_risk_digest` | `account users` | `account users` |
| `crm_ai_run_log` | the seven groups | `account users` |

Outside its grant cell, marked `SWAPPED`, each file is identical to the other except the markdown header, and the open file
warns that there is no regional access control. Neither grants the caches, the input views or `crm_ai_settings`, or anything
on the catalog or schema (`05c` does that).

## Fill (also runnable alone after the job has run once)

The notebook calls `run_fill` of `src/crm_ai_lib.py`, which holds every step below, the guard and the outcome rule.

1. Stop unless `retail_can_see_region(CAST(NULL AS STRING))` is true (nothing is published, removed or produced): in
   enforced mode only `retail-hq` passes, in open mode everyone (research R11).
2. Execute the settings block; read the row.
3. Delete cache rows of other pins; count them as `removed`.
4. Update `region` of sentiment rows to the current opportunity region.
5. Sentiment: from `v_crm_sentiment_input`, items with no `(opportunity_id, content_hash, model_pin)` row. One call per
   distinct text not already labelled (a stored label of the same hash and pin is copied), in chunks of 20, commit per chunk.
6. Digest: rows of `v_crm_digest_input` with no `(week_start, region, input_hash, model_pin)` row.
7. Append the run log row and print it.

No widgets and no job parameters: F16 works only in `workspace.retail_demo`, the names its SQL notebooks hard-code, as
`05c` does. A failed item never stops the others. The task fails only when calls were attempted and all
failed, or the guard or the DDL failed. Calls attempted are `sentiment_calls + digest_calls`; `failed` counts the calls
that stored nothing, those of a chunk with a query-level error included.
