# Contract C-D: dashboard definition file

**File**: `src/dashboards/retail_sales_and_demand.lvdash.json` (new) | **Requirements**: FR-001 to FR-006, FR-020, SC-004, SC-005

The offline test module `tests/test_dashboard_definition.py` enforces each rule marked **[test]** (research R10). Rules marked **[operator]** need a workspace and stay pending until the matching checklist step is run.

## Rules

| Id | Rule | Check |
| --- | --- | --- |
| C-D1 | The file exists and parses as JSON with top-level `datasets` and `pages` arrays. | [test] |
| C-D2 | `datasets` has exactly 10 entries. Their `displayName` values are exactly `kpis_last_30_days`, `monthly_revenue_by_category`, `store_scorecard`, `promo_lift_by_category`, `actual_and_forecast_weekly`, `forecast_watchlist`, `b2b_open_pipeline`, `retail_vs_b2b_by_quarter`, `b2b_win_rate`, `b2b_lost_reasons`, each appearing once. | [test] |
| C-D3 | **Drift guard.** For each dataset, `"".join(queryLines)` equals the same-named query in `src/03_dashboard_queries.sql` after the normalisation steps below. The SQL file is split on its `-- Dataset N: <name>` headers. | [test] |
| C-D4 | No query contains `workspace.retail_demo`, a three-part name, or any F4–F6 planned name: `forecast_p10`, `forecast_p90`, `model_set_run_id`, `demand_type`, `silver_inventory`, `gold_stock_cover`, `stock_cover_watchlist`. | [test] |
| C-D5 | No dataset has a `catalog` or `schema` key; the location comes from the bundle (C-B2). | [test] |
| C-D6 | `pages` has exactly 3 entries: retail sales (datasets 1–4), forecast (datasets 5–6), B2B (datasets 7–10). Every dataset is used by at least one widget. | [test] for count and usage; [operator] for the content check V1 |
| C-D7 | The file contains no `warehouse_id` or `warehouseId`, no `https://` URL, nothing matching an e-mail address, no `/Users/` path, and no token pattern (`dapi…`). | [test] |
| C-D8 | The file is canonical: its bytes equal `json.dumps(json.loads(text), indent=2, ensure_ascii=False) + "\n"`. This matches the output of `python -m json.tool --indent 2 --no-ensure-ascii` on Linux and macOS. The comparison is on bytes: LF line endings only (a CRLF file fails), no byte-order mark. | [test]; repeatability across two exports is [operator] E5 |

The C-D3 normalisation steps, applied to both sides:

1. Remove `workspace.retail_demo.`.
2. Remove `--` comments.
3. Collapse runs of whitespace to one space.
4. Trim, and drop a trailing `;`.

## Widgets (FR-003, FR-005)

The widgets come from each dataset's header comment, with the FR-005 correction to dataset 1. Bindings name dataset columns as returned today.

| Page | Dataset | Widget(s) | Bound columns |
| --- | --- | --- | --- |
| Retail sales | 1 `kpis_last_30_days` | counter **Revenue** with comparison | `revenue`, `revenue_change_pct` |
| | | counter **Units** with comparison | `units_sold`, `units_change_pct` |
| | | counter **Gross margin**, **no comparison** | `gross_margin` |
| | | counter **Margin %**, **no comparison** | `margin_pct` |
| | 2 `monthly_revenue_by_category` | line chart | x `sale_month`, y `revenue`, color `category` |
| | 3 `store_scorecard` | table sorted by revenue; bar chart of revenue by region | all columns; `region`, `revenue` |
| | 4 `promo_lift_by_category` | bar chart | x `discount_pct`, y `lift_pct`, color `category` |
| Forecast | 5 `actual_and_forecast_weekly` | line chart, filter on category | x `week`, y `units`, color `series`; filter `category` |
| | 6 `forecast_watchlist` | table (20 rows) | all columns |
| B2B | 7 `b2b_open_pipeline` | counters (open pipeline value, weighted value); bar chart | `pipeline_value`, `weighted_value`; `weighted_value` by `region`, `stage` |
| | 8 `retail_vs_b2b_by_quarter` | combo chart, filter on region | x `quarter`, bars `retail_revenue`, line `b2b_new_monthly_contract_value`; filter `region` |
| | 9 `b2b_win_rate` | bar chart of win rate by industry | `industry`, `win_rate` |
| | 10 `b2b_lost_reasons` | bar chart (the lost-reasons table) | x `lost_reason`, y `deals` |

The comparison on the revenue and units counters uses whatever the editor's counter offers for a second value, a comparison or target field. If the editor has no such field, the change value is shown as a small counter next to the main one. The UI build step B3 records which form was used.

### KPI mismatch record

The dataset 1 header comment and README promise **four** comparisons, but the query returns **two** change columns: `revenue_change_pct` and `units_change_pct`. There is no `gross_margin_change_pct` or margin % change. F8 builds two comparisons and two plain counters, and rewords the following:

- `src/03_dashboard_queries.sql`, dataset 1 header (comment only), to: `Widgets: 4 counters (revenue, units, gross margin, margin %); revenue and units also show the change vs. the previous 30 days`.
- README widget table, row "KPI counters", to: `Revenue, units, gross margin and margin % for the last 30 days; revenue and units also show the change vs. the previous 30`.

The query text is unchanged, so C-D3 still passes. Adding the two missing comparisons is a later dataset change through the edit loop, and it needs a definition first: margin % change in percentage points or as a ratio.
