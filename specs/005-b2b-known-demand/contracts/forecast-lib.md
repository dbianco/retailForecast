# Contract: `src/forecast_lib.py` additions (F5)

Public names the notebook and tests rely on. Everything that exists today, and everything F4 adds ([F4 forecast-lib.md](../../004-forecast-prediction-intervals/contracts/forecast-lib.md)), keeps its name, signature and behaviour. `FEATURES`, `NUMERIC`, `CATEGORICAL`, `DEFAULT_PARAMS` and every `train_*` function are **unchanged** (FR-011). All new functions are pure pandas or NumPy and run under plain pytest, with no Databricks and no Odoo (FR-005).

## Constants

| Name | Value | Notes |
|---|---|---|
| `B2B_PRICE_WINDOW_DAYS` | `28` | logged as param `b2b_price_window_days` |
| `DEMAND_RETAIL` / `DEMAND_B2B` | `"retail"` / `"b2b"` | values of `demand_type` |
| `B2B_EXCLUSION_REASONS` | tuple in check order: `not_won`, `after_cutoff`, `no_store`, `unknown_store`, `no_category`, `unknown_category`, `no_value`, `no_price`, `end_before_start`, `not_in_window` | research R12 |

## Functions

### `category_prices(sales, products, price_end, window_days=B2B_PRICE_WINDOW_DAYS) -> pd.DataFrame`
- `sales` needs `sale_date, product_id, units_sold, net_revenue`; `products` needs `product_id, category, unit_price`.
- Returns one row per `products.category`: `category, price, source ('realized'|'list'|'missing'), window_start, window_end`.
- Window: `price_end − (window_days − 1)` … `price_end`, inclusive. Rows after `price_end` are ignored, so there is no leakage.
- `price` is NaN when `source == 'missing'`; it is never ≤ 0 otherwise. A non-positive realized or list value falls through to the next source.

### `prepare_contracts(opportunities, stores, prices, window_start, window_end, cutoff=None) -> tuple[pd.DataFrame, dict[str, int]]`
- `opportunities`: columns as in [data-model.md §2](../data-model.md). `stores`: `store_id`. `prices`: the output of `category_prices`.
- Returns the usable contracts with `effective_start`, `effective_end` (NaT = open-ended) and `price`, plus `counts` with a key for every `B2B_EXCLUSION_REASONS` entry and `used`, `start_defaulted` and `start_clamped` (zeros included).
- `cutoff` given (backtest): contracts with `closed_date > cutoff` → `after_cutoff`. A contract with no `closed_date` has no evidence of a win on or before the cutoff (FR-018), so it is `after_cutoff` too (repair round 1). Without a cutoff the rule does not apply.
- Each input row is counted under exactly one of `used` or a reason. `Σ counts[reasons] + used == len(opportunities)`.

### `b2b_known_units(contracts, window_start, window_end, decimals=1) -> pd.DataFrame`
- `contracts`: the output of `prepare_contracts`.
- Returns `sale_date, store_id, category, b2b_units`, one row per (store, category, day) with rounded units > 0, sorted by `store_id, category, sale_date`.
- Rule: research R2 / [data-model.md §5](../data-model.md). Summed unrounded, then rounded. `days_in_month` is taken from each `sale_date`.
- Empty input → an empty frame with the same columns and dtypes.

### `b2b_forecast_rows(b2b, stores, retail_columns, run_values) -> pd.DataFrame`
- Turns `b2b_known_units` output into rows with the forecast table's columns: `demand_type = 'b2b'`, `product_id = None`, `discount_pct = NaN`, `region` from `stores`, `forecast_units = b2b_units`. It adds `forecast_p10`/`forecast_p90` (= `forecast_units`) **only if** they are in `retail_columns` (F4 present). `run_values` (a dict, for example `model_version`, the F4 version columns, `model_set_run_id`, `created_at`) is copied to every row.
- Output columns are exactly `retail_columns`, in the same order, so the notebook can `concat` and write one frame.

### `validate_b2b_rows(rows, columns) -> None` (repair round 2)
- Raises `ValueError` naming every broken rule: columns not exactly `columns` in order; `demand_type` other than `'b2b'`; `product_id` or `discount_pct` not missing; missing `sale_date`, `store_id`, `category` or `region`; `forecast_units` not a finite number > 0; `forecast_p10`/`forecast_p90` (when present) different from `forecast_units`; more than one row per (`sale_date`, `store_id`, `category`). An empty frame with the right columns is valid.
- The notebook builds the B2B rows with the data columns only (no run values) and calls this right after `b2b_known_units`, before any MLflow run, registration or alias move (FR-016). The run values are added after registration.

### `b2b_backtest_comparison(test, b2b, pred_col="forecast") -> dict[str, float]`
- `test`: the backtest test rows (`sale_date, store_id, category, units_sold, <pred_col>`). `b2b`: `b2b_known_units` on the test window.
- Aggregates to store × category × day and computes `wape`/`bias` for `without` (= Σ `pred_col`) and `with` (= `without` + B2B units, 0 if missing) on the groups `all`, `with_contracts` and `without_contracts`. **Definition (the only one; data-model.md §7 and mlflow-tracking.md refer here)**: `with_contracts` = stores with at least one row in `b2b` (rounded B2B units > 0 on at least one test day, FR-015); `without_contracts` = all other stores.
- Returns keys `b2b_wape_{group}_{with|without}`, `b2b_bias_{group}_{with|without}` and `b2b_stores_{group}`. For a group with no stores, its metrics are omitted, not NaN.
- Guarantee: `b2b_wape_without_contracts_with == b2b_wape_without_contracts_without` and the same for bias, exactly.

### `B2B_OPPORTUNITY_COLUMNS`, `b2b_missing_columns(available) -> list[str]`, `no_opportunities() -> pd.DataFrame` (repair round 1)
- `B2B_OPPORTUNITY_COLUMNS`: the `gold_crm_opportunities` columns the notebook reads, mapped to the `prepare_contracts` input names (data-model.md §2).
- `b2b_missing_columns`: the keys of that mapping not in `available`, in mapping order; `[]` means the read can go ahead.
- `no_opportunities`: an empty frame with the `prepare_contracts` input columns, used when the notebook skips the B2B step (zero contracts, zero counts, no B2B rows).

## Not in the library
Reading tables, MLflow logging and the table write stay in `src/04_demand_forecast.py`.
