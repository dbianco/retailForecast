# Data Model: B2B Contracts as Known Future Demand

## CRM side (Odoo and extract)

- `crm.tag` gains five category tags named `Cat: Beverages|Snacks|Dairy|Household|Personal Care`. No extract change (already a model).
- `crm.lead.x_contract_start` (date, optional custom field created by the seed script). Added to the `crm.lead` field list in `odoo/odoo_extract.py` only if present in `fields_get`, so an Odoo without it still extracts. Changes flow through `write_date` like any other.

## Pipeline

**dim_crm_tag** (existing): new column `category` = text after `Cat: ` or NULL.

**silver_crm_opportunities** (existing): new column `contract_start_date` (DATE, from `x_contract_start`; NULL when absent).

**gold_crm_opportunities** (existing): new columns `category`, `category_tag_count`, `contract_start_date`. Existing columns unchanged.

**gold_b2b_contracts** (new, materialized view): one row per won, active opportunity.
- opportunity_id, customer_id, store_id, category, monthly_value (= expected_revenue, USD), closed_date (= `silver_crm_opportunities.closed_date`; present even when the start-date field is empty), start_date (= `contract_start_date`, else `closed_date`), start_date_source (`field` or `close_date`), usable (bool), unusable_reason (nullable).
- `unusable_reason` values set here are the ones the view can decide from its own columns: `no_store`, `no_category`, `no_start_date_and_no_close_date`, `non_positive_value`, `multiple_store_tags`, `multiple_category_tags`. The `no_price` reason is not set here — it depends on the 90-day sales mix (plan Design Decision 5) and is assigned later in the notebook when it writes `gold_b2b_quality`.
- A row with a missing `contract_start_date` is still `usable = true` with `start_date_source = 'close_date'`; the notebook increments the non-blocking `start_date_fallback` reason in `gold_b2b_quality` for visibility (plan Design Decision 2).
- Never summed with retail revenue (FR-011); holds a contract value, not sales.

## Forecast side (notebook and tables)

**gold_b2b_known_units** (new table, written by the notebook): store_id, category, sale_date, b2b_units (sum over active contracts), contract_count. Table name is the F5-aligned one (`gold_b2b_known_units`); the column keeps the shorter `b2b_units` name so it matches the `b2b_units` column on `gold_demand_forecast` and the contract in `contracts/forecast-table.md`. The production slice covers only days with units > 0 inside the 28-day forecast window. The backtest also computes the same per-day sum from `gold_b2b_contracts` for the 28 backtest days behind the backtest cutoff, restricted to contracts won by that cutoff (`closed_date <= backtest_cutoff`, i.e. "known at the time"); plan Design Decision 9 spells out the horizon.

**gold_demand_forecast** and **gold_demand_forecast_history** (existing): appended columns `b2b_units` (DOUBLE, 0 when none) and `forecast_total` (= forecast_units + b2b_units). Existing columns keep their meaning; old history rows have NULL.

**gold_b2b_quality** (new): reason, contracts (count), run_id, created_at.

**forecast_accuracy** (existing): unchanged. Backtest comparison goes to MLflow metrics: `wape_retail_only`, `wape_with_b2b`, and the same two for the groups `no_contract_stores` and `contract_stores`.

## Rules

- daily_units(contract, day) = monthly_value / avg_price(category) / days_in_month(day), for day >= start_date, else 0.
- Several contracts for one store, category and day add up.
- Product split: b2b_units(store, product, day) = category_units * share(product in store's category units, last 90 days), chain-wide share as fallback; shares sum to 1 per store and category.
- State: a contract contributes while status is won and active; lost, reopened, archived or deleted (existing snapshot filter) stops from the next run.
