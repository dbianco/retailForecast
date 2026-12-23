# Data Model: CI pipeline — tests, linting and bundle validation

**Feature**: `001-ci-pipeline` | **Date**: 2026-12-23 | **Plan**: [plan.md](./plan.md)

This feature adds no runtime tables. It has three entities: the test fixture dataset, the CI checks, and the workspace credential.

---

## 1. Fixture dataset (`tests/fixtures/`)

Test-only CSVs whose columns match what `forecast_lib.build_panel` reads. All dates are fixed, from **2025-01-01** to **2025-04-30** (120 days). Below, `i` is the day index (0 = 2025-01-01, 119 = 2025-04-30).

### `stores.csv` — 2 rows

| column | type | values |
| --- | --- | --- |
| `store_id` | string, PK | `S1`, `S2` |
| `region` | string | `R1`, `R2` |
| `store_format` | string | `Street`, `Mall` |

### `products.csv` — 3 rows

| column | type | values |
| --- | --- | --- |
| `product_id` | string, PK | `P1`, `P2`, `P3` |
| `category` | string | `Food`, `Food`, `Drink` |

### `promotions.csv` — header only

Columns are `promo_id, product_id, region, start_date, end_date, discount_pct`, with no rows, so `discount_pct` is 0 everywhere and promotions don't affect the expected values below.

### `sales.csv` — daily rows for 5 of the 6 store-product pairs

| column | type | rule |
| --- | --- | --- |
| `sale_date` | ISO date | 2025-01-01 … 2025-04-30 |
| `store_id` | FK → stores | |
| `product_id` | FK → products | |
| `units_sold` | int ≥ 0 | `S1/P1`: `i + 1` (strictly increasing, so a lag value tells you which day it came from); other pairs: `(i % 7) + 2` |

**Deliberate gaps**

| Gap | Rows absent | Purpose |
| --- | --- | --- |
| `S2/P3` has no sales at all | all 120 days | A pair that never sold must still be in the grid with 0 units |
| 2025-03-02 (i = 60) missing for every pair | 1 day × 5 pairs | A whole calendar day with no sales is zero-filled |
| `S1/P2` missing 2025-02-10 … 2025-02-12 | 3 rows | A multi-day gap inside one pair |
| `S2/P1` stops after 2025-04-20 | 10 rows (04-21 … 04-30) | A pair that ends early is zero-filled up to the **global** last sale date, not left empty |

**Validation rules**
- No duplicate `(sale_date, store_id, product_id)` rows.
- No negative units or null keys. The fixture tests forecast logic, not data quality, which the generator test covers.
- The global last sale date is 2025-04-30.

### Expected `build_panel` output (with default `end_date`)

| Property | Expected value |
| --- | --- |
| Date range | 2025-01-01 … 2025-05-28 (last sale + `HORIZON` 28) = 148 days |
| Rows | 148 × 2 stores × 3 products = **888**, unique on `(store_id, product_id, sale_date)` |
| History rows (`sale_date ≤ 2025-04-30`) | **720**, all `units_sold` non-null |
| Zero-filled history cells | all 120 days of `S2/P3`; 2025-03-02 for the other 5 pairs; `S1/P2` 02-10…02-12; `S2/P1` 04-21…04-30 → 120 + 5 + 3 + 10 = **138** cells with `units_sold == 0` |
| Forecast rows (`sale_date > 2025-04-30`) | **168** (28 × 6), all `units_sold` NaN |

Fixture units are always ≥ 1 on days that have a row, so every zero in history comes from zero-filling.

### Expected feature values (look-back)

- `lag_28` for `S1/P1` on 2025-04-30 (i = 119) is the units on i = 91, which is **92**.
- `lag_28` for `S1/P1` on 2025-05-28 (the last horizon day, i = 147) is the units on i = 119, which is **120**. So the furthest forecast day still has a defined lag-28 feature.
- Perturbation invariant: for a day `D`, overwriting every target in `(D − 28 days, D]` leaves all `FEATURES` for `D` unchanged. Days checked: 2025-04-30, 2025-05-28, and 2025-01-29 (the first day with `lag_28` defined).

### WAPE and bias cases (no fixture, inline arrays)

| actual | forecast | WAPE | bias | Notes |
| --- | --- | --- | --- | --- |
| `[4, 6]` | `[5, 4]` | 0.3 | −0.1 | under-forecast, bias < 0 |
| `[4, 6]` | `[3, 8]` | 0.3 | +0.1 | over-forecast, bias > 0 |
| `[4, 6]` | `[4, 6]` | 0.0 | 0.0 | perfect |
| `[0, 0]` | `[1, 2]` | `inf` | `inf` | zero actuals: current behaviour, `RuntimeWarning` |
| `[0, 0]` | `[0, 0]` | `nan` | `nan` | zero actuals and zero forecast: current behaviour, `RuntimeWarning` |

---

## 2. Generator output (checked, not committed)

The test runs `src/01_generate_data.py <tmp_dir>` twice. The expected output is the same for any machine, because `SEED = 42` and dates are fixed.

| File set | Expected |
| --- | --- |
| `stores/stores.csv` | 12 rows |
| `products/products.csv` | 40 rows |
| `promotions/promotions.csv` | 192 rows |
| `sales/sales_YYYY_MM.csv` | 23 files (2025-01 … 2026-11), 335,520 rows in total |
| Total CSV files | 26 |
| Bad sales rows | 167 with null `store_id`, 168 with `units_sold < 0`, 335 in total, no overlap |
| Reproducibility | Both runs produce byte-identical files with the same relative paths |

The committed `data/` directory is never written to: the output goes to pytest's `tmp_path`, and the subprocess runs from there.

---

## 3. Check (CI job)

| Field | Values |
| --- | --- |
| `name` | `lint` \| `test` \| `bundle-validate`, which are also the branch-protection required-check names |
| `trigger` | `pull_request` into `main` (opened, synchronize, reopened), `push` to `main` or `nsandrin-clean`, or `workflow_dispatch` |
| `result` | `success` \| `failure` \| `cancelled` (a newer push to the same PR supersedes the run) |
| `timeout` | 5 min per job; 1 min for the pytest step |

**State transitions** (for each PR head commit): `queued → in_progress → success | failure`. `cancelled` happens only through concurrency, when a newer commit replaces the run, and the newer run then reports its own result. A job is **never** skipped (see research R12), so a required check can't pass by being skipped.

---

## 4. Workspace credential

| Field | Storage | Rules |
| --- | --- | --- |
| `DATABRICKS_HOST` | GitHub repository secret | Workspace URL; not sensitive but kept with the token for simplicity |
| `DATABRICKS_TOKEN` | GitHub repository secret | PAT for a dedicated non-admin identity, 90-day lifetime, rotated by a maintainer |

**Rules**
- Exposed only as `env` to the `bundle-validate` validation step. It never appears in `with:` inputs, files, or `echo`.
- Not available to fork or bot PRs, which fail with an explanation (research R12).
- Lifecycle: created → active → expiring (rotate before 90 days) → revoked. An expired or revoked token makes `bundle-validate` fail with the CLI's auth error.
