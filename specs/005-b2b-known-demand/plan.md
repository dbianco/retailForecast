# Implementation Plan: B2B contracts as known future demand in the forecast

**Branch**: `nsandrin-clean` (spec directory `005-b2b-known-demand`; no new branch. `setup-plan.ps1` reported `BRANCH` as the directory name; the checked-out branch is `nsandrin-clean`) | **Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Turn won Odoo B2B contracts into known daily units per store, category and day, and publish them as separate B2B rows next to the unchanged retail forecast in `gold_demand_forecast`. The plan has six parts:

1. **Odoo** (`odoo/seed_odoo_crm.py`):
   - Three manual custom fields on `crm.lead`, created through the JSON-2 API with no custom module: `x_b2b_category` (selection of the 5 product categories), `x_contract_start` and `x_contract_end` (dates). An inherited form view lets salespeople enter them (R4).
   - The seed fills them from a second random generator, so the existing seed output is unchanged. A fixed carve-out store, S07, has no contract active in the backtest window or the horizon (R5).
   - The decision record (tag vs product line vs custom field, and why no module) is R4.
2. **Extractor** (`odoo/odoo_extract.py`): the three fields are added to the `crm.lead` field list, with a preflight that fails clearly if they are missing. F2 and F3 code paths are unchanged (R6). Existing lakehouse data is backfilled with `--fields-only` and then one `--full` extract, which uses F2's unchanged watermark rule and does not affect F3. The watermark can only move back if the record holding the previous maximum was deleted, which merely re-reads more on the next run (R7 known limit).
3. **Pipeline** (`src/pipeline/crm_pipeline.sql`): `b2b_category`, `contract_start_date` and `contract_end_date` appended to silver and gold, plus `active` on gold, and a warn-only date-order expectation (R8). The F3 golden tests compare silver and gold against a frozen pre-F3 SQL, so their `outputs()` helper projects onto the pre-F3 columns, guarded by a column-list test (R16).
4. **Library** (`src/forecast_lib.py`): `category_prices`, `prepare_contracts`, `b2b_known_units`, `b2b_forecast_rows` and `b2b_backtest_comparison`. All pure pandas. Units = monthly value ÷ 28-day realized category net price ÷ days in month, from `max(start or close, close)` to the end date. The functions are **additive** and do not feed the model: `FEATURES` and every `train_*` are unchanged (R1–R3, R12).
5. **Notebook and table** (`src/04_demand_forecast.py`, `gold_demand_forecast`):
   - B2B units are computed right after loading data, before the backtest or any registration, so a failure stops before any registry or table change (R12).
   - The backtest logs the with/without comparison for all stores, stores with contracts and stores without, in the same run (R11).
   - The final write is one overwrite of retail rows plus B2B rows. B2B rows have `demand_type = 'b2b'`, `product_id` and `discount_pct` NULL, `p10 = p90 = units` and the run's version and run-id values. This keeps every F4 guarantee (R9, R13).
6. **Consumers and docs**:
   - Dataset 5 shows retail and B2B as separate series.
   - Dataset 6 is explicitly retail only.
   - Genie gets a B2B bullet (units may be added across row types; money still may not) and one sample question.
   - The README gets the rule, its assumptions, the Odoo decision and the backtest comparison (R10).

## Technical Context

**Language/Version**: Python 3.11 (CI and ruff target); the Databricks notebook runtime (serverless) for `04_demand_forecast.py`; Lakeflow Declarative Pipelines SQL for `crm_pipeline.sql`; Databricks SQL for dashboard datasets; Odoo 19 Community (JSON-2 API) for the seed and the extractor.

**Primary Dependencies**: unchanged: pandas, NumPy, scikit-learn, MLflow 3 (Unity Catalog registry), `databricks-sdk` (extractor uploads), DuckDB (F3 pipeline test harness). No new runtime or test dependency.

**Storage**:
- Odoo `crm.lead`, with three manual fields.
- Volume JSONL under `/Volumes/workspace/retail_demo/raw/odoo/crm_lead/`.
- Delta tables `bronze_odoo_crm_lead`, `silver_crm_opportunities` and `gold_crm_opportunities` (extended), and `gold_demand_forecast` (B2B rows plus `demand_type`).
- MLflow experiment `retail-demand-forecast` (new params and metrics, no new model).

