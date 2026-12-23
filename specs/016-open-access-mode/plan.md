# Implementation Plan: Open access mode (workspaces without account groups)

**Branch**: `feature/F7b-open-access-mode` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows the F14 and F15 plans (coordinator decision, 2026-12-23).

## Summary

One bundle variable, `access_mode` (`enforced` default, `open`), picks which notebooks run for the two access tasks of
`retail_daily`. The enforced notebooks (`05_access_control.sql`, `05c_apply_access.sql`) are **not edited**. Two new notebooks
hold the open behaviour: permissive function bodies, and grants to `account users` only. A job condition task routes between
the two sets; a small check task stops an invalid value first. The pipeline SQL, every `WITH ROW FILTER` and `MASK` clause
and every table definition stay as they are, so nothing in the pipeline forks. Nothing is run in a workspace: every
workspace step is recorded NOT RUN in [gates.md](./gates.md). Decisions: [research.md](./research.md).

## Technical Context

**Language/Version**: SQL (Databricks dialect, notebooks), Python 3 (3.9 locally, 3.11 in CI), bundle YAML

**Primary Dependencies**: none new

**Storage**: none new; no table is created, dropped or reloaded by the mode

**Testing**: pytest and DuckDB in CI (function bodies, grant list, file identity, job graph); `databricks bundle validate` locally with a profile the user names; workspace steps NOT RUN

**Target Platform**: Databricks Free Edition (no account console, so no account groups; gate G1 of F7 failed there on 2026-12-22)

**Constraints**: enforced mode unchanged byte for byte; never the `DEFAULT` profile; no group or principal named in any new task of the main bundle; source and messages in English

**Scale/Scope**: two new notebooks, one tiny check notebook, five new job tasks, one variable (two with the dashboard readers), one widget on each of two existing files, `06_sync_approvals.py` and `odoo/odoo_writeback.py` (D5)

## Constitution Check

There is no constitution. The gates are the rules of `CLAUDE.md`, checked before research and again after design.

| Rule | Result |
| --- | --- |
| Code, comments, messages and tests in English | pass |
| Every per-store or per-region table has a row filter and a region column | pass: no filter is removed; in `open` mode the functions return true, so the filters stay attached and allow every row (D1) |
| Grants object by object, never on the schema or volume | pass: the open notebook grants per object; `USE CATALOG` and `USE SCHEMA` only, as in enforced mode |
| Pipeline SQL unchanged | pass: a test hashes `src/pipeline/*.sql` and the filter and mask clauses (FR-006) |
| Never sum `expected_revenue` with retail revenue | not touched |
| Free Edition limits considered | open: gates O1 to O6, all NOT RUN |
| No statement says `open` mode restricts anything | pass by FR-010: README and CLAUDE.md carry the warning |

| Deviation | Why needed | Simpler alternative rejected because |
| --- | --- | --- |
| `05c_apply_access_open.sql` repeats the table creation, filters, view and checks of `05c` | the enforced file must not be edited (spec FR-009, US4) and a notebook cannot pick statements by a variable without editing it | a test pins the shared part: outside two marked sections the open file equals the enforced file line by line (D2), so the copy cannot drift |
| The job graph changes (five new tasks), so the graph test of `tests/test_access_control_sql.py` (the `needs` and `paths` lines) is extended, and so is the dashboard-readers test, which reads the default of the new `dashboard_readers` variable instead of the raw permissions list | two notebook sets cannot be chosen from one task without editing the enforced notebooks | edit-in-place (a widget and `EXECUTE IMMEDIATE`) rewrites every function statement, which is what "byte for byte" forbids (R1, R2) |

## Project Structure

```text
specs/016-open-access-mode/
├── plan.md, research.md, data-model.md, quickstart.md, gates.md
└── contracts/            access-modes.md, deployment.md

src/
├── 05_access_control.sql              UNCHANGED (enforced functions and the retail-hq assertion)
├── 05_access_control_open.sql         new: same three names and signatures, permissive bodies, no assertion
├── 05_access_mode_check.sql           new: stops on a value other than enforced or open, naming both
├── 05c_apply_access.sql               UNCHANGED
├── 05c_apply_access_open.sql          new: same as 05c except the group completeness checks and the grant list (D2)
├── 06_sync_approvals.py               changed: widget access_mode (default enforced) decides the retail-hq guard (D5)
└── pipeline/*.sql                     UNCHANGED
databricks.yml                         changed: variable access_mode, five tasks, dashboard readers variable (D6)
odoo/odoo_writeback.py                 changed: flag --access-mode (default enforced) decides the retail-hq check (D5)
tests/
├── test_open_access_sql.py            new: open bodies in DuckDB, grant list, shared-part identity, no group named
├── test_open_access_bundle.py         new: default value, graph, run_if, dashboard readers, valid values
├── test_enforced_unchanged.py         new: blob hashes of the enforced notebooks and pipeline SQL (D3)
└── test_access_control_sql.py         extended, not rewritten: graph test knows the new tasks
README.md, CLAUDE.md, docs/plan.md     changed (FR-010, FR-013)
```

