# Implementation Plan: Dashboard as code, deployed with the bundle

**Branch**: `nsandrin-clean` (spec directory `007-dashboard-as-code`; no new branch. `setup-plan.ps1` reported `BRANCH` as the directory name, but the checked-out branch is `nsandrin-clean`) | **Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

F8 replaces the hand-built dashboard "Retail sales and demand" with a definition in Git that the bundle deploys. It is a packaging change: no data objects, pipeline, forecast, metric view, Odoo or CI workflow change (FR-013). The planning sources are the ten datasets in `src/03_dashboard_queries.sql`, `databricks.yml` and `README.md` on `nsandrin-clean`; `.github/workflows/ci.yml` was read only to see what `bundle-validate` runs. The plan has six parts:

1. **Definition file** `src/dashboards/retail_sales_and_demand.lvdash.json`:
   - built once in the editor and exported with `databricks bundle generate dashboard`;
   - normalised to a canonical JSON layout;
   - ten datasets with unqualified table names, three pages, and no catalog, schema, warehouse, URL or user values (research R1, R6, R7; contract C-D).
2. **Bundle**: `databricks.yml` gets a `variables` block (`catalog`, `schema`, and a `warehouse_id` name lookup) and one `resources.dashboards` entry. That entry sets `dataset_catalog`/`dataset_schema` from the variables and `warehouse_id` from the lookup (R2, R4; contract C-B). The pipeline and job blocks stay byte-identical. They keep their literals, and a test pins the variable defaults to them (R3).
3. **KPI mismatch** (FR-005, R9): dataset 1 has four values but only two change columns (`revenue_change_pct`, `units_change_pct`). Revenue and units get a comparison; gross margin and margin % are plain counters. Only the dataset 1 **header comment** and the README widget row are reworded. The query is unchanged.
4. **Source of truth and drift** (FR-015, R8):
   - The JSON is authoritative.
   - `03_dashboard_queries.sql` stays as a readable, fully qualified copy for the hand-built fallback.
   - An offline test fails if any of the ten queries differs between the two after normalisation. This forces F4/F6 dashboard changes, which are written against the SQL file, through the edit loop.
5. **Offline tests** (FR-020, R10): new `tests/test_dashboard_definition.py`, standard library only, covering C-D1 to C-D8 and C-B1 to C-B4. There is no new dependency and no workflow change.
6. **README and operator checklist** (FR-014, FR-016 to FR-019): edit loop, remote-edit recovery, run order, steps 11 and 13, files table, and the KPI row. The manual checklist covers UI build, export, clean-workspace deploy, update and verification (contract C-O), and every result is **pending** at plan time.

## Technical Context

**Language/Version**: SQL (Databricks SQL, AI/BI dashboard datasets); JSON (`.lvdash.json`); YAML (bundle); Python 3.11 for the offline tests (as in CI).

**Primary Dependencies**:
- Databricks CLI with Declarative Automation Bundles, pinned in CI at `databricks/setup-cli` 1.32.0. It provides the dashboard resource, `bundle generate dashboard`, variable lookups, and `dataset_catalog`/`dataset_schema`, whose support is to be confirmed by `bundle validate` (pending, R2).
- pytest 9.2.0 from `requirements-test.txt`; nothing is added.

**Storage**: none new. The datasets read existing objects in `var.catalog`.`var.schema` (data-model Part A).

**Testing**:
- pytest offline checks (contract C-D, C-B);
- `sqlfluff lint src` (unchanged CI step);
- `databricks bundle validate` in CI (`bundle-validate`, needs secrets);
- the manual operator checklist (C-O) for everything that needs a workspace.

**Target Platform**: Databricks Free Edition (serverless, one SQL warehouse "Serverless Starter Warehouse"); bundle target `dev` (development mode).

**Project Type**: data/analytics repository (notebooks, pipeline SQL, bundle config).

**Performance Goals**: n/a. The dashboard runs the same ten queries as today.

**Constraints**:
- Free Edition limits: no warehouse is created.
- Changes stay within FR-013.
- No secrets, URLs or ids in Git.
- No F4–F6 objects.
- No verification claimed without an operator run.
- F8 only: no F7 region work.

**Scale/Scope**: one dashboard, ten datasets, three pages, about 15 widgets; one bundle target.

