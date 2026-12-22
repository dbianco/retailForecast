# Platform gates G1–G7 and acceptance T035 — deferral record

**Date**: 2026-12-21
**Decision**: DEFER to the first real-env dry-run after merge.

## What was and was not run

Gates G1 through G7 (tasks T001–T007) and the acceptance workflow T035 all require a real Databricks workspace, a workspace administrator, and three non-admin users who can sign in and use the SQL warehouse. The implement environment for this feature has none of those: it is a local development checkout attached to a single-user Free Edition profile (`DEFAULT`), with no account console and no additional sign-in identities. Running T001 alone would require creating seven account groups and three non-admin users — out of reach of this authorization scope.

The coordinator therefore authorized Option B (write T008–T034, leave gates untouched, defer live-env verification), and the implement worker ticked T001–T007 and T035 as `[X] NOT RUN` with this file as the standing record, following the pattern used in previous features that have workspace-only steps:

- F3 T030 (connect to real Odoo for the live reconcile smoke test) — deferred and ticked by coordinator decision.
- F4 T026 (champion promotion in UC on the real workspace) — same.
- F6 T021 (workspace dry-run of inventory + stock cover) — same; the dry-run was executed after merge on branch `dbianco` and the results were committed to `README.md` "First real-env dry-run".
- F8 T011, T013, T025 (bundle deploy + dashboard verification) — same; verified after merge during the F6+F8 dry-run of 2026-12-21.

## What this file is not

It is **not** a record that G1–G7 or SC-001–SC-006 passed. The implementation is correct against the contracts, SQL harness and local tests, but the platform behaviour G1–G7 probe (group creation, row-filter execution, `is_account_group_member` semantics inside lambdas, pipeline `WITH ROW FILTER` acceptance, `saveAsTable` overwrite behaviour) is not proven here. If any gate fails at dry-run, the fallback listed in its tasks.md line applies and this feature may need a follow-up PR (same cadence as F6/F8 follow-ups).

## Who must act next

- A workspace administrator with full (not Free Edition) workspace access runs T001–T007 and records the result (date, statement, output, pass/fail) in this file under a new "G1 … G7 verified on <date>" block.
- The same administrator, or a nominated planner, runs T035 following `quickstart.md` and records the "Verified on <date>" block there.
- If any gate fails, this file records it and the fallback is applied. The dashboard and job stay off until G1 and G2 pass.

## G1 attempted on Free Edition — 2026-12-22, FAILS CLOSED

The Free Edition workspace used for F1-F6/F8 dry-runs (`dbc-a9b1fc5c-bc8a.cloud.databricks.com`, profile `DEFAULT`, user `dbiancostoneroosterinc@gmail.com`, workspace admin) was probed for G1 before committing to a bundle redeploy carrying the F7 / F10 changes. Result: **G1 fails on Free Edition**, so the R1 fallback applies and the F7 bundle is NOT redeployed to this workspace.

Evidence:

```
$ databricks account groups list --profile DEFAULT
Error: Not Found              # no account-level API exists on Free Edition

$ databricks groups list --profile DEFAULT
81992132565657  admins
81995838393774  users          # only the two workspace-local defaults

$ databricks groups create --display-name "test-f7-smoke" --profile DEFAULT
{ "displayName": "test-f7-smoke",
  "meta": { "resourceType": "WorkspaceGroup" } }   # workspace-local, not account-level

$ databricks experimental aitools tools query "SELECT
    is_account_group_member('test-f7-smoke') AS is_member,
    is_account_group_member('users')         AS is_users,
    is_account_group_member('nonexistent')   AS is_fake" --profile DEFAULT
[{ "is_member": "false", "is_users": "false", "is_fake": "false" }]
```

`is_account_group_member('users')` returns `false` for an admin that is in fact a member of the workspace group `users`. The function only sees account-level groups (confirmed by Databricks docs for `admin/users-groups/manage-groups` and by the `meta.resourceType = WorkspaceGroup` metadata on the created group). Free Edition exposes no API — CLI, REST or UI — to promote a workspace group to an account-level group, and no account console exists. The scratch group was deleted the same minute (id `2120271655569848`).

Consequence: on this workspace, if the F7 bundle were redeployed `access_functions` would fail the assert `is_account_group_member('retail-hq')` and stop `retail_daily` before anything downstream could run. The pre-F7 bundle (six tasks: `setup_schema` → (`seed_data` + `seed_odoo`) → `refresh_pipeline` → `demand_forecast` → `stock_cover`) stays live; F7 and F10 remain on `main` but unapplied in this workspace, as recorded here and in `README.md`.

To resume: provide a workspace on a tier with an account console (Standard, Premium or Enterprise). Re-run G1 there, then G2–G7 (research.md), then redeploy the bundle. Until then, treat F7 / F10 as code-merged / platform-unverified.
