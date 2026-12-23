# Implementation Plan: AI on CRM notes (sentiment and weekly at-risk digest)

**Branch**: `feature/F16-ai-functions-crm-notes` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows the F15 plan, with no constitution check.

## Summary

Opportunities get a description, carried from Odoo to silver. A job task calls `ai_query` with a fixed model,
temperature 0 and our own prompts to label each description and to summarise the five most at-risk customers of each
region, and stores the results in two Delta caches keyed by a fingerprint of the input and of the settings. Views show
only results that match the current text, settings, week and region; two dashboard tables read them. It works in both access
modes of F7b; in `open` mode, the only one Free Edition can run, there is no regional access control. This replaces the
`ai_classify` / `ai_summarize` wording of `docs/plan.md`, including its smoke test and test stubs
([research R1](./research.md)). No workspace step has run ([gates.md](./gates.md)).

## Technical Context

**Language/Version**: Python 3 (3.9 locally, 3.11 in CI), SQL (Databricks dialect)

**Primary Dependencies**: none new; `ai_query` on `system.ai.meta-llama-3-3-70b-instruct`

**Storage**: Delta tables `gold_opportunity_sentiment_cache`, `gold_weekly_at_risk_digest_cache`, `crm_ai_run_log`

**Testing**: pytest and DuckDB, offline, with a stand-in for the model call; workspace gates

**Target Platform**: Databricks Free Edition, serverless job and dashboard, deployed with `-t open` (no account groups); AI
quota unknown

**Performance Goals**: zero calls on a second run over unchanged data

**Constraints**: never the `DEFAULT` profile; no AI call from a view or the dashboard; no new secret; Free Edition quota

**Scale/Scope**: about 700 opportunities, about 30 distinct sample texts, 6 regions

## Rules checked (CLAUDE.md)

| Rule | Result |
| --- | --- |
| Code, comments, messages and tests in English | pass |
| Per-region tables have a region column and a row filter; grants object by object | pass: research R4; caches are not granted at all |
| F7b: enforced mode unchanged; no claim of regional control in `open` mode | pass: research R11; the one pinned file F16 changes is `crm_pipeline.sql`, and its hash constant moves with it |
| Never sum `expected_revenue` with retail revenue | pass: only CRM amounts are used |
| Dashboard JSON and query file edited together | planned: research R10 |
| Logic testable without a workspace | pass: `crm_ai_lib.py`, views in DuckDB |
| Free Edition limits considered | open: gates G1 to G3 |

## Project Structure

```text
specs/017-ai-functions-crm-notes/
├── plan.md, research.md, data-model.md, quickstart.md, gates.md
└── contracts/            ai-settings.md, views.md, job.md

src/
├── 09_crm_ai_setup.sql          new: cache tables, crm_ai_settings (marked block), input and display views,
│                                cache row filters; no grant
├── 09c_crm_ai_grants.sql        new: F16 grants, enforced mode
├── 09c_crm_ai_grants_open.sql   new: F16 grants, open mode
├── 09b_crm_ai_fill.py           new: notebook; builds query and model call, runs run_fill
├── crm_ai_lib.py                new: run_fill, guard, outcome rule, ai_query SQL builder (no pyspark, no network)
├── pipeline/crm_pipeline.sql    changed: description in bronze hints, description_text in silver
├── dashboards/retail_sales_demand.lvdash.json   changed: two datasets, two table widgets on the b2b page
└── 03_dashboard_queries.sql     changed: datasets 12 and 13
databricks.yml                   changed: tasks crm_ai_setup, access_is_open_crm_ai, crm_ai_grants,
                                 crm_ai_grants_open and crm_ai
odoo/odoo_extract.py             changed: optional field description
odoo/seed_odoo_crm.py            changed: sample descriptions
data/odoo/crm_lead/*.jsonl       changed: description key only
scripts/f16_smoke_test.py        new: workspace notebook, gates G1 to G3
scripts/f16_local_demo.py        new: offline demo, two fills with the stand-in
tests/crm_ai/                    new: stubs, fill, view, settings and bundle tests
tests/sql_harness.py, tests/test_access_control_sql.py, tests/test_dashboard_definition.py, tests/fixtures/  changed
tests/test_open_access_bundle.py, tests/test_enforced_unchanged.py                                           changed
specs/008-region-row-filters/contracts/access-matrix.md, genie/genie_space_setup.md, README.md, CLAUDE.md    changed
```

**Structure Decision**: the flat `src/` layout with logic in a library beside the notebook, as F14 and F15.

## Design

1. **Description** (FR-026, FR-027): research R9.
2. **Settings and pin** (FR-010 to FR-012): [contracts/ai-settings.md](./contracts/ai-settings.md).
3. **Caches and views** (FR-002 to FR-009, FR-025): [data-model.md](./data-model.md), [contracts/views.md](./contracts/views.md).
4. **Fill and job** (FR-013 to FR-017): [contracts/job.md](./contracts/job.md).
5. **Access** (FR-019, FR-020): research R3 and R4.
6. **Dashboard** (FR-018): research R10.
   **Access modes** (FR-029): research R11 and [contracts/job.md](./contracts/job.md).
7. **Tests and docs** (FR-022 to FR-024): research R10; README gives run order, how to change settings, call cost and
   what is unverified.
8. **Local demo** (`docs/plan.md` "Track B pattern"): `python scripts/f16_local_demo.py`, offline, prints the call counts of
   two fills and the rows of both widgets, and says its answers are canned (tasks T045, quickstart A).

## Task order and risks

T001 is `scripts/f16_smoke_test.py` and the record of G1 to G3 (run, or NOT RUN). Then description and sample data,
library and stand-in, setup SQL with its filters and view tests, the two grant notebooks, job, fill notebook, dashboard,
documents. NOT RUN does not
stop local work.

## If gate G1 fails (`ai_query` or quota unavailable)

- The local path (tests and `scripts/f16_local_demo.py`) is the committed primary, as `docs/plan.md` says for a failed smoke
  test. The workspace code stays in place, unproven.
- Rows already stored are kept and shown: a failed call stores and removes nothing. The one exception is a change of
  settings, which removes rows of the old identifier before any call (FR-011), so do not change the model or prompts while
  calls fail. A digest of an earlier week is not shown, so digests read "not available" from the next week.
- If every attempted call fails, `crm_ai` fails and the job run shows it; nothing depends on that task.
- Nothing claims real AI output: `gates.md` records the failure, the README and CLAUDE.md say the widgets have not shown
  real AI output, and the gates that need it (G5, G7) are not recorded as passed. Rows stored by an earlier successful run
  are real and stay described by that run's record.

- Model retirement by region (research R5).
- Real CRM descriptions may hold personal data and are sent to the hosted model; the sample texts hold none.
- A description is untrusted input to the model; a sentiment answer is accepted only if it is one of three words.

**Spec amendments made with this plan** (review warnings 1 to 4): FR-008, FR-010, FR-019, FR-028 (new), US3 scenario 2,
US4 scenario 1, Key Entities, two edge cases, SC-006 and the model risk. Warning 5 is settled in research R1.

**Amendment for F7b** (open access mode): spec FR-029 and SC-007, research R11, contracts/job.md, gates G10 to G12. The
tasks review warnings are settled in tasks.md, "Tasks review warnings".
