# Implementation Plan: B2B Contracts as Known Future Demand

**Branch**: `feature/F5-b2b-known-demand` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

## Summary

Turn each won B2B contract into daily units (`monthly value / average category price / days in month`, from the start date) and add them to the demand forecast as a separate line. The retail models stay as they are: sales history has no contract volumes, so a model feature would learn nothing. The category becomes a standard Odoo tag (`Cat: Dairy`) and the start date an optional custom field; the pipeline exposes `gold_b2b_contracts`, and the notebook computes `gold_b2b_known_units` and appends `b2b_units` and `forecast_total` to the forecast tables. The backtest logs retail-only and retail-plus-B2B WAPE side by side, split by stores with and without contracts.

## Technical Context

**Language/Version**: Python 3.9+ (ruff target py39), 3.11 in CI; Databricks SQL for the pipeline

**Primary Dependencies**: pandas, scikit-learn 1.6.1, MLflow 3.x, requests (Odoo client); no new dependency

**Storage**: Unity Catalog tables: new `gold_b2b_contracts` (pipeline), `gold_b2b_known_units`, `gold_b2b_quality` (notebook); two appended columns on `gold_demand_forecast` and its history

**Testing**: pytest with small pandas fixtures (`forecast_lib` function), the DuckDB SQL harness (`tests/sql_harness.py`) for the new SQL, fake HTTP session for the extract field

**Target Platform**: Databricks serverless (notebook and pipeline); extract and seed run locally against Docker Odoo 19

**Project Type**: Notebooks, pure-Python library and SQL pipeline

**Performance Goals**: No extra training; the B2B step is a small join over a few dozen contracts

**Constraints**: Point forecast and intervals unchanged (FR-013); no retail and B2B revenue sums (FR-011); Free Edition limits; coverage gate stays at 80% for `odoo/`

**Scale/Scope**: About 12 stores, 5 categories, a handful of won contracts per store, 28-day horizon

