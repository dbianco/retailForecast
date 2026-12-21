# Tasks: B2B Contracts as Known Future Demand

**Input**: Design documents in `/specs/005-b2b-known-demand/` (plan.md, spec.md, research.md, data-model.md, contracts/forecast-table.md, quickstart.md)

**Prerequisites**: plan.md, spec.md

**Tests**: Included. The plan and quickstart list the new pytest, DuckDB SQL and fake-HTTP tests, and the repo gate is `pytest --cov --cov-fail-under=80`.

**Organization**: Grouped by user story. Paths are relative to the repository root. Field citations use `data-model.md` plus `Entity.field`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1 to US5, from spec.md

---

## Phase 1: Setup

- [X] T001 Confirm the baseline is green before changing anything: run `ruff check . && sqlfluff lint src && pytest --cov --cov-fail-under=80` and note the result in the PR description
- [X] T002 [P] Create empty test modules `tests/test_b2b_units.py` and `tests/test_b2b_backtest.py` with the imports from `src/forecast_lib` they will need (no assertions yet)

---

## Phase 2: Foundational (blocks all user stories)

**Purpose**: structured category and start date in the CRM data and the pipeline. US1, US2 and US4 depend on these.

- [X] T003 Extend `odoo/seed_odoo_crm.py`: create the five `crm.tag` records `Cat: Beverages|Snacks|Dairy|Household|Personal Care` (idempotent), attach exactly one category tag to every B2B opportunity, create `crm.lead.x_contract_start` (date) through `ir.model.fields`, and set it on 100% of won B2B opportunities (SC-003). If the field cannot be created, fail fast with a message naming the missing capability (admin key or developer mode); never skip silently (plan Risks)
- [X] T004 In `odoo/seed_odoo_crm.py` add a few extra won contracts, including one whose start date falls inside the 28-day forecast window and one starting mid-month, for the acceptance checks (plan Design Decision 8)
- [X] T005 [P] Update `odoo/odoo_extract.py` to request `x_contract_start` for `crm.lead` only when `fields_get` lists it, so an Odoo without the field still extracts; changes flow through `write_date` unchanged
- [X] T006 [P] Add an extract test in `tests/odoo/` using the fake HTTP session: field requested when present in `fields_get`, not requested when absent, and a change to the value is picked up incrementally (FR-004)
- [X] T007 [P] Update `src/pipeline/crm_pipeline.sql`: add `category` to `dim_crm_tag` (text after `Cat: `, else NULL) per `data-model.md` `dim_crm_tag.category`, and `contract_start_date` (DATE, NULL when absent) to `silver_crm_opportunities` per `data-model.md` `silver_crm_opportunities.contract_start_date`
- [X] T008 Update `src/pipeline/crm_pipeline.sql`: add `category`, `category_tag_count`, `contract_start_date` to `gold_crm_opportunities` per `data-model.md` `gold_crm_opportunities.category`, `gold_crm_opportunities.category_tag_count` and `gold_crm_opportunities.contract_start_date`; existing columns unchanged (FR-013). Depends on T007
- [X] T009 Add the materialized view `gold_b2b_contracts` to `src/pipeline/crm_pipeline.sql`: one row per won, active opportunity (existing snapshot filter applies), with the columns and reasons in `data-model.md` `gold_b2b_contracts.start_date`, `gold_b2b_contracts.start_date_source`, `gold_b2b_contracts.usable` and `gold_b2b_contracts.unusable_reason` (reasons decidable in SQL only; `no_price` is NOT set here). A missing `contract_start_date` stays `usable = true` with `start_date_source = 'close_date'`. No revenue summed with retail (FR-011). Depends on T008
- [X] T010 Add a DuckDB test in `tests/sql/` through `tests/sql_harness.py` for `gold_b2b_contracts`: one case per `unusable_reason`, the close-date fallback, lost/archived/deleted contracts excluded, and category parsed from the tag not the name (SC-003). Depends on T009
- [X] T011 [P] Regenerate the sample extract in `data/odoo/` from the updated seed (categories, start dates, in-window contract) and check 100% of won B2B opportunities carry both values (SC-003). Depends on T003, T004, T005

**Checkpoint**: CRM data and pipeline expose structured category and start date.

---

## Phase 3: User Story 2 - Documented, predictable rule (P1)

**Goal**: contract to daily units is a pure, tested function that can be reproduced by hand.

**Independent Test**: pick a contract, compute `monthly_value / avg_price / days_in_month` by hand, match `b2b_daily_units`.

