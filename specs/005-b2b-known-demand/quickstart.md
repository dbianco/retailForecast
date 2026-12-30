# Quickstart: validating B2B known demand (F5)

**Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Contracts**: [contracts/](./contracts/)

A validation guide, not implementation. §1–§2 run offline in CI. §3 is a required manual check against a local Odoo and the Databricks workspace, run by the operator after implementation. Until every §3 check is PASS, report F5 as "offline-verified, Odoo/Databricks verification pending". Evidence goes to `specs/005-b2b-known-demand/verification/` (created by that task, not by this plan).

## 1. Offline checks (CI, no Databricks, no Odoo)

Prerequisites: Python 3.11 and `pip install -r requirements-test.txt` (no new dependency).

```sh
ruff check .
sqlfluff lint src
pytest -q --durations=5
```

Expected: all green. The existing F1–F4 tests pass. All keep their assertions; the only edit to an existing test file is the `outputs()` helper in `tests/pipeline/test_crm_deletes.py`, which projects the F3 golden comparison onto the pre-F3 columns (research R16), plus the new bronze fixture columns in `tests/pipeline/pipeline_harness.py`. `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql` is unchanged. The new tests add at most about 5 s, and the CI test job stays within F1's budget (SC-007).

## 2. Scenario → test map

| Scenario / requirement | Test (file: intent) |
|---|---|
| US1-1, FR-001 | `tests/test_b2b.py`: one contract, a known price, units = V / P / days_in_month on each active day |
| US1-5, FR-001 | mid-month start; month boundary (Nov → Dec); February 2028 (29 days) and 2027 (28); the full-month unrounded sum = V / P |
| Edge: several contracts | two contracts for the same store and category add up before rounding |
| US1-3 | start after the window end, end before the window start → no rows, counted `not_in_window` |
| FR-003 | start missing → close date, `start_defaulted` = 1; start < close → clamped, `start_clamped` = 1 |
| FR-004, edge cases | one test per exclusion reason in `B2B_EXCLUSION_REASONS`; counts sum to the input rows |
| FR-002, edge: no price | realized price over 28 days; rows after `price_end` ignored; list-price fallback; `missing` → `no_price` |
| FR-015 | values rounded to 1 decimal; no row with 0 after rounding |
| FR-014, US1 AC1 | `prepare_contracts` + `b2b_known_units` on the production window with no `cutoff`: a contract whose `closed_date` is after the last sales day (= `price_end`) and whose start is inside the horizon is `used` and contributes units from its start; it is not counted `after_cutoff` |
| US3-1, FR-018 (no leakage) | `cutoff` given → contracts closed after it are `after_cutoff`; prices use only rows ≤ cutoff |
| US1-2, SC-001 | the total for (store, category, day) with B2B − without = B2B units (≤ 0.1); other keys identical |
| US1-4, SC-003, FR-011 | retail rows from the fixture model are identical with and without B2B input; `FEATURES` unchanged (literal assert) |
| US3-3, SC-002 | `b2b_backtest_comparison` on fixture test rows with a contract for S1 only: S2's group `with == without` exactly |
| FR-012, FR-017 | `b2b_forecast_rows`: `product_id` None, `demand_type` 'b2b', `discount_pct` NaN, the same column order as the retail frame; with F4 columns present, p10 = p90 = units |
| R6, FR-009 | `tests/odoo/`: missing `x_*` field → `MissingOdooFields` before any `search_read`, no file, no state write; empty selection or date → `null` |
| R5, FR-008 | `tests/odoo/`: `ensure_b2b_fields` idempotent on a fake client; the first opportunities' name, value and stage match the pre-F5 seed sequence |
| FR-010, US2-5 | `tests/pipeline/test_crm_b2b_fields.py` (DuckDB harness): silver and gold expose the three columns and `active`; the warn-only expectation flags end < start; a deleted won opportunity leaves gold; guard: current columns = pre-F3 columns + exactly the F5 columns, in order (R16) |
| R16, F3 non-regression | `tests/pipeline/test_crm_deletes.py` with the projected `outputs()` helper: every F3 test passes with its assertions unchanged against the unchanged frozen `crm_pipeline_pre_f3.sql` |

## 3. Manual verification (operator; local Odoo and Databricks)

Prerequisites: local Odoo 19 Community from `odoo/docker-compose.yml` with a **fresh** database; `ODOO_URL`, `ODOO_DB` and `ODOO_API_KEY` set (never committed); Databricks Free Edition with the bundle deployed as in the README.

