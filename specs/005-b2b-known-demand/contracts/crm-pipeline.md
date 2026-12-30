# Contract: CRM pipeline tables (F5)

File `src/pipeline/crm_pipeline.sql`. Extends `specs/003-detect-odoo-deletes/contracts/pipeline-tables.md`. Tables and columns not listed are unchanged, as are reconciliation, `deleted_crm_records`, `dim_crm_tag` and `gold_store_b2b_monthly`.

## `bronze_odoo_crm_lead`

`schemaHints` gains `x_b2b_category STRING, x_contract_start STRING, x_contract_end STRING`. Versions extracted before F5 read these as NULL (research R7).

## `silver_crm_opportunities`

New columns, appended after `odoo_write_date` (the last existing column), so the pre-F3 columns stay an unchanged prefix (research R16):

| Column | Type | Expression |
|---|---|---|
| `b2b_category` | STRING | `x_b2b_category` |
| `contract_start_date` | DATE | `CAST(x_contract_start AS DATE)` |
| `contract_end_date` | DATE | `CAST(x_contract_end AS DATE)` |

New expectation (warn only, the row is kept):
```sql
CONSTRAINT contract_dates_ordered EXPECT (contract_end_date IS NULL OR contract_start_date IS NULL OR contract_end_date >= contract_start_date)
```
Comment addition: `b2b_category, contract_start_date, contract_end_date = product category and contract dates entered on the opportunity (Odoo custom fields x_b2b_category, x_contract_start, x_contract_end)`.

## `gold_crm_opportunities`

New columns, appended after `lost_reason`: `b2b_category` STRING, `contract_start_date` DATE, `contract_end_date` DATE and `active` BOOLEAN (from silver). Existing columns, their order and their meanings are unchanged. Comment addition: `Won contracts with a store, b2b_category and contract dates feed the B2B line of gold_demand_forecast`.

## Rules

- `opportunity_name` is never parsed for the category (FR-010).
- A record deleted in Odoo leaves silver and gold through F3, as today (US2-5).
- Dashboard datasets 7–10 read only existing columns and are unaffected.

## Test harness

`tests/pipeline/pipeline_harness.py` translates this file for DuckDB. No new Databricks-only syntax is introduced (a plain `CAST`, no `try_cast`). Test changes (research R16):

- `pipeline_harness.py`: `FIXTURE_TABLES["bronze_odoo_crm_lead"]` gains `x_b2b_category VARCHAR, x_contract_start VARCHAR, x_contract_end VARCHAR` (nullable; existing fixture builders leave them NULL). This alone does **not** keep the F3 tests passing.
- `tests/pipeline/test_crm_deletes.py`: the `outputs()` helper projects each output table onto the column list of the frozen pre-F3 SQL (read from the golden run, in pre-F3 order). Without it, the five golden tests (`test_pre_f3_golden_matches_current_sql`, `test_us1_4_no_snapshot_equals_pre_f3`, `test_us1_3_full_snapshot_removes_nothing`, `test_us1_1_deleted_opportunity_removed`, `test_us2_2_incomplete_snapshot_ignored`) fail on the wider silver and gold rows. No F3 assertion changes.
- `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql`: unchanged (frozen F3 evidence).
- `tests/pipeline/test_crm_b2b_fields.py` (new): asserts each output table's current columns = pre-F3 columns + exactly the F5 columns above, in order, so the projection cannot hide a dropped or reordered column; plus the F5 column, expectation and delete-propagation checks.