No NEEDS CLARIFICATION remains. Every open point is either decided in research.md or tracked as a pending verification with its checklist step.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is an unfilled template, with placeholder principles only, so it imposes no gates (the spec's Assumptions say the same). In its place, the plan checks the operator constraints given for this feature:

| Gate | Pre-research | Post-design |
| --- | --- | --- |
| Sources limited to the branch: ten datasets, `databricks.yml`, README (plus CI file read-only) | PASS | PASS: data-model Part A comes from the SQL file; bundle and CI facts from the files |
| Actual tables kept apart from planned F4–F6 objects | PASS | PASS: data-model Part A and Part B; C-D4 test |
| KPI mismatch (4 widgets vs. 2 change columns) addressed | PASS (FR-005) | PASS: R9; C-D widgets; comment and README rewording only |
| Manual operator checklist for UI build, export, clean deploy, update, verification | PASS (FR-017) | PASS: contract C-O, stages B/E/D/U/V with criteria mapping |
| Unavailable forecast/CRM dependencies and shared CI secrets tracked, no fabricated verification | PASS | PASS: "Tracked dependencies" below; all checklist results pending |
| No changes outside FR-013 scope; no CI workflow change | PASS | PASS: Touches expansion justified below; CLI pin unchanged (R2 fallback escalates instead) |
| F8 only, no F7 region work | PASS | PASS |

Planning itself made no code, workflow, branch, commit, deploy or workspace action. The only files written are in `specs/007-dashboard-as-code/`.

## Review warnings addressed (`reviews/specify-review.md`)

1. **Dataset 8 zeros**: `gold_store_b2b_monthly` coalesces B2B values to 0 (`crm_pipeline.sql` 687–689). Checklist V2 and README must say that a zero B2B line is not evidence of CRM data. B2B evidence comes from datasets 7, 9 and 10 (R12).
2. **SC-004 split**: the branch part (the file is canonical, C-D8) is tested offline. The operator part (two unchanged exports are byte-identical) is checklist step E5, pending (R7).
3. **Touches expansion**: recorded below. It covers `src/03_dashboard_queries.sql` (dataset 1 header comment only; the queries stay as the readable copy) and `tests/test_dashboard_definition.py` (new).
4. **Platform names in the spec**: accepted. The plan names the CLI commands because they are the feature's interface.

## Tracked dependencies (unavailable while planning)

| Dependency | Needed for | Status | Effect |
| --- | --- | --- | --- |
| Databricks workspace (build and clean deploy) | B, E, D, U, V1–V3 | Not available | Pending |
| Forecast tables `gold_demand_forecast`, `forecast_accuracy` | Datasets 5–6 rendering; D7/D8/V1 | Created only by a forecast run in a workspace | Forecast page pending |
| CRM extract files and CRM gold tables | Datasets 7–10 rendering (B2B values in 8) | Need a live extract or the `data/odoo/` upload, then a pipeline run | B2B page pending |
| Metric view `sales_metrics` | Datasets 2–3 | Hand-run, not in the bundle | Pending until it runs |
| Shared CI secrets `DATABRICKS_HOST`, `DATABRICKS_TOKEN` | `bundle-validate` (V4, V5) | Not confirmable from the branch | CI validation pending; a credentials failure is recorded as pending, not passed |
| A warehouse named "Serverless Starter Warehouse" in the CI workspace | Warehouse lookup during `bundle validate` | Not confirmable | If it is missing, CI fails on the lookup. Fix by renaming the lookup target or making it a variable override. No workflow change; escalate if the only fix needs one |
| `dataset_catalog`/`dataset_schema` support in CLI 1.32.0 | C-B2 | Documented behaviour, not run here | Pending D3/V4. If rejected, escalate (pin bump = workflow change) |
| F4, F5, F6 builds | Nothing in F8 | Designs only | Not referenced (C-D4) |

## Spec amendments made during planning

None. The plan resolves the spec's "plan decides" items as follows:

- FR-007: no switch to variables for the pipeline/task (R3).
- FR-009: warehouse lookup (R4).
- FR-012: the CLI's remote-modification refusal plus `generate --resource` (R5).
- FR-015: JSON authoritative, SQL kept as a copy, drift test (R8).

## Project Structure

### Documentation (this feature)

```text
specs/007-dashboard-as-code/
├── spec.md                         # input (unchanged)
├── checklists/requirements.md      # input (unchanged)
├── reviews/specify-review.md       # input (unchanged)
├── plan.md                         # this file
├── research.md                     # Phase 0: R1–R12
├── data-model.md                   # Phase 1: actual vs planned objects, config entities
├── quickstart.md                   # Phase 1: validation guide
├── contracts/
│   ├── dashboard-definition.md     # C-D: definition file rules, widgets, KPI mismatch
│   ├── bundle-resource.md          # C-B: variables and dashboard resource
│   └── operator-checklist.md       # C-O: manual B/E/D/U/V checklist and results
└── tasks.md                        # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
databricks.yml                          # + variables block, + resources.dashboards entry (C-B); pipelines/jobs/targets unchanged
src/
├── dashboards/
│   └── retail_sales_and_demand.lvdash.json   # NEW: exported, normalised definition (C-D)
└── 03_dashboard_queries.sql            # dataset 1 header comment reworded only (FR-005); stays the readable copy (R8)
tests/
└── test_dashboard_definition.py        # NEW: offline checks C-D1..C-D8, C-B1..C-B4 (FR-020)
README.md                               # dashboard section KPI row, run steps 9–13 and run order, edit loop, files table, Tested so far
```

**Structure Decision**: the existing single-repository layout is kept. Beyond the F8 "Touches" list (`databricks.yml`, new `src/dashboards/`, README), the plan touches two files:

- `src/03_dashboard_queries.sql` (comment only), needed by FR-005;
- `tests/test_dashboard_definition.py` (new), needed by FR-020.

Not touched: `.github/workflows/ci.yml`, `requirements-*.txt`, pipeline SQL, notebooks, `odoo/`, `genie/`, and `specs/001`–`006`.

## Phase notes for `/speckit-tasks`

Suggested order and dependencies:

1. **Offline-first** (can be done on the branch): write `tests/test_dashboard_definition.py` against the contracts. It fails until the file exists. Reword the dataset 1 comment and the README KPI row.
2. **Bundle entry**: add the variables and the dashboard resource. C-B tests turn green except C-B1 (file existence).
3. **Operator stages B and E**: these need a workspace. Produce the definition file and run the offline suite (E4). Until a workspace is available these tasks stay **blocked/pending**. They must not be marked done with a placeholder or hand-written JSON.
4. **README**: edit loop (FR-014), remote-edit recovery (R5), run order (R12), steps 11 and 13, files table, "Tested so far" (dashboard deploy not yet run in a workspace until checklist D/V pass).
5. **Operator stages D, U, V and CI**: record results in C-O. Every step that is not run stays pending with its reason.

Each user story maps to these tasks:

- US1 → parts 2 and 3 plus checklist D/V;
- US2 → README edit loop plus checklist U;
- US3 → bundle entry plus V4/V5;
- US4 → contract C-O.

## Complexity Tracking

No constitution violations (the constitution is a template). The extra files outside the Touches list are justified in the Structure Decision.