**Testing**:
- pytest offline: new `tests/test_b2b.py` (library); extensions in `tests/odoo/` (extractor preflight, seed idempotence and reproducibility, with fake clients); new `tests/pipeline/test_crm_b2b_fields.py` on the F3 DuckDB harness; one helper change in the existing `tests/pipeline/test_crm_deletes.py` so the F3 golden comparisons project onto the pre-F3 columns (R16).
- `ruff check .` and `sqlfluff lint src`.
- Manual Odoo and Databricks verification in [quickstart.md](./quickstart.md) §3.

**Target Platform**: Databricks Free Edition serverless (notebook, job, pipeline, SQL warehouse, AI/BI dashboard, Genie); local Odoo 19 Community via `odoo/docker-compose.yml`; CI on `ubuntu-latest`.

**Project Type**: data and ML notebook, helper library, SQL pipeline and Odoo integration scripts in an existing analytics repository.

**Performance Goals**: B2B computation is at most ~300 contracts × 28 days per window, which is negligible next to model training. New offline tests add ≤ ~5 s. The CI workflow stays within F1's 5-minute budget (SC-007).

**Constraints**:
- Retail rows, model features, training rows and existing metrics are unchanged (FR-011, SC-003).
- F4's `gold_demand_forecast` contract is extended, not edited (R9).
- F2's watermark and retry guarantees and F3's reconciliation contract are unchanged (FR-009; R6, R7).
- No customer identity in forecast rows (FR-012).
- No partial publish (FR-016).
- No new dependency and no live services in tests.
- Planning stays on `nsandrin-clean` with no commits. F1–F4 specs, review evidence and dirty files are not modified.

**Scale/Scope**:
- ~700 opportunities and ~280 won on demo data; 12 stores × 5 categories × 28 days → at most 1,680 B2B rows next to 13,440 retail rows.
- Touches `odoo/seed_odoo_crm.py`, `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql`, `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md` and `README.md`, plus tests.

No `NEEDS CLARIFICATION` remains. The six specify-review warnings are settled as traced below.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

**Status: no constitutional gates to evaluate.** `.specify/memory/constitution.md` is still the unfilled Spec Kit template: every principle, section and governance rule is a `[PLACEHOLDER]` token, and it has no version or ratification date. It is treated as **unapproved**. This plan derives no gates from it, invents none and does not edit it. The spec records the same thing in its Input line.

The checks below come from the spec, the operator constraints and repository conventions already in force. They are not constitutional principles.

| Check | Source | Pre-design | Post-design |
|---|---|---|---|
| Retail forecast and model unchanged | FR-011, SC-003, US1-4 | Pass | Pass: B2B is additive (R1); `FEATURES` and `train_*` untouched; retail rows compared in tests and in V-F3 |
| F4 contract honoured | spec Assumptions, F4 `gold-demand-forecast.md` | Pass | Pass: every F4 guarantee restated and kept (R9, [contracts/gold-demand-forecast.md](./contracts/gold-demand-forecast.md)); the only reinterpretation is that F4 V2's "13,440 rows" counts retail rows |
| F2 and F3 contracts honoured | FR-009, US2-5 | Pass | Pass: extractor gets a field-list change plus preflight only; F2 watermark code unchanged, with the `--full` known limit documented (a deleted max record can lower a watermark; only re-reads more) (R6, R7); reconcile untouched. F3 test evidence kept: `crm_pipeline_pre_f3.sql` unchanged, no F3 assertion changed; `test_crm_deletes.py` `outputs()` projects onto the pre-F3 columns and a guard test checks the new columns are appended only (R16) |
| No partial publish | FR-016 | Pass | Pass: B2B computed before registration; one overwrite (R12) |
| No customer identity in forecast | FR-012, F7 scope | Pass | Pass: aggregated store × category × day; ids only in job log counts |
| Offline tests in the existing CI job and budget | FR-022, SC-007, F1 | Pass | Pass: pure pandas plus DuckDB harness, no workflow change (R14) |
| No new dependency; Odoo Community only, no custom module | F2 convention, FR-007 | Pass | Pass: manual fields through the existing API (R4) |
| Lint rules pass, no new per-file ignores | `pyproject.toml` | Pass | Pass: SQL follows LT01/LT02; plain `CAST` keeps the DuckDB harness working |
| Prior specs, review files and dirty files untouched | operator constraint | Pass | Pass: only `specs/005-b2b-known-demand/` plan artefacts written; `reviews/` not modified |