- [X] T012 [P] [US2] Write failing tests in `tests/test_b2b_units.py` for `b2b_daily_units`: 28, 29, 30 and 31-day months, mid-month start, a span across a month boundary using each day's own month length, several contracts summing for one store, category and day, days before the start date giving 0, and `data-model.md` `gold_b2b_known_units.b2b_units` being non-negative
- [X] T013 [US2] Implement `b2b_daily_units` in `src/forecast_lib.py` following the Rules section of `data-model.md` (daily_units = monthly_value / avg_price(category) / days_in_month(day) for day >= start_date, no end date), aggregated to store, category, day with `contract_count`. Make T012 pass
- [X] T014 [P] [US2] Write failing tests in `tests/test_b2b_units.py` for `category_avg_price`: units-weighted net price over the last 90 days, list-price fallback, and a category with neither returning no price (research R5)
- [X] T015 [US2] Implement `category_avg_price` in `src/forecast_lib.py` (`SUM(net_revenue)/SUM(units_sold)` chain-wide, 90 days, list price fallback). Make T014 pass
- [X] T016 [P] [US2] Write failing tests in `tests/test_b2b_units.py` for unusable-contract handling: each blocking reason gives zero units (`no_store`, `no_category`, `no_price`, `non_positive_value`, `no_start_date_and_no_close_date`, `multiple_store_tags`, `multiple_category_tags`), `start_date_fallback` still contributes units, and reasons are counted per `data-model.md` `gold_b2b_quality.reason` and `gold_b2b_quality.contracts` (FR-010, SC-006)
- [X] T017 [US2] Implement the reason assignment and counting (including the notebook-side `no_price` and `start_date_fallback`) as a helper in `src/forecast_lib.py`. Make T016 pass
- [X] T018 [US2] Document the conversion rule, its assumptions and limits (contracts run until lost or archived, no end date, USD, average price definition, no weighting of open pipeline, additive data product rather than a regressor feature) in `README.md`, with one worked example that can be checked by hand (FR-002, SC-004)

**Checkpoint**: the rule is implemented, tested and documented.

---

## Phase 4: User Story 1 - A won contract raises my store's forecast (P1) MVP

**Goal**: the forecast tables show a separate B2B line and a total.

**Independent Test**: for a store and category with a contract starting in the window, `SUM(forecast_total) - SUM(forecast_units)` is 90% to 110% of the contract's daily units on active days (SC-001); a store without contracts is unaffected.

- [X] T019 [P] [US1] Write failing tests in `tests/test_b2b_units.py` for `split_to_products`: shares from the store's last 90 days in the category, chain-wide fallback, shares sum to 1 per store and category, and product rows sum back to the category figure within 0.1 per row (research R4)
- [X] T020 [US1] Implement `split_to_products` in `src/forecast_lib.py`. Make T019 pass
- [X] T021 [P] [US1] Write failing tests in `tests/test_b2b_units.py` for appending the new columns to a forecast frame: `data-model.md` `gold_demand_forecast.b2b_units` (>= 0, one decimal, 0 without contracts) and `data-model.md` `gold_demand_forecast.forecast_total` (= `forecast_units` + `b2b_units`), `forecast_units`, `forecast_p10` and `forecast_p90` byte-identical to the input, `0 <= p10 <= forecast_units <= p90` preserved (FR-013, contracts/forecast-table.md)
- [X] T022 [US1] Implement the column-appending helper in `src/forecast_lib.py`. Make T021 pass
- [X] T023 [US1] Update `src/04_demand_forecast.py`: read `workspace.retail_demo.gold_b2b_contracts`, compute `gold_b2b_known_units` (store_id, category, sale_date, b2b_units, contract_count, run_id per contracts/forecast-table.md) for the production window, and write it. Depends on T013, T015, T017
- [X] T024 [US1] Update `src/04_demand_forecast.py`: write `gold_b2b_quality` (reason, contracts, run_id, created_at) with every reason, blocking or not. Depends on T017, T023
- [X] T025 [US1] Update `src/04_demand_forecast.py`: split category units to products, append `b2b_units` and `forecast_total` to `gold_demand_forecast` and `gold_demand_forecast_history` (old history rows stay NULL), leaving point forecast, p10 and p90 untouched. Handle the schema change of the existing tables (add columns, do not drop). Depends on T020, T022, T023
- [X] T026 [P] [US1] Update dataset 5 in `src/03_dashboard_queries.sql` to show `forecast_units` and `b2b_units` as separate series; no query adds `expected_revenue` to retail revenue (FR-011). Lint with sqlfluff
- [X] T027 [P] [US1] Update `genie/genie_space_setup.md` to describe `b2b_units`, `forecast_total` and `gold_b2b_known_units`
- [X] T028 [US1] Add an acceptance test (pure pandas fixture) in `tests/test_b2b_units.py` that builds a no-contract forecast and a forecast with one contract starting in the window, and asserts the category total rises by 90% to 110% of the contract's daily units from the start date and not before, and that another store's rows are unchanged (SC-001, US1 scenario 3)
- [X] T029 [US1] Document the new tables and columns in `README.md` (`gold_b2b_contracts`, `gold_b2b_known_units`, `gold_b2b_quality`, `b2b_units`, `forecast_total`)

**Checkpoint**: MVP. The B2B line and total appear in the forecast.

---

## Phase 5: User Story 3 - Category and start date are structured data (P2)

