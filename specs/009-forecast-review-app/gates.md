# Platform gates G1 to G5 and workspace acceptance: deferral record

**Date**: 2026-12-21
**Decision**: DEFER to the first F9 real-env dry-run after merge (coordinator, option B).

## What was and was not run

Gates T002 to T009 (G1 to G5) and the workspace acceptance T044 need a Databricks workspace step: a CLI profile chosen by the user, resources created with their approval, a workspace admin to create the `retail-*` groups and non-admin users who can sign in. The implement environment had none of these, and the coordinator ruled out the `DEFAULT` profile. **Nothing was run in any workspace.** T001 (decisions) is done and recorded under "Assumptions" in `spec.md`.

This file is **not** a record that G1 to G5 or SC-001 to SC-006 passed. The F7 gates G1 to G7 (`specs/008-region-row-filters/gates.md`) are still not run either.

## What was built without the gates

The app, the Postgres schema, the sync and the `05c` changes, tested on a local Postgres 17, in DuckDB and with fake repositories. Not built: every F9 resource of the root `databricks.yml` (T023 resources, T039). So a bundle deploy creates **no** app, Lakebase project, catalog or sync job; `05c_apply_access.sql` does create an empty, filtered `gold_forecast_approved`.

## Unverified assumptions in the code

| Gate | Where | Assumption to check |
| --- | --- | --- |
| G1 | `app.py`, `lakehouse.py` | the forwarded token is in `X-Forwarded-Access-Token`, the SQL connector accepts it, and `current_user()` and the row filters apply to it; which `user_api_scopes` it needs |
| G2 | `change_store.lakebase_pool`, `app.yaml` | the `postgres` app resource injects `PGHOST`, `PGDATABASE`, `PGUSER`, `PGPORT`, `PGSSLMODE`; `valueFrom: postgres` gives the endpoint name that `generate_database_credential` takes; the service principal can create the schema, triggers and view |
| G2 | `app.yaml`, `requirements.txt` | the resource keys `sql_warehouse` and `postgres`, `DATABRICKS_HOST` being set by Apps, and the pinned versions installing on the Apps runtime |
| G3 | `06_sync_approvals.py` | a serverless job can read the view in the registered catalog. **No documented statement refreshes the catalog metadata**: the notebook tries `REFRESH FOREIGN CATALOG` and continues if it fails; the docs only name a button in Catalog Explorer. A sync may miss a view created a moment before |
| G3 | `approval_sync_lib.py` | `SHOW SCHEMAS IN` and `SHOW TABLES IN` list the schema and view of the registered catalog |
| G3 | registered catalog | a regional user and a no-group user are denied `SELECT` on it |
| G4 | `05_access_control.sql` | `is_account_group_member` is true for a member under user authorization |
| G5 | `approval_sync_lib.py` | `INSERT ... WHERE NOT EXISTS` into the row-filtered table works for a `retail-hq` identity |

## Who must act next

1. The user chooses a profile (not to be auto-selected) and approves creating resources; a workspace admin creates the groups and test users.
2. Run T002 to T009 and record each result (date, statement, output, pass or fail) here.
3. If G1, G2 and G3 pass: add the resources of `contracts/deployment-and-sync.md` to `databricks.yml` (T023, T039, including the `sync_approvals` expectation in `test_job_order`), then run T044. The `app.yaml` `valueFrom` keys must match the resource keys.
4. If G1, G2 or G3 fails: state in `README.md` that F9 needs a full workspace and add no F9 resource. If G4 or G5 fails: stop and report.

## G1 attempted on Free Edition — 2026-12-22, FAILS CLOSED

The same smoke-test that failed F7's G1 on this Free Edition workspace (see `specs/008-region-row-filters/gates.md`, "G1 attempted on Free Edition") also fails F9's G1, G4 and G5 for the same reason: `is_account_group_member` only sees account-level groups, and Free Edition exposes no API to create them. The seven `retail-*` groups the app relies on for row filters, approvals and the sync identity cannot be created.

Consequence: this file's step 4 applies — F9 needs a full workspace. The F9 bundle resources (T023, T039, T044) stay OPEN, as does `databricks bundle validate` (T043), until the deploy moves to a Standard, Premium or Enterprise workspace.