No NEEDS CLARIFICATION remain; decisions are in [research.md](./research.md).

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template, so there are no ratified principles to gate against. The plan follows `CLAUDE.md`: English source, standard scikit-learn classes (nothing changes in the models), deliver-then-commit extract semantics untouched, SQL unit-tested in DuckDB, no edits to the injected data-quality rows. No violations. Re-checked after design: unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/005-b2b-known-demand/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── forecast-table.md
└── tasks.md              # created by /speckit-tasks
```

### Source Code (repository root)

```text
odoo/
├── seed_odoo_crm.py          # category tag per opportunity, x_contract_start, a few won contracts incl. one starting in the window
└── odoo_extract.py           # request x_contract_start when the field exists
src/
├── forecast_lib.py           # b2b_daily_units, category_avg_price, split_to_products, backtest comparison helpers
├── 04_demand_forecast.py     # read gold_b2b_contracts, write known units, quality, new columns, B2B backtest metrics
├── 03_dashboard_queries.sql  # dataset 5: separate B2B series
└── pipeline/crm_pipeline.sql # category and start date columns, gold_b2b_contracts
data/odoo/                    # regenerated sample extract with categories, start dates and the in-window contract
genie/genie_space_setup.md    # b2b_units, forecast_total
docs/
└── decisions/005-crm-category-representation.md   # FR-012 decision record (from R1)
README.md                     # conversion rule, assumptions and limits, new tables
tests/
├── test_b2b_units.py         # new
├── test_b2b_backtest.py      # new
├── odoo/                     # extract field test added
└── sql/                      # contracts view test added
```

**Structure Decision**: Single-library layout as in F4. The rule lives in pure pandas in `forecast_lib.py` so it is testable and reproducible by hand; SQL only classifies contracts; the notebook orchestrates.

## Design Decisions

1. **Category as tag** (R1): standard `Cat: <name>` tag, parsed in `dim_crm_tag`. Decision record in `docs/decisions/` compares tag, product line and custom field and explains why no custom module.
2. **Start date** (R2): optional `x_contract_start`, fallback to close date (per spec FR-001 and the F5 wording "starting on the close date"). The seed MUST set the field on 100% of won B2B opportunities (SC-003) so backtest and demos are deterministic; the extract MUST tolerate real-world opportunities whose field is absent and let the fallback apply. Both cases increment a `start_date_fallback` reason in `gold_b2b_quality` for visibility (spec FR-010), without blocking the contract.
3. **Additive B2B line** (R3): `forecast_total = forecast_units + b2b_units`; models untouched. F5's description asks for a "known B2B units feature per store, category and day"; we fulfil that with the data product `gold_b2b_known_units` (the F5-aligned table name) rather than by adding a feature column to the regressor training frame, because the retail history has no contract volumes to learn from (R3 reasoning). Consequence to call out in the README and the F5 PR: the deliverable is an additive data product, not a regressor feature, and the "backtest error does not get worse for stores without contracts" criterion (US4 scenario 2) is therefore true by construction (see Design Decision 7). Naming across the stack is kept single-rooted: the pipeline view is `gold_b2b_contracts`, the known-units table is `gold_b2b_known_units` with a column `b2b_units` that matches the `b2b_units` column on `gold_demand_forecast` and the forecast-table contract; the library helper for the per-contract per-day figure is `b2b_daily_units`.
4. **Grain** (R4): known units at store x category x day; split to products by the 90-day mix for the forecast table.
5. **Average price** (R5): units-weighted net price over the last 90 days, list price fallback. The `no_price` data-quality reason is assigned in the notebook, where the average is computed; the pipeline view `gold_b2b_contracts` carries the raw contract fields but does not know whether a price exists for the category yet (see data-model.md note).
6. **Unusable contracts** (R8): zero units, counted by reason in `gold_b2b_quality` (notebook-written). Blocking reasons: `no_store`, `no_category`, `no_price`, `non_positive_value`, `no_start_date_and_no_close_date`, `multiple_store_tags`, `multiple_category_tags`. Non-blocking reason (contract still contributes units): `start_date_fallback` (Design Decision 2). The SQL view `gold_b2b_contracts` assigns the reasons it can decide from its own columns (everything except `no_price`, which depends on the 90-day price mix computed in the notebook — see Design Decision 5 and data-model.md).
7. **Backtest** (R3): `wape_retail_only` and `wape_with_b2b`, overall and per group. For stores without B2B contracts the two WAPE values are identical **by construction** of the additive design (Decision 3), so the US4 scenario 2 check is a regression guard — asserting `forecast_total == forecast_units` for every contract-less store and date in the backtest — rather than a statistical test. The quickstart documents this. Contract stores are reported, since sample actuals exclude contract purchases.
8. **Sample data**: the seed marks existing won opportunities with category tags and start dates, and adds contracts so one starts inside the forecast window; `data/odoo/` is regenerated.
9. **Backtest horizon for `gold_b2b_known_units`** (data-model): the notebook materialises `gold_b2b_known_units` for a window that covers both the 28 future days and the 28 backtest days, computed from `gold_b2b_contracts` as of the backtest cutoff (`split_backtest` in `src/04_demand_forecast.py`, a single cutoff — not a loop over cuts): `b2b_daily_units` restricted to contracts with `closed_date <= backtest_cutoff`. The "inside the 28-day window" phrase in data-model.md refers to the production slice; the backtest slice is computed from the same source table with the "known at the time" filter so contract-store figures are meaningful.

## Risks

- Sample actuals contain no contract purchases, so backtest error for contract stores gets worse with the line added. The plan reports it rather than hiding it; the README states the limit.
- Tags are free text; mitigated by the data-quality counts.
- Not yet run in a workspace (as for the rest of the pipeline); quickstart step 3 is the first real check.
- Creating `x_contract_start` through the Odoo API (R2) needs an admin key and, on some editions, developer mode. If the seed script cannot create the field, it MUST fail fast with a clear message naming the missing capability, so SC-003 is never silently unmet. The pipeline-level fallback to close date (Design Decision 2) covers real-world Odoo environments that cannot run the seed, but the sample data in this repo always creates it.

## Complexity Tracking

No constitution violations; none to justify.
