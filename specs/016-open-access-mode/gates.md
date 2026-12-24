# F7b gates

## Unverified items

Anything listed here was **not run**. A ticked task that names one of these does not mean it passed. No workspace was touched: no profile (other than `DEFAULT`, which is never used) and no second workspace user was named for this work (coordinator, 2026-12-23).

- U1 (SC-001, spec US1): deploy in `open` mode and run `retail_daily` end to end on Free Edition: **NOT RUN**.
- U2 (D1): the condition tasks, the `outcome` dependencies and `run_if: AT_LEAST_ONE_SUCCESS` over an excluded branch on serverless: **NOT RUN**.
- U3 (G7, FR-014): `WITH ROW FILTER` and `MASK` accepted on pipeline materialized views on Free Edition, even with permissive functions: **NOT RUN**. If refused, record the error here as a failure of this feature; do not edit the pipeline SQL.
- U4 (SC-002, FR-013): `gold_customer_health` has rows, `gold_demand_forecast` has 13 440 rows: **NOT RUN**. The README block is not filled in until this runs.
- U5 (SC-003): a non-owner query returns rows through the `account users` grant: **NOT RUN**.
- U6 (SC-006, D7): switch from `open` to `enforced` on a workspace with the groups, row counts unchanged: **NOT RUN** (needs a workspace with account groups, which Free Edition does not have).
- U7 (D6): `dashboard_readers` as a complex variable, `group_name: users` accepted: `bundle validate` passes for both targets `dev` and `open` (2026-12-24, CLI 1.32.0, read-only, profile named by the owner), the resolved graph matches `contracts/deployment.md` and the dashboard readers resolve to `users`. A real deploy is still **NOT RUN**. Found by this validate: `--var` and `BUNDLE_VAR_*` cannot set a complex variable, so the first design (two `--var`) could not work and the target `open` replaced it.
- U8 (D5a): F14 serving in `open` mode (invoke grant to `retail-hq`, publisher group assertion, `f14_setup.py`): **out of scope, not verified**; `check_deploy_identity` is unchanged.
- U9 (D5b, D5c): F9 sync and F10 write-back with the guard skipped, against a real workspace: **NOT RUN**; the skip is tested locally only.
- U10 (FR-002): the `:access_mode` parameter marker of `05_access_mode_check.sql` filled from the job's `base_parameters`, and `assert_true` with a built message failing the task, on serverless: **NOT RUN**; the statement is tested in DuckDB only.

## Gates

| Gate | Check | Result |
| --- | --- | --- |
| O1 | deploy with `access_mode=open` succeeds | PASS (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): `bundle deploy -t open`, 2 created, 2 changed, 0 deleted |
| O2 | `retail_daily` finishes, one branch of each pair excluded | PASS (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): every task ran; `access_functions`, `apply_access`, `crm_ai_grants` excluded; `seed_data` and `seed_odoo` ran with `access_functions` excluded (U2). `crm_ai` failed once for an F16 bug, fixed |
| O3 (G7) | row filter and mask accepted on pipeline tables | PASS (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): `refresh_pipeline` succeeded with the filter and mask clauses. The open functions are permissive, so this shows the syntax is accepted, not that rows are filtered |
| O4 | `gold_customer_health` rows above 0, forecast 13 440 rows | PASS (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): `gold_customer_health` 148 rows, `gold_demand_forecast` 13 440 rows |
| O5 | non-owner query returns rows | NOT RUN |
| O6 | switch to `enforced` keeps row counts | NOT RUN |

## FR-013 / SC check

| Item | Evidence or pointer |
| --- | --- |
| Open-mode run | U1, NOT RUN |
| Customer health and forecast counts | U4, NOT RUN |
| Non-owner query | U5, NOT RUN |
| Enforced unchanged | local test `tests/test_enforced_unchanged.py`: the two enforced notebooks and the two pipeline `.sql` files by blob hash, their filter and mask clauses, and the `enforced` default; passes locally (does not cover `retail_stream_pipeline.py`) |
