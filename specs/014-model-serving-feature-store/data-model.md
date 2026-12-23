# Data model

All objects are in `<catalog>.<schema>` (`workspace.retail_demo`) unless noted.

## `pos_forecast_features`

Primary key `(store_id, product_id, feature_date)`. Row filter `retail_can_see_region ON (region)`; `SELECT` to the seven
`retail-*` groups and the scoring principal, never `account users`.

| Column | Type | Notes |
| --- | --- | --- |
| `store_id`, `product_id` | STRING NOT NULL | key, and model inputs |
| `feature_date` | STRING NOT NULL | `YYYY-MM-DD` |
| `category`, `region`, `store_format` | STRING | model inputs; `region` also drives the filter |
| `lag_28`, `lag_35`, `lag_42`, `lag_49`, `lag_364`, `mean_28_lag28`, `mean_7_lag28`, `discount_pct` | DOUBLE | null where training had NaN |
| `dow`, `month`, `day_of_year`, `is_holiday`, `is_xmas_peak` | BIGINT | never null |
| `last_sales_date` | DATE | last sale day the build used |
| `build_id` | STRING | one per build |

Rules: every name in `forecast_lib.FEATURES` is a column; exactly 56 dates, from `last_sales_date - 27` to
`last_sales_date + 28`; one row per store, product and date, except dates before a store's `open_date` (as in the panel).

## Online copy `<catalog>.feature_store.pos_forecast_features`

Same columns and rows as the offline table after a successful publish. No row filter (research R9).

## `feature_build_log` (append)

`build_id STRING`, `last_sales_date DATE`, `row_count BIGINT`, `built_at TIMESTAMP`.

## `feature_publish_log` (append, only after a verified publish)

`build_id STRING`, `last_sales_date DATE`, `first_feature_date STRING`, `last_feature_date STRING`, `row_count BIGINT`,
`published_at TIMESTAMP`. Values are read from the online copy.

## `feature_deploy_log` (append, only after the endpoint is verified current)

`build_id STRING` (the published build the served model has been verified to match), `action STRING` (`updated` after an
endpoint update, `unchanged` when the served version already matched), `model_version STRING`, `point_version STRING`,
`p10_version STRING`, `p90_version STRING`, `first_date STRING`, `last_date STRING`, `code_hash STRING`, `deployed_at TIMESTAMP`. Written by
`08b deploy` under the identity that runs `retail_daily` and owns the log (research R7, R9); never by the publisher. A failed update or failed verification
appends nothing.

## View `v_feature_freshness` (one row)

| Column | Definition |
| --- | --- |
| `online_sales_date` | `last_sales_date` of the latest publish; null if never published |
| `offline_sales_date` | `max(sale_date)` of `silver_sales` |
| `lag_days` | days between them |
| `unpublished_builds` | builds with `built_at` after that of the published build; all builds if never published |
| `endpoint_build_id` | `build_id` of the latest `feature_deploy_log` row; null if never deployed |
| `endpoint_matches_online` | `endpoint_build_id` equals the `build_id` of the latest `feature_publish_log` row; false if either is null |
| `is_current` | `lag_days` 0, `unpublished_builds` 0 and `endpoint_matches_online`; false if never published or never deployed |

The view reports the **window** the endpoint serves, not the champion (research R7): the registry cannot be read from SQL.

`silver_sales` is row-filtered, so the offline date is the reader's own regions' latest day. The logs and the view hold no
per-store rows and are granted to the seven groups.

## Registered model `demand_forecast_serving`

Version tags: `point_version`, `p10_version`, `p90_version`, `first_date`, `last_date`, `code_hash` (SHA-256 of the three
code files the model ships: a fix to any of them reaches the endpoint even when champions and window are unchanged). The served pyfunc, its error mapping and its lookup definition live in the notebook `08b`, which `code_hash` does not cover (a notebook is not a file in the workspace): a change there reaches the endpoint only through a deploy with `force=true`. A deploy is needed when any differs
from the tags of the served version. Lifecycle: logged → endpoint updating → served; a failed update leaves the previous
version served.