No violations, so Complexity Tracking is empty. Once a real constitution is ratified (`/speckit-constitution`), this check should be re-run against it.

## Project Structure

### Documentation (this feature)

```text
specs/005-b2b-known-demand/
├── spec.md                    # Feature specification (input, unchanged)
├── plan.md                    # This file
├── research.md                # Phase 0: decisions R1–R16 (R1, R4, R7, R9, R10, R15 settle the specify-review warnings; R16 the plan-review blocker)
├── data-model.md              # Phase 1: contract fields, contract, price, B2B units, forecast row, backtest comparison
├── quickstart.md              # Phase 1: offline checks, scenario → test map, manual Odoo/Databricks checks
├── contracts/
│   ├── odoo.md                # custom fields, seed script, extractor
│   ├── crm-pipeline.md        # bronze/silver/gold column additions
│   ├── forecast-lib.md        # new library constants and functions
│   ├── gold-demand-forecast.md# B2B rows as an extension of F4's table contract
│   ├── mlflow-tracking.md     # params, metrics, tag
│   └── consumers.md           # datasets 5 and 6, Genie, README
├── checklists/
│   └── requirements.md        # (from /speckit-specify, unchanged)
├── reviews/
│   ├── specify-review.md      # (unchanged)
│   └── plan-review.md         # (unchanged; addressed by repair round 1, see "Plan-review findings" below)
├── verification/              # evidence of quickstart §3 (created by that task, not by this plan)
└── tasks.md                   # Phase 2 output (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
odoo/
├── seed_odoo_crm.py           # CHANGED: ensure_b2b_fields (+ --fields-only); x_b2b_category on all opportunities;
│                              #   contract start/end on won ones from rng_contract; S07 carve-out; guarantee asserts
└── odoo_extract.py            # CHANGED: 3 fields in MODELS["crm.lead"]; MissingOdooFields preflight in extract_model

src/
├── pipeline/crm_pipeline.sql  # CHANGED: bronze schemaHints; silver + gold new columns; warn-only expectation
├── forecast_lib.py            # CHANGED: B2B constants; category_prices, prepare_contracts, b2b_known_units,
│                              #   b2b_forecast_rows, b2b_backtest_comparison
├── 04_demand_forecast.py      # CHANGED: read net_revenue + gold_crm_opportunities; B2B step before backtest;
│                              #   backtest comparison metrics; demand_type on retail rows; union write; comment
└── 03_dashboard_queries.sql   # CHANGED: dataset 5 (retail filter + b2b_contracts series), dataset 6 (retail filter)

genie/genie_space_setup.md     # CHANGED: table row, B2B instruction bullet, one sample question
README.md                      # CHANGED: B2B known demand + Odoo representation paragraphs, dashboard row, Genie, What's next

tests/
├── test_b2b.py                # NEW: library tests (quickstart §2)
├── fixtures/b2b_contracts.csv # NEW (optional): hand-made contracts for the fixture stores; existing fixture CSVs unchanged
├── odoo/test_odoo_extract.py  # CHANGED: preflight + null normalisation of new fields
├── odoo/test_seed_b2b.py      # NEW: ensure_b2b_fields idempotence; rng sequence unchanged (fake client)
└── pipeline/
    ├── pipeline_harness.py    # CHANGED (small): bronze fixture columns x_b2b_category, x_contract_start, x_contract_end
    ├── test_crm_deletes.py    # CHANGED (helper only, R16): outputs() projects silver/gold/dim/monthly onto the
    │                          #   pre-F3 column lists read from the golden run; no F3 assertion or test name changes
    ├── fixtures/crm_pipeline_pre_f3.sql  # UNCHANGED (frozen F3 evidence; listed because R16 depends on it)
    ├── conftest.py            # UNCHANGED
    └── test_crm_b2b_fields.py # NEW: column guard (pre-F3 prefix + F5 columns), silver/gold columns, expectation,
                               #   delete propagation
```

Not changed: `databricks.yml`, `.github/workflows/ci.yml`, `pyproject.toml`, `requirements-test.txt`, `odoo/odoo_client.py`, `odoo/docker-compose.yml` (no module mount), `src/01_generate_data.py` (no B2B deliveries in retail history; spec Assumptions), `src/pipeline/retail_pipeline.sql`, `src/00_setup.sql` and `src/02_metric_view.sql`.