| # | Check | Expected |
|---|---|---|
| V-O1 | `python odoo/seed_odoo_crm.py` on the fresh database; open a won opportunity in the Odoo UI | Fields and view created through the API with no module; the "B2B contract" group shows category, start and end; the seed prints the guarantee counts (R5). If field creation is refused, stop and apply the R4 fallback decision with the coordinator |
| V-O2 | `python odoo/odoo_extract.py --volume …`, then a pipeline update; then the SQL below | 100% of opportunities have `b2b_category` matching the name; 100% of won have `contract_start_date ≥ closed_date` (SC-004, US2-1); at least one contract starts inside the horizon; S07 has none active (US2-2) |
| V-O3 | Edit one opportunity's category and end date in Odoo; incremental extract; pipeline | Gold shows the new values (US2-3); watermark moved once |
| V-O4 | Backfill rehearsal on a pre-F5 copy: `seed_odoo_crm.py --fields-only`, then `odoo_extract.py --full --volume …` | Every model's watermark ≥ its previous value, **unless** the record that held the previous maximum `write_date` was deleted in Odoo, in which case a lower value is accepted (the next incremental run only re-reads more; research R7 known limit; record which case applied); the next incremental run misses no change; `crm_reconcile_snapshot_status` shows no held-back snapshot caused by the run (R7) |
| V-O5 | Delete one won opportunity with an active contract in Odoo; `--reconcile`; pipeline; forecast | It disappears from gold, and its B2B units disappear from the forecast (US2-5) |
| V-F1 | Run `src/04_demand_forecast.py` | Run succeeds; printed exclusion counts; MLflow `backtest` run has every `b2b_*` metric and the `b2b_actuals_note` tag (FR-018, FR-019) |
| V-F2 | Table invariants (SQL below) | All zero-violation counts are 0; 13,440 retail rows; B2B rows ≤ 1,680; one distinct value per version or run-id column |
| V-F3 | With vs without: keep `CREATE TABLE workspace.retail_demo.gold_demand_forecast_f5_baseline AS SELECT * FROM workspace.retail_demo.gold_demand_forecast` before the F5 run, compare after, drop it once recorded | Retail rows: 0 differences in `forecast_units` (SC-003). For stores with contracts: total − retail = B2B units per (store, category, day). Print the B2B share of the total per store for the plausibility review (R5 scale note) |
| V-F4 | `b2b_wape_without_contracts_with` vs `…_without` in MLflow | Equal (SC-002) |
| V-C1 | Run datasets 5 and 6 and the Genie sample questions | Every dataset returns results; dataset 5 shows three series; dataset 6 returns 20 rows identical to the baseline; the new Genie question answers with retail + B2B for Household at S05 (SC-005, US4) |
| V-D1 | Time a reviewer finding the conversion rule and the Odoo decision in the README | Under 2 minutes (SC-006) |

V-O2 query:
```sql
SELECT
  COUNT(*) AS opportunities,
  COUNT_IF(b2b_category IS NULL OR opportunity_name NOT LIKE CONCAT('%: ', b2b_category, ' monthly supply')) AS category_mismatch,
  COUNT_IF(status = 'won' AND (contract_start_date IS NULL OR contract_start_date < closed_date)) AS won_bad_start,
  COUNT_IF(status = 'won' AND contract_start_date BETWEEN DATE'2026-12-01' AND DATE'2026-12-28') AS starts_in_horizon,
  COUNT_IF(status = 'won' AND store_id = 'S07'
           AND contract_start_date <= DATE'2026-12-28'
           AND (contract_end_date IS NULL OR contract_end_date >= DATE'2026-10-01')) AS s07_active
FROM workspace.retail_demo.gold_crm_opportunities;
```
Expected: `category_mismatch` = 0, `won_bad_start` = 0, `starts_in_horizon` ≥ 1, `s07_active` = 0.

V-F2 query (drop the F4 columns if F4 has not landed):
```sql
SELECT
  COUNT_IF(demand_type = 'retail') AS retail_rows,
  COUNT_IF(demand_type = 'b2b') AS b2b_rows,
  COUNT_IF(demand_type NOT IN ('retail', 'b2b') OR demand_type IS NULL) AS bad_type,
  COUNT_IF((product_id IS NULL) <> (demand_type = 'b2b')) AS product_marker_violations,
  COUNT_IF(demand_type = 'b2b' AND (forecast_units <= 0 OR forecast_p10 <> forecast_units OR forecast_p90 <> forecast_units)) AS b2b_value_violations,
  COUNT_IF(NOT (forecast_p10 >= 0 AND forecast_p10 <= forecast_units AND forecast_units <= forecast_p90)) AS order_violations,
  COUNT(DISTINCT model_set_run_id) AS run_ids,
  COUNT(DISTINCT model_version) AS v_point,
  COUNT(DISTINCT model_version_p10) AS v_p10,
  COUNT(DISTINCT model_version_p90) AS v_p90
FROM workspace.retail_demo.gold_demand_forecast;
```
Expected: `retail_rows` = 13,440, `b2b_rows` between 1 and 1,680, every violation count 0, and every distinct count 1. Uniqueness: `SELECT sale_date, store_id, category, COUNT(*) FROM … WHERE demand_type = 'b2b' GROUP BY ALL HAVING COUNT(*) > 1` returns no rows.