**Goal**: nothing parses opportunity names, and gaps are visible.

**Independent Test**: seed, extract, and check every won B2B opportunity arrives with category and start date.

- [X] T030 [P] [US3] Add a pytest in `tests/` that reads the regenerated `data/odoo/` sample and asserts 100% of won B2B opportunities have a category tag and `x_contract_start`, and that no category in the pipeline test fixtures was derived from the name (SC-003)
- [X] T031 [US3] Add SQL harness cases in `tests/sql/` for US3 scenarios 3 and 4: an opportunity without a category stays in `gold_crm_opportunities` but contributes no units and shows under `no_category`; an opportunity without a start date uses the close date and is counted under `start_date_fallback`
- [X] T032 [US3] Verify with a local run of the extract tests (T006) that a category or start-date change after a first extract appears in the next JSONL file; fix `odoo/odoo_extract.py` if not (US3 scenario 2)

---

## Phase 6: User Story 4 - Backtest with and without B2B (P2)

**Goal**: both backtest results recorded side by side, with a guard for stores without contracts.

**Independent Test**: in the MLflow `backtest` run, `wape_retail_only` equals `wape_with_b2b` for `no_contract_stores`.

- [X] T033 [P] [US4] Write failing tests in `tests/test_b2b_backtest.py` for the backtest comparison helpers: `wape_retail_only` and `wape_with_b2b` overall and per group (`no_contract_stores`, `contract_stores`), the regression guard `forecast_total == forecast_units` for every contract-less store and date, and a "known at the time" filter (`closed_date <= backtest_cutoff`) per plan Design Decision 9
- [X] T034 [US4] Implement the backtest comparison helpers in `src/forecast_lib.py`. Make T033 pass
- [X] T035 [US4] Update `src/04_demand_forecast.py`: extend `gold_b2b_known_units` to the 28 backtest days using contracts known at `split_backtest`'s cutoff, compute both WAPEs per group, and log them as MLflow metrics next to the existing ones. Do not change the champion promotion gate (point model WAPE). Depends on T034, T025
- [X] T036 [US4] State in `README.md` that contract-store WAPE gets worse in the sample because actuals contain no contract purchases, and that the no-contract result is identical by construction (plan Risks, research R3)

---

## Phase 7: User Story 5 - Category decision record (P3)

**Goal**: the decision is written down.

**Independent Test**: the record lists tag, product line, custom field, the choice and the custom-module reasoning.

- [X] T037 [P] [US5] Write `docs/decisions/005-crm-category-representation.md` from research R1: the three options compared, the choice (standard `Cat: <name>` tag), why no custom module, and the trigger to revisit (FR-012, SC-005)
- [X] T038 [US5] Link the decision record from `README.md` next to the conversion rule

---

## Phase 8: Polish and cross-cutting

- [X] T039 Run `ruff check . && sqlfluff lint src && pytest --cov --cov-fail-under=80` and fix anything that fails
- [X] T040 [P] Update `CLAUDE.md` architecture notes (B2B known demand, new tables, `forecast_lib` helpers) so later features see the F5 design
- [X] T041 Walk through `specs/005-b2b-known-demand/quickstart.md` steps 1, 2 and 4 locally where possible; record that steps 3 and 5 need a workspace and have not run there (done: step 1 green with 263 tests; step 2 matched by hand on contract 702 against the DuckDB-built `gold_b2b_contracts`; step 4 was checked only through `backtest_b2b_metrics` and its tests, because the notebook needs MLflow and Spark and has not run; steps 3 and 5 have not run)
- [X] T042 [P] Mark F5 done in `docs/plan.md`

---

## Dependencies and order

- Phase 1 then Phase 2 (blocks everything).
- US2 (Phase 3) needs no pipeline output to unit-test, so it can start once Phase 1 is done, but T023 needs it.
- US1 depends on Phase 2 and US2. US4 depends on US1 (T025). US3 depends on Phase 2 only. US5 is independent.
- Within a story: tests, then library function, then notebook, then docs.
- Same-file serialization: `src/forecast_lib.py` tasks (T013, T015, T017, T020, T022, T034) run one after another; `src/04_demand_forecast.py` tasks (T023, T024, T025, T035) in order; `odoo/seed_odoo_crm.py` (T003, T004) in order; `src/pipeline/crm_pipeline.sql` (T007, T008, T009) in order.

## Parallel examples

- Phase 2: T005, T006, T007 together after T003 starts; T011 after seed and extract changes.
- US2: T012, T014, T016 (all in the same test file, write them together) alongside T018.
- US1: T019, T021 together; T026 and T027 together once T025 is done.
- US4 T033 and US5 T037 can run while US1 notebook work proceeds.

## Implementation strategy

- **MVP**: Phase 1, Phase 2, US2, US1 (T001 to T029). It delivers the rule, the B2B line and the total.
- Then US3 checks, US4 backtest, US5 record, polish.
- Each phase ends with the full check command from T039 where it touches code.
