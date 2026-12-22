# Research: Forecast Review and Approval App

Docs read on 2026-12-21. Nothing was run in a workspace: no profile was chosen and planning creates no resources.

## Free Edition availability

| Capability | What the docs say | Status |
| --- | --- | --- |
| Databricks Apps | Up to 3 apps; each stops 24 hours after start or redeploy | Documented |
| Lakebase | 1 project per account, scale-to-zero | Documented |
| App acting as the signed-in user ([auth](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth)) | Row filters apply; the [limitations page](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations) neither lists nor excludes it; an admin setting can disable it | **Unconfirmed: gate G1** |
| Lakebase Change Data Feed ([docs](https://docs.databricks.com/aws/en/oltp/projects/change-data-feed)) | Public Preview; destinations on default storage are not supported, and the Free Edition catalog uses default storage | Not usable without an external location |
| Registering Lakebase as a Unity Catalog catalog ([docs](https://docs.databricks.com/aws/en/oltp/projects/register-uc)) | Read-only catalog, queried from serverless; needs `CREATE CATALOG` | Documented; not stated for Free Edition: **gate G3** |

The gates below MUST pass before implementation starts (`docs/plan.md`, "Free Edition check"). If G1, G2 or G3 fails on Free Edition, the README states that F9 needs a full workspace, and the bundle resources of F9 are not added to the default deployment. There is no fallback that weakens FR-002.

| Gate | Check |
| --- | --- |
| G1 | An app with user authorization queries `dim_store` with the forwarded token and returns only the caller's regions (non-admin user) |
| G2 | The bundle deploys a Lakebase project and an app bound to it; the app's service principal connects and creates a schema, table, view and trigger |
| G3 | The bundle registers the database as a catalog and a serverless job reads a view owned by the app's service principal |
| G4 | The `retail-*` groups can be created and `is_account_group_member` is true for a member under user authorization (also F7 gates G1 to G7, still deferred) |
| G5 | `INSERT ... WHERE NOT EXISTS` into a table with a row filter works for a `retail-hq` job identity |

None of the gates has been run: see [gates.md](./gates.md).

## Decisions

### Identity and entitlement
- **Decision**: all lakehouse reads use the signed-in user's forwarded token on the SQL warehouse. The allowed stores are the rows of `dim_store` that the user can see; the user name is `current_user()` from the same token. Both are re-read on every write. Scope: `sql:restricted-query`, or `sql` if the connector cannot use the narrower one (checked in G1).
- **Rationale**: F7 row filters enforce FR-002 without repeating the group logic; the app's service principal needs no lakehouse grant at all.
- **Alternatives**: service principal reads with group checks in Python (duplicates F7, a bug exposes every region); trusting `x-forwarded-email` (not tied to the data permissions).

### Change records
- **Decision**: Lakebase, written by the app's service principal through its `postgres` app resource, with short-lived tokens from `generate_database_credential`. One append-only table; constraints and triggers enforce order, lock and immutability.
- **Rationale**: no stored secret (FR-014); the lock holds even if app code is wrong or two sessions race (FR-010, FR-012).
- **Alternatives**: one Postgres role per user (role setup per planner); a mutable "line" row plus a history table (two writes to keep consistent).

### Copy to the lakehouse
- **Decision**: register the database as a catalog (`postgres_catalogs`); job `retail_sync_approvals` inserts approved lines that are not yet in `gold_forecast_approved`.
- **Rationale**: no credentials, plain SQL, repeatable without duplicates; approved lines never change, so insert-only is enough.
- **Alternatives**: Change Data Feed (default storage, preview); a job connecting to Postgres with psycopg (more code and grants); the app writing Delta on approval (needs write grants, loses approvals when the write fails); `MERGE` (more row-filter restrictions, nothing to update).

### Where the table, filter and grant live
- **Decision**: `05c_apply_access.sql` creates `gold_forecast_approved` if missing, sets the row filter, then grants. The daily job runs the sync **after** `apply_access`, as a `run_job_task` of `retail_sync_approvals`.
- **Rationale**: keeps the F7 rule in one file (FR-017); a sync failure blocks nothing else; one job with `max_concurrent_runs: 1` and queueing serialises daily and on-demand runs.

### App technology
- **Decision**: Streamlit, with all rules in a plain Python service module; `psycopg` and `databricks-sql-connector`.
- **Rationale**: smallest code for one screen; the rules are testable without a browser. No HTTP API is exposed, so "a direct request" (US3, SC-004) is tested against the service and against the database.
- **Alternatives**: Dash or Flask (more wiring for the same screen).

### Load time (SC-001)
- **Decision**: one aggregate query per store and week, plus one Postgres query; per-session cache of forecast reads for 60 seconds; writes never use the cache.
- **Note**: cold starts of the warehouse and Lakebase are outside SC-001, as the spec says. The specify review asked for this to be accepted explicitly.

### Testing
- **Decision**: unit tests for the service with fake repositories; schema, triggers and view tested on a real Postgres (service container in the CI `test` job, skipped locally when `REVIEW_TEST_DSN` is unset); sync and access SQL in DuckDB through `tests/sql_harness.py`.
- **Rationale**: DuckDB has no triggers, and the lock is the riskiest rule.

## Definitions the spec review asked for

- **Model value**: the sum of `forecast_units` for store, category and week in the run shown when the record was made. The published `model_value` is the one of the approval record.
- **Original value**: the line's current value just before the change (previous adjusted value, else the model value).
- **Approved value**: a whole number: the adjusted value, else the model value rounded half up.
- **Edge case "store of the change service"**: read as "the data store of the change records".

FR-003 (every region group member may approve) and FR-007 (B2B shown beside) are taken as written; both were decided without the coordinator's answer and remain open to change.

## Known risks

- The forwarded token is read when the Streamlit session connects and can expire; on an authorization error the app asks the user to reload.
- Unity Catalog caches Lakebase metadata; the first sync after the schema is created may not see it.
- The registered catalog shows unfiltered records. It stays owned by the deploying identity with no grants.