**Structure Decision**: keep the existing flat layout. Conversion and comparison logic lives in `forecast_lib.py`, so it is testable without the platform (FR-005). Reading tables, tracking and writing stay in the notebook. Odoo schema setup lives in the seed script, next to the data it seeds (R4).

## Implementation outline (for `/speckit-tasks`)

Each step is testable on its own:

0. **V-O1 spike first (operator, local Odoo, outside CI)**: implement `ensure_b2b_fields` and `--fields-only` (the first part of step 2) and run it against a fresh local Odoo 19 Community, as quickstart V-O1 describes. This confirms early that the JSON-2 API accepts manual `ir.model.fields` and `ir.ui.view` creation with the seed's key. If it is refused, stop before steps 2–7 and escalate: R4's fallback covers only the category, and R4–R8 depend on the date fields. The library (step 1) does not depend on the outcome and may proceed in parallel.
1. **Library first** (no platform): constants, `category_prices`, `prepare_contracts`, `b2b_known_units`, `b2b_forecast_rows` and `b2b_backtest_comparison`, each with its tests from quickstart §2. A literal assert that `FEATURES` is unchanged.
2. **Seed**: `ensure_b2b_fields` and `--fields-only`, `rng_contract` dates, S07 carve-out, guarantee asserts and summary. Fake-client tests for idempotence and the unchanged `rng` sequence.
3. **Extractor**: field list and `MissingOdooFields` preflight, with tests. Run the existing F2 and F3 extractor tests unchanged.
4. **Pipeline**: schema hints, silver and gold columns (appended last), expectation; harness fixture columns; the `outputs()` projection in `test_crm_deletes.py` and the column guard in `test_crm_b2b_fields.py` (R16); the remaining `test_crm_b2b_fields.py` tests; every F3 pipeline test passes with its assertions unchanged; `sqlfluff lint src`.
5. **Notebook**:
   - Load `net_revenue` and `gold_crm_opportunities`.
   - B2B step for the forecast window right after loading (R12).
   - Backtest comparison and logging in the existing `backtest` run ([contracts/mlflow-tracking.md](./contracts/mlflow-tracking.md)).
   - `demand_type = 'retail'` on retail rows, `b2b_forecast_rows` and a single union overwrite in the contract's column order, with the new table comment.
   - Update the markdown intro.
   - If F4's notebook tasks are in flight, sequence this step after them (R13).
6. **Consumers**: dataset 5 and 6 SQL and headers; Genie table row, bullet and sample question.
7. **README**: the two new paragraphs, the dashboard row, the Genie paragraph and "What's next". The backtest numbers are filled in after step 8.
8. **Manual verification (required task, operator, outside CI)**: quickstart §3 V-O1 (re-run on the final seed) to V-D1, with evidence under `verification/`. Until every check is PASS, report F5 as "offline-verified, Odoo/Databricks verification pending".

Requirement → design trace:

| Requirements | Where |
|---|---|
| FR-001, FR-003, FR-015 | R2; `b2b_known_units`, `prepare_contracts`; [data-model.md §3, §5](./data-model.md) |
| FR-002 | R3; `category_prices` |
| FR-004 | R12; `B2B_EXCLUSION_REASONS`; [mlflow-tracking.md](./contracts/mlflow-tracking.md) |
| FR-005, FR-022 | [forecast-lib.md](./contracts/forecast-lib.md); R14; quickstart §2 |
| FR-006–FR-008 | R4, R5; [odoo.md](./contracts/odoo.md) |
| FR-009 | R6, R7; [odoo.md](./contracts/odoo.md) |
| FR-010 | R8; [crm-pipeline.md](./contracts/crm-pipeline.md) |
| FR-011 | R1 |
| FR-012, FR-013, FR-017 | R9; [gold-demand-forecast.md](./contracts/gold-demand-forecast.md) |
| FR-014 | R2 (production window, all known won contracts), R11 (cutoff only in backtest); quickstart §2 FR-014 row |
| FR-016 | R12 |
| FR-018, FR-019 | R11; [mlflow-tracking.md](./contracts/mlflow-tracking.md) |
| FR-020, FR-021 | R10; [consumers.md](./contracts/consumers.md) |
| SC-001, SC-003 | tests (quickstart §2); V-F3 |
| SC-002 | `b2b_backtest_comparison` guarantee; S07 carve-out (R5); V-F4 |
| SC-004 | R5, R6; V-O2 |
| SC-005 | R10; V-C1 |
| SC-006 | README paragraphs; V-D1 |
| SC-007 | R14; quickstart §1 |

