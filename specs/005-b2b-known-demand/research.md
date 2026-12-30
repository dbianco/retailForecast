# Research: B2B contracts as known future demand (F5)

**Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

Inputs: `docs/plan.md` F5; the local code on `nsandrin-clean` (`odoo/seed_odoo_crm.py`, `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, `src/pipeline/retail_pipeline.sql`, `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md`, `tests/pipeline/pipeline_harness.py`, `tests/pipeline/test_crm_deletes.py`, `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql`, `tests/odoo/conftest.py`); and the accepted designs F2 (`specs/002-reliable-odoo-extractor`), F3 (`specs/003-detect-odoo-deletes`) and F4 (`specs/004-forecast-prediction-intervals`). F4 is a design dependency: its contracts are accepted, but its code is not in `src/` yet. None of these inputs is modified.

The spec has no `[NEEDS CLARIFICATION]` marker. Each decision below says which requirement or specify-review warning (`reviews/specify-review.md`, W1–W6 in file order) it settles. R16 settles the blocking finding of `reviews/plan-review.md` (F3 golden tests).

---

## R1. Additive known demand, not a model input (FR-011; W1, W6)

**Decision**: `b2b_known_units` is a deterministic series per store, category and day, computed in `forecast_lib.py` and **added next to** the retail model output as separate B2B rows. It is not a column in `FEATURES`. The retail models (point, and per F4 the p10 and p90 models) keep the same features, loss and training rows.

**Rationale**:
- Historical retail sales hold no B2B deliveries (the generator does not simulate them). As a model input, `b2b_known_units` would be non-zero in training while the target never responds to it. The model would learn "no effect" or noise, never the "+ daily units" that F5's acceptance criterion asks for ("higher ... by roughly the contract's daily units").
- An additive line meets that criterion exactly, by construction, and keeps SC-003 (retail rows unchanged) and SC-002 (stores without contracts unchanged) true by design, not by luck.
- It also keeps F4's guarantees on retail rows intact (`forecast_units` unchanged, the same three models and registry entries).

**How the plan wording maps**: `docs/plan.md` asks for a "new feature `b2b_known_units` ... in `forecast_lib.py`". In this design it is a *known-demand feature*: a library function with that name whose output is a forecast component. It is not a regressor input. "Backtest comparing the forecast with and without the B2B feature" is met by R11, which compares retail-only with retail plus B2B.

**Alternatives considered**:
- *Model input* (add the column to `FEATURES`): rejected for the reason above. FR-011 would also require proving that stores without contracts do not change, which a re-trained tree model does not guarantee: any new column can change the split order and every prediction.
- *Post-hoc multiplier on the retail forecast*: rejected. It has no basis in the contract value and it changes retail rows.

**Clarify status (W1, W6)**: the spec lists this default for `/speckit-clarify`. The plan adopts it as the design. If clarify reverses it, R1, R9, R11, FR-011–FR-013, FR-017, SC-001 and SC-003 must be reworked. This is recorded in plan.md under "Open confirmations".

## R2. Conversion rule and active days (FR-001, FR-003, FR-015)

**Decision**: for a contract *k* with monthly value `V_k`, category `c_k`, close date `close_k`, start `start_k` (structured) and optional end `end_k`:

- `effective_start_k = max(coalesce(start_k, close_k), close_k)`. A missing start defaults to the close date, and a start before the close date is clamped to it. Both cases are counted (R12).
- `effective_end_k = end_k`, or open-ended if missing.
- For each day `d` in the window `[window_start, window_end]` (production: last sales day + 1 … + 28; backtest: cutoff + 1 … cutoff + 28) with `effective_start_k ≤ d ≤ effective_end_k`:
  `units_k(d) = V_k / P(c_k) / days_in_month(d)`.
- `b2b_known_units(s, c, d) = Σ_k units_k(d)` over contracts with store `s` and category `c`, summed **unrounded**, then rounded to one decimal. A row is kept only if the rounded value is > 0 (FR-015).

**Rationale**: this is `docs/plan.md`'s rule ("monthly value ÷ average price ÷ days in the month, starting on the close date"), with the spec's structured start date. `days_in_month(d)` is the length of `d`'s own month, so a full calendar month adds up to `V / P` (US1-5). February uses 28 or 29 days. Summing before rounding keeps SC-001's 0.1 tolerance when there are several contracts.

**Alternatives considered**: a 30-day month (rejected: the plan and the spec say days in the month); pro-rating the first month by the remaining days only (rejected: same as the chosen rule, written differently).

## R3. Category average price (FR-002)

**Decision**: `P(c) = Σ net_revenue / Σ units_sold` over `silver_sales` rows of category `c`, all stores, for the 28 days ending on the last day of actuals before the window (production: last sales day; backtest: the cutoff). If the category has no units in that window, `P(c) = mean(dim_product.unit_price)` over the category's products (list price). If both are missing, or `P(c) ≤ 0`, contracts for `c` are excluded with reason `no_price`. The window bounds, the price per category and its source (`realized` or `list`) are logged with the run (R11, [contracts/mlflow-tracking.md](./contracts/mlflow-tracking.md)).

**Rationale**: realized net price matches how revenue is defined across the repo (net of discount) and moves with promotions and inflation. 28 days matches `HORIZON` and the backtest window. All stores, because a contract's units are not tied to one store's price mix. The list-price fallback uses `dim_product.unit_price`, which `retail_pipeline.sql` already publishes.

**Notebook input change**: today the notebook reads only `sale_date, store_id, product_id, units_sold` from `silver_sales`. F5 also reads `net_revenue`, and `unit_price` from `dim_product` (already loaded). Panel building is unchanged.

**Alternatives considered**: list price only (rejected: ignores discounts, overstates units); per-store price (rejected: thin data per store and category, and the spec fixes all stores); a longer window (kept as a clarify default; the constant `B2B_PRICE_WINDOW_DAYS = 28` makes it a one-line change).

## R4. Odoo representation of category, start and end (FR-006, FR-007; W4)

This is the design decision record that F5's acceptance criterion asks for. The README gets a short version (FR-021, SC-006).

**Options considered for the category**:

| Option | Community, no module? | Through JSON-2 API? | One value, validated? | Extractor change | Verdict |
|---|---|---|---|---|---|
| A. CRM tag "Category: Dairy" on `tag_ids` | yes | yes | no: 0 or several tags possible, free-text names, mixed with store tags | none (tags already extracted) | rejected as primary |
| B. Product line (quotation lines) | needs the Sales app; a product catalogue mirrored in Odoo | yes | no: several lines per deal | new models (`sale.order`, `sale.order.line`, `product.*`) | rejected: heavy, and mixed-category deals are out of scope |
| C. Custom field `x_b2b_category`, selection of the 5 categories | yes (manual field) | yes | yes: exactly one value from a fixed list | add the field to `crm.lead` | **chosen** |
| D. Custom Odoo module adding the same fields | yes | yes | yes | same as C | rejected (see below) |

**Options for the dates**: Odoo Community `crm.lead` has no contract start, end or term field. `date_deadline` is the *expected closing* date and `date_closed` the decision date. Reusing either would change existing meanings that `gold_crm_opportunities` and dataset 9 (`days_to_close`) rely on. A tag cannot hold a date. So the dates need custom fields either way: `x_contract_start` (date) and `x_contract_end` (date, optional; last active day).

**End date vs term in months (W4)**: an end date, not a term. The pipeline and the library compare dates directly, with no month arithmetic, and "ended before the horizon" is a plain comparison. A salesperson with a 12-month term enters the end date. The end date is optional in Odoo (an ongoing contract has none) but **required in the seed** for most contracts, so FR-008 and SC-002 hold (R5). It flows through the extractor, the pipeline and the library like the other two fields (W4 resolved).

**Decision**: three **manual custom fields** on `crm.lead`, created through the ORM API (`ir.model.fields`, `state = 'manual'`, names prefixed `x_`), plus one **inherited form view** created the same way (`ir.ui.view` with `inherit_id` = the CRM lead form) so salespeople can enter them:

| Field | Type | Values | Required |
|---|---|---|---|
| `x_b2b_category` | selection | keys = labels = `Beverages`, `Snacks`, `Dairy`, `Household`, `Personal Care` (the `dim_product.category` values) | no in Odoo; set by the seed on every opportunity |
| `x_contract_start` | date | first day the customer takes deliveries | no; seed sets it on every won opportunity |
| `x_contract_end` | date | last day of deliveries; empty = ongoing | no |

Selection keys equal the catalogue names, so no mapping table is needed. A category missing from the product catalogue is excluded with a counted reason (R12).

**Why no custom module (FR-007)**: manual fields and inherited views are standard Odoo Community features (Settings → Technical → Fields/Views, no Studio and no Enterprise). They are created through the same JSON-2 API the seed script already uses, by the same admin API key. They are stored in the database, so a fresh reseed recreates them (R5). A module would add an addons path and a mount to `odoo/docker-compose.yml`, an install step, a manifest and version upkeep across Odoo upgrades. All of that is for three fields that need no Python logic. The cost of the chosen route: field definitions live in the seed script (`ensure_b2b_fields`), not in a versioned module. That is acceptable for a demo whose Odoo database is created by that script. A production rollout with many custom fields would move to a module.

**Fallback if the API refuses manual field creation** (to be confirmed in quickstart V-O1 against Odoo 19 Community): option A (a "Category: <name>" tag) for the category, with the pipeline parsing it like store tags today and excluding opportunities with zero or several category tags. The dates have no fallback without custom fields, so a refusal is escalated rather than worked around.

## R5. Seed script changes (FR-008; W4)

**Decision**:
- `ensure_b2b_fields(odoo)` creates the three fields and the inherited view if they do not exist (idempotent: looks up `ir.model.fields` by model and name first). `main()` calls it before creating opportunities. A new flag `--fields-only` runs just that step on an existing database, which is the rollout path for a database seeded before F5 (R7).
- Every opportunity gets `x_b2b_category = category`, the same variable already used to build its name, so name and field agree by construction (US2-1).
- Every won opportunity gets `x_contract_start` and, except ongoing contracts, `x_contract_end`, drawn from a **second generator** `rng_contract = np.random.default_rng([SEED, 5])`. The existing `rng` draws stay in the same order, so names, values, stages, dates and won/lost counts are identical to today's seed (reproducible, FR-008).
- Start: 50% on the close date, 50% on the first day of the following month. Term: 3, 6, 12 or 24 months (probabilities 0.2, 0.3, 0.35, 0.15), with end = start + term − 1 day; 15% of contracts are ongoing (no end).
- **Guaranteed cases** (FR-008, US2-2, SC-002), deterministic rules in the seed and documented in its docstring:
  - *Starts inside the horizon*: wins closed in November 2026 with the "first of next month" rule start on 2026-12-01. The seed asserts that at least one such contract exists. If none were drawn, the latest November win **at a store other than `NO_ACTIVE_B2B_STORE`** gets that start (its end is recomputed from its drawn term). S07 contracts are never chosen by this fallback.
  - *Ended before the horizon*: terms of 3–6 months on 2025 wins produce these naturally. The seed asserts that at least one exists.
  - *A store with no contract active during the backtest window and the horizon*: `NO_ACTIVE_B2B_STORE = "S07"` (Santa Fe Puerto). Both clauses are keyed on the same date, the contract's **drawn start** (after the close-date / first-of-next-month draw), compared with `NO_ACTIVE_B2B_FROM = 2026-10-01`:
    - drawn start < 2026-10-01 → start kept; end = min(drawn end, 2026-09-30), and an "ongoing" draw becomes end = 2026-09-30;
    - drawn start ≥ 2026-10-01 → start = `LATE_START` (2027-01-01, "starts next year", which also covers US1-3) and end = `LATE_START` + drawn term − 1 day, ignoring an "ongoing" draw.

    The two cases cover every S07 contract (a September close drawing an October start falls in the second). Every won contract makes the same `rng_contract` draws in the same order whatever its store, so the S07 override changes no other contract. Order of application: draws → horizon-start fallback (S07 excluded) → S07 override → guarantee asserts. S07 therefore never has an ongoing contract or one active on any day from 2026-10-01 to the horizon end.
- The summary line also prints contracts active in the horizon and stores without one.

**Rationale**: a separate generator is the only way to add random draws without shifting every later draw of the existing `rng`. A named carve-out store gives SC-002 a stable comparison group across reseeds.

**Scale note**: with ~280 won contracts and the term mix above, several contracts per store are active in December, and B2B units can be a visible share of a store's category forecast. Quickstart V-F3 prints the B2B share per store so a reviewer can judge whether the demo values are plausible. The term mix is a seed constant if it needs tuning.

## R6. Extractor changes and F2/F3 guarantees (FR-009)

**Decision**:
- Add `x_b2b_category`, `x_contract_start` and `x_contract_end` to `MODELS["crm.lead"]` fields. `normalize` already maps `False` to `None` for non-boolean types, so an empty selection or date becomes JSON `null`. Dates come back as `YYYY-MM-DD` strings.
- **Preflight in `extract_model`**: it already calls `fields_get(model)`. If any requested field is missing, it raises a clear error that names the missing fields and the fix (`python seed_odoo_crm.py --fields-only`). The error is raised before any `search_read`, so no file is written and no watermark moves. It goes through F2's existing failure path (sanitized error, `model_result` with `status: failed`, `run_summary` with `result: failed`, exit 1).
- No new Odoo model is extracted: category, start and end are fields on `crm.lead`.
- **F2** (retries, structured logs, watermark only after a confirmed upload): unchanged code paths. The new fields are plain columns in the same file.
- **F3** (`--reconcile`, `--approve-snapshot`): `read_ids` uses only `MODELS[model][0]` (the domain), which is unchanged. Snapshot files, approvals and pipeline reconciliation are untouched. A won contract deleted in Odoo is removed from `silver_crm_opportunities` by F3 and so stops contributing B2B units (US2-5), with no F5-specific code.

**Alternatives considered**: requesting the fields only when they exist (silently extracting nulls). Rejected: it hides a mis-configured Odoo, and the forecast would quietly lose every contract.

## R7. Backfill of existing lakehouse data (edge case spec line 103; W5)

**Situation**: on an Odoo database seeded before F5, creating the manual fields does **not** change any record's `write_date`. Until someone edits an opportunity, it has empty values in Odoo, and its latest bronze version has no `x_*` columns at all.

**Decision**: the rollout is a fixed sequence, documented in the README and in quickstart V-O3:
1. Deploy the extractor and the pipeline changes.
2. `python seed_odoo_crm.py --fields-only` on the existing database (creates the fields and the view, writes no records).
3. Salespeople, or a one-off script for the demo, fill the category, start and end on won opportunities. Each edit moves `write_date`, so the next normal incremental run picks it up.
4. Run **one** `python odoo_extract.py --full --volume …` so every current opportunity has a bronze version that carries the new columns, even records nobody edited.

For the demo itself (fresh database, `seed_odoo_crm.py` then the extractor), no backfill is needed: the first extract already carries the fields.

**Why F2 still holds**: `--full` is F2's documented option ("ignore watermarks in requests, extract everything"). Its watermark rule is unchanged: a model's watermark moves only after its file is uploaded, to the largest `write_date` in the rows just read (`new_watermark` in `odoo/odoo_extract.py`, which does not compare with the previous value). Models with no rows keep their watermark. No state file is edited by hand and no watermark is reset.

**Known limit (no F2 change)**: after `--full`, a model's watermark is ≥ its previous value **unless the record that held the previous maximum `write_date` has since been deleted in Odoo** (the case F3 handles). Then the `--full` maximum can be lower and the watermark moves back. The effect is harmless: the next incremental run re-reads a few more records (its `write_date >=` filter starts earlier), and the pipeline's latest-version dedupe keeps the results identical. No record is skipped, because a lower watermark only widens the next read. F5 does not change F2 code for this; quickstart V-O4 checks the weaker statement.

**Why F3 still holds**: `--full` never touches id snapshots or approvals. Re-extracted versions carry the same ids. The pipeline's `crm_lead_latest` picks the newest version by `write_date`, then `_extracted_at`, so the full-extract copy wins ties and old versions stay as history.

**Pipeline side**: `read_files` with JSON schema inference adds the new columns to `bronze_odoo_crm_lead` through schema evolution. The plan adds `x_contract_start STRING, x_contract_end STRING, x_b2b_category STRING` to its `schemaHints`, so the types are fixed even before the first file with values arrives. Older versions read the columns as NULL, which is also their true value in Odoo.

**Alternatives considered**: a watermark reset in the state file (rejected: a hand edit of F2 state, and the same effect as `--full` with more risk); a reseed of a fresh database (rejected: new ids, which F3 would then treat as mass deletions held back by the removal-share safeguard).

## R8. CRM pipeline columns (FR-010)

**Decision**:
- `bronze_odoo_crm_lead`: schema hints for the three new fields (R7).
- `silver_crm_opportunities`: adds `b2b_category` (from `x_b2b_category`), `contract_start_date` (`CAST(x_contract_start AS DATE)`) and `contract_end_date` (`CAST(x_contract_end AS DATE)`). Existing columns are unchanged. New expectation `contract_dates_ordered EXPECT (contract_end_date IS NULL OR contract_start_date IS NULL OR contract_end_date >= contract_start_date)`, **warn only** (no `ON VIOLATION`), so a bad record stays visible and the library excludes it with reason `end_before_start`.
- `gold_crm_opportunities`: adds `b2b_category`, `contract_start_date`, `contract_end_date` and `active`. `active` is needed so the forecast can drop archived records (spec edge case). Existing columns keep their names and meanings.
- The opportunity name is never parsed for the category (FR-010).
- `gold_store_b2b_monthly`, `deleted_crm_records` and the reconciliation views are unchanged.

The exact column list is in [contracts/crm-pipeline.md](./contracts/crm-pipeline.md).

## R9. B2B rows in `gold_demand_forecast` and reconciliation with F4 (FR-012, FR-013, FR-017; W2)

F4's accepted contract (`specs/004-forecast-prediction-intervals/contracts/gold-demand-forecast.md`) defines the table as store × product × day, with `product_id` unchanged, no NULL in `forecast_units`, `forecast_p10` and `forecast_p90`, and one distinct `model_set_run_id`, `model_version`, `model_version_p10` and `model_version_p90` across all rows. F5 extends that contract and does not edit it. The extension lives in [contracts/gold-demand-forecast.md](./contracts/gold-demand-forecast.md).

**Decision**, column by column for B2B rows:

| Column | Retail row | B2B row | Why |
|---|---|---|---|
| `demand_type` (**new**, STRING, NOT NULL) | `'retail'` | `'b2b'` | explicit marker (FR-012); placed right after `region` |
| `product_id` | product | **NULL** | the B2B row has no product (spec Assumptions). NULL, not a sentinel: a sentinel such as `'B2B'` would join to nothing in `dim_product` yet be counted as a product by `COUNT(DISTINCT product_id)` and by Genie |
| `category` | product's category | contract category | |
| `region` | store's region | store's region | |
| `discount_pct` | planned discount | **NULL** | no promotion applies to contract deliveries; NULL keeps averages of discount over retail rows unbiased |
| `forecast_units` | point forecast (unchanged) | B2B units, 1 decimal, > 0 | |
| `forecast_p10`, `forecast_p90` (F4) | unchanged | **= `forecast_units`** | contracted demand treated as certain (FR-017); F4's `0 ≤ p10 ≤ units ≤ p90` and no-NULL hold |
| `model_version`, `model_version_p10`, `model_version_p90`, `model_set_run_id` (F4) | the run's values | **the same values as the retail rows of that run** | F4's "one distinct value per column" holds unchanged; read as "the run that wrote this table". `demand_type = 'b2b'` says the units are not model output |
| `created_at` | run time | same | |

**F4 guarantees, restated for F5**:
- Order invariant and no NULL in the three forecast columns: **unchanged, all rows**.
- One distinct value per version column and run id: **unchanged, all rows**.
- `forecast_units` equal to a run without F4/F5: **retail rows** (`demand_type = 'retail'`).
- Row count: F4's V2 expects 13,440 rows. With F5 that is the count of **retail rows**. B2B rows add at most stores × categories × 28 = 1,680.
- `product_id` is NULL exactly on B2B rows. The pair (`sale_date`, `store_id`, `product_id`) is unique on retail rows, and (`sale_date`, `store_id`, `category`) is unique on B2B rows.

**Before F4 lands** (R13): the same rules apply to the columns that exist (`forecast_units`, `model_version`). The F4 columns are added by F4, and FR-017 then fills `p10 = p90 = units` on B2B rows.

**Totals** (FR-013): total demand for (store, category, day) = `SUM(forecast_units)` over both row types with that store, category and day. The same holds for `forecast_p10` and `forecast_p90`. The table comment says so ([contracts/gold-demand-forecast.md](./contracts/gold-demand-forecast.md)).

**Alternatives considered**:
- *Separate table `gold_b2b_known_demand`*: rejected. `docs/plan.md` asks for "a separate B2B line in `gold_demand_forecast`", and one table lets a single `SUM` give the total.
- *Allocate B2B units to products* (keeps the grain): rejected by the spec (category level only), and it needs a product-mix assumption.
- *B2B columns on retail rows*: rejected. They would repeat category-level units on each of 8 product rows, so summing would multiply them.
- *NULL version and run-id columns on B2B rows*: rejected. It would break F4 consumers that read the version from any row, with no gain over `demand_type`.

## R10. Consumers (FR-020, FR-021; W2)

**Decision**, with one documented choice per consumer:

| Consumer | Today | Choice with F5 | Change |
|---|---|---|---|
| Dataset 5 `actual_and_forecast_weekly` | sums every forecast row by week and category | **retail and B2B as separate series**: `'forecast'` = retail rows only (comparable with retail actuals and F4's band), plus new series `'b2b_contracts'` = B2B rows. Total = the two lines added | `WHERE demand_type = 'retail'` on the forecast branch; new third branch; header comment |
| Dataset 6 `forecast_watchlist` | inner join on `store_id, product_id` | **retail only**: a per-product watchlist joined to `forecast_accuracy`. B2B rows have no product and no backtest error | explicit `WHERE demand_type = 'retail'` in the subquery, so the exclusion is stated, not a side effect of the NULL join; header comment |
| Datasets 1–4, 7–10 | do not read the forecast table | unchanged | none |
| Genie | forecast row in the data table; one instruction bullet | **retail plus B2B for store and category totals; retail only for product questions** | table description, instruction bullet (including that units, unlike revenue, may be added across retail and B2B rows), one new sample question |
| README | | describes the B2B line, the rule, the Odoo decision and the backtest comparison | Demand forecast section, dashboard row, Genie paragraph |

Wording is in [contracts/consumers.md](./contracts/consumers.md). It is written as a delta on F4's `consumers.md`, so it applies whichever feature lands first.

**Genie conflict avoided**: the existing instruction "Retail revenue and B2B contract value ... never add them together" is about money. The new bullet states that forecast **units** in `gold_demand_forecast` are meant to be added across `demand_type` for totals, so Genie does not apply the money rule to units.

## R11. Backtest comparison (FR-018, FR-019; US3)

**Decision**:
Signatures in this section, R12 and R13 follow [contracts/forecast-lib.md](./contracts/forecast-lib.md), which is authoritative if they ever differ.

- After the existing retail backtest (and F4's interval metrics), the notebook computes, for the test window `cutoff + 1 … cutoff + 28`:
  - `prices_at_cutoff = category_prices(sales, products, price_end=cutoff)` (the 28 days ending on the cutoff, R3);
  - `contracts_at_cutoff, counts = prepare_contracts(opportunities, stores, prices_at_cutoff, window_start, window_end, cutoff=cutoff)`;
  - `b2b = b2b_known_units(contracts_at_cutoff, window_start, window_end)`.
- `cutoff` makes `prepare_contracts` count contracts with `closed_date > cutoff` as `after_cutoff` (no leakage). The other exclusion rules are the same as for the forecast window.
- `b2b_backtest_comparison(test, b2b, pred_col="forecast")` compares at the **store × category × day** grain:
  - `actual` = Σ retail `units_sold`
  - `without` = Σ retail `forecast`
  - `with` = `without` + B2B units (0 where there is no B2B row)
  - It returns WAPE and bias for `with` and `without` on three groups: `all`, `with_contracts` and `without_contracts`.
  - **Group definition (single source; data-model.md §7, mlflow-tracking.md and forecast-lib.md refer to it)**: `with_contracts` = stores with at least one row in `b2b`, i.e. at least one (category, day) of the test window with rounded B2B units > 0 (FR-015). `without_contracts` = every other store. A store whose only active contract rounds to 0 units on every day is therefore in `without_contracts`; that keeps the group computable from `b2b` alone and keeps `with == without` exact on it (SC-002).
- Metrics are logged in the **same `backtest` run** as `b2b_wape_{group}_{with|without}` and `b2b_bias_{group}_{with|without}`, plus counts (contracts used, excluded per reason, stores per group) and the run tag `b2b_actuals_note` (FR-019 text). Names are in [contracts/mlflow-tracking.md](./contracts/mlflow-tracking.md).
- The existing metrics (`wape`, `bias`, …, at store × product × day) keep their names and values (SC-003).

**Rationale**:
- Store × category × day is the finest grain where both lines exist.
- For stores without active contracts, B2B units are exactly 0, so `with == without` holds bit for bit (SC-002, US3-3). That equality is also unit-tested.
- Retail actuals hold no B2B deliveries, so for stores with contracts `with` shows over-forecast equal to the B2B units. FR-019 requires the printed and tagged note to say so.

**Leakage limit, documented**: the lakehouse keeps the *current* state of each opportunity. A contract won before the cutoff and later marked lost, or deleted, is excluded from the backtest even though it was known at the cutoff. Reconstructing past states from bronze versions is out of scope. The effect is to under-count contracts in the backtest, never to leak future ones.

## R12. Exclusion reasons and failure handling (FR-004, FR-016)

**Decision**: `prepare_contracts(opportunities, stores, prices, window_start, window_end, cutoff=None)` ([contracts/forecast-lib.md](./contracts/forecast-lib.md)) returns the usable contracts and a count per reason. The set of known categories is `prices.category` (one row per `dim_product` category, R3), so no separate `categories` argument is needed. Reasons are checked in this order, and each contract is counted once:

| Reason | Rule |
|---|---|
| `not_won` | status ≠ `won` or `active` is false (not counted in "excluded won contracts"; reported separately) |
| `after_cutoff` | backtest only: `closed_date > cutoff` |
| `no_store` | `store_id` NULL |
| `unknown_store` | `store_id` not in the store dimension |
| `no_category` | `b2b_category` NULL |
| `unknown_category` | not a `dim_product` category |
| `no_value` | `expected_revenue` NULL or ≤ 0 |
| `no_price` | no positive price for the category (R3) |
| `end_before_start` | `contract_end_date < effective_start` |
| `not_in_window` | effective active days do not overlap the window (start after the window end, or end before the window start). Not an error; reported for information |

Two more counts are kept: `start_defaulted` (start missing, close date used) and `start_clamped` (start before close). These contracts still contribute. All counts are printed and logged ([contracts/mlflow-tracking.md](./contracts/mlflow-tracking.md)).

**Failure order (FR-016)**: B2B units for the forecast window are computed in a new notebook step **right after loading data, before the backtest and before any model is registered**. An exception there stops the notebook, with no registry change and no table write. The final write is a single `overwrite` of the union of retail and B2B rows, so readers never see one part without the other. This is stricter than F4's R13 order (train → register → aliases → write). It adds nothing between F4's alias move and the write that could fail on B2B input.

**Empty B2B result** (no contracts in the window) is **not** a failure: the table holds only retail rows, and the counts show why.

## R13. Building F5 before or after F4

**Decision**: tasks are written so F5 works on today's notebook, which has the point model only:
- Library functions take and return plain frames with `forecast_units`. A helper `b2b_forecast_rows(b2b, stores, retail_columns, run_values)` ([contracts/forecast-lib.md](./contracts/forecast-lib.md)) takes `region` from `stores`, adds `forecast_p10` and `forecast_p90` (= units) **only if** those columns are in `retail_columns`, copies whichever version and run-id columns `run_values` holds, and returns exactly `retail_columns` in order.
- If F4 has landed, the B2B rows fill F4's columns as in R9. If not, they carry `forecast_units` and `model_version` only, and FR-017 applies when F4 lands without F5 changes.
- `/speckit-tasks` should order F5 after F4's notebook tasks when both are in progress, to avoid merge conflicts in `04_demand_forecast.py`, and note that either order works functionally.

## R14. Tests and CI budget (FR-022, SC-007)

**Decision**:
- **Library unit tests** in a new `tests/test_b2b.py`, pure pandas on hand-made frames (contracts, sales with `net_revenue`, products with `unit_price`). They cover every FR-022 item. The scenario-to-test map is in [quickstart.md](./quickstart.md).
- **Forecast-level tests** use the existing `features` fixture and a small fixture model to check that retail rows are unchanged and that `with == without` for a store without contracts. The existing fixture CSVs are not changed. B2B inputs are built in the test or in a new `tests/fixtures/b2b_contracts.csv`.
- **Pipeline tests**: the F3 DuckDB harness (`tests/pipeline/pipeline_harness.py`) gets the three new bronze columns in its `FIXTURE_TABLES["bronze_odoo_crm_lead"]` definition, and a new `tests/pipeline/test_crm_b2b_fields.py` checks the silver and gold columns, the warn-only expectation and that a deleted won opportunity disappears from `gold_crm_opportunities`. The F3 golden comparisons in `tests/pipeline/test_crm_deletes.py` need one helper change, decided in R16; with it, every F3 test keeps its assertions and passes. A harness fixture change alone is **not** enough.
- **Extractor tests**, existing: the fake Odoo in `tests/odoo/conftest.py` answers `fields_get` with every field in `odoo_extract.MODELS`, so the new fields are "present" and the preflight passes in all existing F2/F3 extractor tests without change. The only assertion on a requested field list (`test_odoo_extract.py`, `crm.tag`) reads `MODELS` and is unaffected.
- **Extractor tests**: `tests/odoo/test_odoo_extract.py` (or a new file next to it) gets the preflight error and `null` normalisation of empty selection or date fields, using the existing fake client. Seed changes get a test that `ensure_b2b_fields` is idempotent and that the original `rng` sequence is unchanged (same names and values for the first N opportunities), against a fake client.
- Budget: pure pandas plus DuckDB on tiny frames, at most about 5 s added. The CI workflow stays within F1's 5-minute budget, and no workflow change is needed.

## R15. Spec leakage (W3)

**Decision**: the spec is left unchanged: `/speckit-plan` does not edit spec.md, and specs 002–004 were accepted with the same convention. Platform names (Databricks, Odoo Community, WAPE) belong in the plan, which uses them. The operator may reword FR-005, FR-007, FR-018, FR-022 and SC-007 in a later `/speckit-specify` or `/speckit-clarify` pass, and may annotate the checklist item. No design depends on that wording.

## R16. F3 golden-output tests with the new silver/gold columns (plan-review blocker)

**Situation** (checked against the local files): `tests/pipeline/test_crm_deletes.py` defines `outputs(p)` as `{t: p.rows(t) for t in OUTPUT_TABLES}`, and `Pipeline.rows` (`tests/pipeline/pipeline_harness.py`) runs `SELECT * … ORDER BY ALL`. `pre_f3_outputs()` runs the frozen `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql` through the same `outputs()`. Five tests compare current outputs with that golden: `test_pre_f3_golden_matches_current_sql`, `test_us1_4_no_snapshot_equals_pre_f3`, `test_us1_3_full_snapshot_removes_nothing`, `test_us1_1_deleted_opportunity_removed` (filters golden rows by `r[0]`) and the seven-way parametrized `test_us2_2_incomplete_snapshot_ignored`. `full_state()` (used by `assert_run_state` reruns and `test_edge_duplicate_upload_identical`) also calls `outputs()`, but compares the current SQL with itself. With F5, silver rows gain 3 values and gold rows 4, so the five golden tests would fail on tuple width alone.

**Decision**: option (a), **project the pre-F3 column list in `outputs()`**.
- In `test_crm_deletes.py`, `outputs(p)` selects, for each table in `OUTPUT_TABLES`, only the columns the frozen pre-F3 SQL produces, in their pre-F3 order, by passing them to the existing `p.rows(table, columns=…)` parameter. The column lists are **read from the golden pipeline** (`SELECT * … LIMIT 0` on the frozen SQL, cached next to `pre_f3_outputs`), not typed by hand, so they cannot drift from the fixture.
- No assertion, fixture row or test name in `test_crm_deletes.py` changes; only the `outputs()` helper (and a small cached column-list helper) does. `test_us1_1`'s `r[0]` indexing and the `gold_store_b2b_monthly` index positions stay valid because projected tuples keep the pre-F3 order.
- `tests/pipeline/fixtures/crm_pipeline_pre_f3.sql` is **not modified**: it stays the frozen pre-F3 evidence.
- **Guard so the projection cannot hide a regression**: a new test in `tests/pipeline/test_crm_b2b_fields.py` asserts that the current column list of each output table equals the pre-F3 list **followed by** exactly the F5 columns: silver `+ [b2b_category, contract_start_date, contract_end_date]`, gold `+ [b2b_category, contract_start_date, contract_end_date, active]`, `dim_crm_customer` and `gold_store_b2b_monthly` unchanged. A dropped, renamed or reordered pre-F3 column therefore still fails a test. This is why [contracts/crm-pipeline.md](./contracts/crm-pipeline.md) appends the silver columns after `odoo_write_date` (the last pre-F3 silver column), not in the middle.
- The F5 columns' own behaviour under reconciliation (a deleted won opportunity leaves silver and gold with its contract fields) is covered in `test_crm_b2b_fields.py`, so `full_state()` comparing only pre-F3 columns loses no F5 coverage.

**Why F3's guarantee stays intact**: F3's golden tests assert that, with no snapshot, a complete snapshot, or an ignored snapshot, the current pipeline produces exactly the pre-F3 silver, dimension and gold rows, and that a deletion removes exactly the deleted record. After F5 they still assert that, row for row, on every column the pre-F3 SQL defines, against the unchanged frozen SQL. The only extra columns are additive and are checked by the guard and the new tests.

**Alternatives considered**:
- (b) *Add the new columns to the frozen `crm_pipeline_pre_f3.sql`*: rejected. It edits F3's frozen evidence, so it would no longer be the pre-F3 SQL, and the F3 review record would describe a different file.
- *Project in `Pipeline.rows` or in the harness for every caller*: rejected. Other harness users (the new F5 tests, `dicts`-based assertions) need the full width; the projection belongs to the golden comparison only.
- *Exclude the F5 columns by name (`SELECT * EXCLUDE (…)`)*: rejected. It needs a hand-kept list per table, and a future column would break the golden tests again; reading the pre-F3 list from the golden is self-maintaining.
- *Rewrite the golden tests to compare only ids*: rejected. It weakens F3's evidence.