**Structure Decision**: flat `src/`, new files beside the ones they mirror, no new library: the open bodies are three
one-line functions and a grant list, so there is nothing to put in Python.

## Design

1. **Variable and validation** (FR-001, FR-002): `access_mode`, default `enforced`. Task `access_mode_check`
   (`05_access_mode_check.sql`, parameter `access_mode`) runs right after `setup_schema` and fails with
   `access_mode must be 'enforced' or 'open'` for anything else, an empty value included. No fallback.
2. **Branch** (D1): condition task `access_is_open` compares `${var.access_mode}` with `open` and depends on `access_mode_check`, so an invalid value stops the run before either branch (FR-002); `access_functions` and `access_functions_open` depend only on `access_is_open`. `access_functions` (enforced, unchanged
   notebook) runs on outcome `false`; `access_functions_open` on `true`. Downstream tasks (`seed_data`, `seed_odoo`) depend on both with
   `run_if: AT_LEAST_ONE_SUCCESS`.
3. **Open functions** (FR-003 to FR-005): same `CREATE OR REPLACE FUNCTION` names and signatures; `retail_can_see_region` and
   `retail_can_see_any_region` return `true`; `retail_mask_email` returns its input. No `is_account_group_member` call anywhere in the file.
4. **Open apply** (FR-007, FR-008, D2): `apply_access` (enforced) on `false`, `apply_access_open` on `true`, behind a second condition task
   `access_is_open_apply` (a task cannot read another's outcome across the graph). The open notebook keeps the table creation, the six
   `SET ROW FILTER` statements, `v_feature_freshness` and the completeness checks that do not depend on groups; it drops the two checks
   whose messages ask "is the pipeline owner in retail-hq?" and detect partial builds caused by group filters (the store count of `gold_store_b2b_monthly`
   and the rows with a store and no region; neither can happen in `open` mode, D4), and keeps the third, `gold_store_b2b_monthly` retail revenue
   against `gold_daily_sales`, with a message that does not mention groups (a data check that stays meaningful);
   it keeps the F15 coverage checks. Grants: `account users` on every object, including the objects that are chain-wide in enforced mode;
   no grant to a `retail-*` group.
5. **Enforced untouched** (FR-009, D3): a test pins the git blob hash of `05_access_control.sql`, `05c_apply_access.sql` and the
   two pipeline files, and checks `access_mode` defaults to `enforced`.
6. **The `retail-hq` rule elsewhere** (FR-012, D5): F14 `check_deploy_identity` compares user and table owner, not groups, so it is
   unchanged and still applies in `open` mode. F9's sync guard and F10's write-back check read `is_account_group_member('retail-hq')`; both gain a
   switch that is off by default and skip only that check. The F9 app has no group rule of its own.
   The serving behaviours (`refresh_serving` does nothing without the `serving/` bundle; the invoke grant to `retail-hq`, `f14_smoke_test.py` and `f14_setup.py` stay out of scope and unverified in `open` mode) are in [research R5](./research.md) and gates U8.
7. **Dashboard** (D6): the seven `CAN_READ` group entries of `retail_dashboard` become a complex variable with the same default, so a
   deploy on a workspace with no groups does not name them.
8. **Switch back** (FR-011, D7): redeploy with `enforced`; the enforced notebooks run `CREATE OR REPLACE FUNCTION` and add the group grants. No
   table is touched. The earlier `account users` grants stay; the README says this widens nothing back but leaves them in place.
9. **Documents** (FR-010, FR-013): the warning in README and CLAUDE.md in plain words; the README gate block is filled only after the gate runs
   (NOT RUN until then).

## Accepted limit: the gate result is not recorded by this feature

FR-013 and the F7b entry ask the README to record the result of the gate run (`gold_customer_health` with rows, 13 440 forecast rows, a non-owner query). That run needs the workspace, so as in F14 and F15 it is ticked `[X] NOT RUN` here (gates O1 to O6 in `gates.md`) and the README block stays a placeholder until someone runs it. The feature is **code-complete and unverified** until then.

## Task order and unverified items

T001 records gates O1 to O6 as NOT RUN in `gates.md` (no workspace named). Then: the enforced-unchanged test first (it must pass before and
after every other change), the open function notebook with its DuckDB tests, the check notebook, the open apply notebook and the identity test,
the bundle (variable, tasks, dashboard readers) with its test, the F9 and F10 switches with tests, then documents. A refusal by the workspace
(G7) is recorded as a failure with evidence, not worked around (FR-014). No profile is named for this work; none may be `DEFAULT`.