Specify-review warnings → resolution:

| Warning | Resolution |
|---|---|
| W1. "Feature" read as additive known demand, not a model input | R1: additive design adopted, with the reasoning and the mapping to `docs/plan.md` wording; confirmation listed under Open confirmations |
| W2. B2B rows vs F4's `gold_demand_forecast` contract (product_id, version/run-id columns, V2, consumers, dataset 6 join) | R9 + [contracts/gold-demand-forecast.md](./contracts/gold-demand-forecast.md): `product_id` NULL, `discount_pct` NULL, `demand_type` marker, p10 = p90 = units, the same version and run-id values as the run; every F4 guarantee restated; V2 row count = retail rows. R10 + [contracts/consumers.md](./contracts/consumers.md): dataset 5 separate series, dataset 6 explicit retail filter, Genie wording |
| W3. Platform names in the spec (leakage) | R15: spec unchanged (out of scope for `/speckit-plan`, same convention as 002–004); the plan uses platform names; optional rewording noted for the operator |
| W4. End date/term is in practice required | R4: `x_contract_end` date (not term), part of the representation decision; R5: the seed sets it on most won contracts and guarantees ended contracts and the S07 carve-out; flows through R6 and R8 |
| W5. Backfill strategy open | R7: `--fields-only`, field values entered (each edit moves `write_date`), then one `--full --volume` extract; F2 watermark code unchanged (known limit: a deleted max record can lower it, which only re-reads more), F3 untouched; reseed and state edits rejected; V-O4 rehearses it |
| W6. Four defaults resolved in the spec, pending clarify | Adopted as design: R1 (additive), R9 (category-level rows), R3 (28-day all-store price, constant), R2 (no end = ongoing). Listed under Open confirmations with the rework scope if reversed |

Plan-review findings (`reviews/plan-review.md`, verdict ISSUES) → resolution:

| Finding | Resolution |
|---|---|
| Blocking: new silver/gold columns break the F3 golden tests in `tests/pipeline/test_crm_deletes.py` | R16: `outputs()` projects onto the pre-F3 column lists read from the frozen golden run; frozen `crm_pipeline_pre_f3.sql` unchanged; no F3 assertion changes; guard test asserts the F5 columns are appended only. Silver columns now appended after `odoo_write_date`. Updated: Source Code tree, Constitution Check, [contracts/crm-pipeline.md](./contracts/crm-pipeline.md), quickstart §1–§2, R14 |
| Warn: `--full` watermark monotonicity claim | R7 reworded as a known limit (no F2 code change); quickstart V-O4 expected result relaxed accordingly |
| Warn: library signatures and `with_contracts` defined two ways | R11–R13 aligned with [contracts/forecast-lib.md](./contracts/forecast-lib.md) (authoritative); `with_contracts` defined once there (stores with ≥ 1 B2B units row) and referenced from R11, data-model.md §7 and mlflow-tracking.md |
| Warn: no FR-014 test | quickstart §2 FR-014 row: contract closed after the last sales day, production window, no cutoff, contributes |
| Warn: S07 carve-out rule keyed on two dates; fallback could pick S07 | R5: both clauses keyed on the drawn start vs 2026-10-01; fallback excludes S07; order of application fixed |
| Warn: open confirmations; V-O1 late | Confirmations stay open (below). V-O1 moved to an early spike (outline step 0) |

## Open confirmations (not blockers)

- The spec's four defaults (W6) have not been through `/speckit-clarify`. The plan adopts them. If any is reversed: additive → model input reworks R1, R9, R11, FR-011–FR-013, FR-017, SC-001 and SC-003. Category rows → product allocation reworks R9, R10 and the consumers. The price window is a constant change. "Ongoing" → a default term changes `prepare_contracts` only.
- V-O1 confirms that Odoo 19 Community accepts manual field and view creation through the JSON-2 API with the seed's admin key. Still unconfirmed; it is scheduled as an early spike (implementation outline step 0). If not accepted, R4's fallback applies to the category, and the dates need an escalation.
- The agent-context update step was not run: it would write outside `specs/005-b2b-known-demand/`.

## Complexity Tracking

No constitution violations to justify (see Constitution Check).
