# Data model: B2B contracts as known future demand (F5)

**Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md) | **Research**: [research.md](./research.md)

The entities from the spec's Key Entities, with their fields, rules and sources, and the requirement each rule serves. Exact table, library and tracking contracts are in [contracts/](./contracts/).

## 1. Opportunity contract fields (Odoo `crm.lead`, manual custom fields)

| Field | Odoo type | Values | Set by | Lakehouse column (silver/gold) |
|---|---|---|---|---|
| `x_b2b_category` | selection | `Beverages`, `Snacks`, `Dairy`, `Household`, `Personal Care` (key = label) | salesperson; seed on every opportunity | `b2b_category` STRING |
| `x_contract_start` | date | first delivery day | salesperson; seed on every won opportunity | `contract_start_date` DATE |
| `x_contract_end` | date, optional | last delivery day; empty = ongoing | salesperson; seed on most won opportunities | `contract_end_date` DATE |

Created by `seed_odoo_crm.py` (`ensure_b2b_fields`, also `--fields-only`), with an inherited form view so the fields can be entered in the UI (R4, R5). The extractor emits `null` for empty values (R6).

Rules:
- The seed's category equals the category in the opportunity name (US2-1, SC-004).
- On every seeded won opportunity, `x_contract_start ≥ date_closed` (US2-1). Odoo itself does not enforce this; the library clamps it (§3).
- The category is never parsed from `name` (FR-010).

## 2. B2B contract (library input, one row per won opportunity)

Read by the notebook from `gold_crm_opportunities` ([contracts/crm-pipeline.md](./contracts/crm-pipeline.md)):

| Field | Source column | Type |
|---|---|---|
| `opportunity_id` | `opportunity_id` | int (kept in memory for counts; never written to the forecast table) |
| `store_id` | `store_id` (from the store tag) | str or NULL |
| `category` | `b2b_category` | str or NULL |
| `monthly_value` | `expected_revenue` | float (USD/month) |
| `status`, `active` | `status`, `active` | str, bool |
| `closed_date` | `closed_date` | date |
| `start_date` | `contract_start_date` | date or NULL |
| `end_date` | `contract_end_date` | date or NULL |

Deleted opportunities never reach this table: F3 removes them from silver, and gold reads silver (US2-5).

## 3. Prepared contract (in memory, `prepare_contracts`)

Adds derived fields to the usable contracts:

| Field | Rule |
|---|---|
| `effective_start` | `max(coalesce(start_date, closed_date), closed_date)` (FR-003) |
| `effective_end` | `end_date`, or `+∞` when NULL |
| `price` | `P(category)` from §4 |

Exclusion reasons, in check order (R12): `not_won`, `after_cutoff` (backtest only), `no_store`, `unknown_store`, `no_category`, `unknown_category`, `no_value`, `no_price`, `end_before_start`, `not_in_window`. Each contract is counted once, under its first failing reason. Extra counts: `start_defaulted` and `start_clamped`, for contracts that still contribute.

State of a contract across runs: `won and valid → contributes` → (`marked lost` | `archived` | `deleted in Odoo` | `end date passed`) → `does not contribute on the next run` (spec edge cases).

## 4. Category average price (`category_prices`)

| Field | Type | Rule |
|---|---|---|
| `category` | str | each `dim_product.category` |
| `price` | float > 0 | `Σ net_revenue / Σ units_sold` over `silver_sales` of the category, all stores, `price_end − 27 … price_end` |
| `source` | `realized` / `list` / `missing` | `list` = mean `dim_product.unit_price` of the category when it had no units in the window; `missing` when neither gives a positive value (contracts excluded with `no_price`) |
| `window_start`, `window_end` | date | logged with the run |

`price_end` = the last sales day (production) or the backtest cutoff (FR-002, US3-1).

## 5. B2B known units (`b2b_known_units`)

One row per (store, category, day) with units > 0:

| Field | Type | Rule |
|---|---|---|
| `sale_date` | date | in `[window_start, window_end]` |
| `store_id` | str | |
| `category` | str | |
| `b2b_units` | float, 1 decimal, > 0 | `round(Σ_k monthly_value_k / price(category) / days_in_month(sale_date), 1)` over prepared contracts with `effective_start ≤ sale_date ≤ effective_end` (FR-001, FR-015) |

Invariants:
- Unique on (`sale_date`, `store_id`, `category`).
- For a single contract active through a whole calendar month inside the window, the unrounded month sum equals `monthly_value / price` (US1-5).
- No row for a (store, category, day) without an active contract, so stores without contracts get nothing (SC-002).

## 6. Forecast row (`gold_demand_forecast`, extended)

Retail rows: store × product × day, as in F4 (or as today if F4 has not landed). B2B rows: store × category × day, from §5. The full schema and guarantees are in [contracts/gold-demand-forecast.md](./contracts/gold-demand-forecast.md).

| Column | Retail row | B2B row |
|---|---|---|
| `demand_type` (**new**) | `'retail'` | `'b2b'` |
| `product_id` | product | NULL |
| `discount_pct` | planned discount | NULL |
| `forecast_units` | model point forecast (unchanged) | `b2b_units` |
| `forecast_p10`, `forecast_p90` (F4) | model (unchanged) | `= b2b_units` (FR-017) |
| version and run-id columns | run values | same run values |
| `sale_date`, `store_id`, `category`, `region`, `created_at` | as today | as today (region from `dim_store`) |

Validation (quickstart V-F2): order invariant and no NULL forecast columns on all rows; one distinct value per version/run-id column; `product_id IS NULL ⇔ demand_type = 'b2b'`; uniqueness per grain; retail row count = 13,440 on demo data; B2B rows ≤ 1,680.

## 7. Backtest comparison (MLflow run `backtest`)

At store × category × day over the backtest test window:

| Group | Definition |
|---|---|
| `all` | every store |
| `with_contracts` | stores with at least one B2B units row (rounded units > 0) in the test window, as defined in [contracts/forecast-lib.md](./contracts/forecast-lib.md) `b2b_backtest_comparison` |
| `without_contracts` | all other stores |

For each group: WAPE and bias of `without` (retail forecast) and `with` (retail + B2B) against retail actuals, plus the number of stores. Counts: contracts used and excluded per reason (§3), at the cutoff. Rule: on `without_contracts`, `with == without` exactly (SC-002, US3-3). Names are in [contracts/mlflow-tracking.md](./contracts/mlflow-tracking.md).

## Relationships

- Odoo opportunity (1) → silver/gold opportunity (1) → B2B contract (0..1, won only).
- B2B contracts (many) + category prices → B2B known units (store × category × day) → B2B forecast rows (1:1).
- Retail forecast rows and B2B forecast rows share the run's version and run-id values. A total for (store, category, day) = Σ `forecast_units` over both types.
- Backtest: contracts at cutoff + prices at cutoff → B2B units on the test window → comparison metrics in the existing `backtest` run.
