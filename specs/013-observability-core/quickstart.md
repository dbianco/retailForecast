# Quickstart: validating the observability core

Run from the repository root. Needs the F11 and F12 prerequisites (Docker, JDK, `requirements-stream.txt`).

## Setup

```bash
cp observability/local/.env.example observability/local/.env    # set the two passwords
docker compose -f docker-compose.kafka.yml up -d --wait
make f12-local                                                  # own terminal
docker compose -f observability/local/compose.yml up -d
```

## Checks

| # | Do | Expect |
| --- | --- | --- |
| V1 | `make f13-backfill`, open `http://localhost:3000` | dashboard already there; both main panels live (US1, SC-001) |
| V2 | Wait after the adapter exits | publish history stays; offset age keeps moving |
| V3 | `make f13-alert-demo`, then `docker compose -f observability/local/compose.yml logs webhook` | firing 5 to 6 min after the last ingested record, then resolved; consumer running (SC-002, SC-003) |
| V4 | Stop the stack and the broker, start only the stack without workspace settings | starts; records waiting and reconciliation absent, not zero (SC-004) |
| V5 | Run `make f13-alert-demo` with no consumer running | fails at once with a message |
| V6 | `make f13-backfill` with port 9404 already taken | warning, same summary and exit code 0 (FR-006) |
| V7 | Search logs, `/metrics` and `git diff` for the `.env` secrets | none (SC-005) |

## Automated

```bash
pytest tests/observability tests/test_stream_ingest_sql.py
./gradlew :pos-adapter:test
docker compose -f observability/local/compose.yml run --rm --entrypoint promtool prometheus test rules /etc/prometheus/rules_test.yml
```

## Workspace (NOT RUN)

### Create the observer principal

1. As a workspace admin, in the Databricks UI: Settings → Identity and access → Service principals → Add service principal. Name it `retail-stream-observer`. No group memberships.
2. On the new principal: Secrets → Generate OAuth secret. Copy the client ID and secret — these become `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` in `observability/local/.env`. Put `DATABRICKS_HOST` there too (`https://<workspace>.cloud.databricks.com`).
3. Grant the observer `CAN USE` on the shared SQL warehouse: Compute → SQL Warehouses → the warehouse → Permissions → Add `retail-stream-observer` with `Can use`.
4. Pass the principal's application ID (visible on the principal's page) as `--var observer_principal_id=<app-id>` to the `databricks bundle deploy` and `databricks bundle run grant_observer` commands below. There is no `stream/databricks.yml.local` or `.override` file; all the operator supplies at run time is the `--var` flags.

### Run the grants

`src/01c_stream_reconciliation.sql` (which creates `v_sales_comparison_all`, `v_stream_reconciliation_health` and widens the grant on `v_sales_stream_status`) is run by the on-demand `stream_reconciliation` job in the F12 stream bundle — but F13 adds the health view + grant widening to that file, so an F12-deployed workspace must be redeployed from F13's source before running the job, otherwise the old `01c` runs and the health view never gets created. Order:

```
cd stream
databricks bundle deploy --target dev \
  --var stream_service_principal=<stream-pipeline-service-principal> \
  --var observer_principal_id=<observer-app-id>
databricks bundle run stream_reconciliation --target dev \
  --var stream_service_principal=<stream-pipeline-service-principal>   # runs the F13 version of 01c
databricks bundle run grant_observer --target dev \
  --var stream_service_principal=<stream-pipeline-service-principal> \
  --var observer_principal_id=<observer-app-id>
```

Both `stream_reconciliation` and `grant_observer` require `--var stream_service_principal=<...>` because the F12 stream bundle declares that variable without a default (F12 ships this way). `observer_principal_id` is required by F13's `grant_observer` only.

Two separate principal IDs here:

- `stream_service_principal` is F12's existing variable; it is the service principal that owns the continuous `retail_stream_pipeline`. The F13 PRD does NOT change this variable — the commands above pass it because the F12 bundle still requires it (no default was added).
- `observer_principal_id` is the new F13 variable; it is the observer principal's application ID. Its default is an empty string, so `bundle validate` on CI stays green without it; `grant_observer` asserts it is non-empty at run time and fails loudly if it was forgotten.

There is no `stream/databricks.yml.local` or `.override` file — the values are supplied strictly through `--var` on the command line (or an operator-local shell script that wraps the commands).

### Verify
As the observer: both views return rows and `v_sales_batch_vs_stream` returns none. With `LAG_SOURCE=workspace`, the
reconciliation series equal the sums over the comparison read as `retail-hq` (US3), and
`make f13-alert-demo LAG_SOURCE=workspace` stops and restarts the workspace stream (run `make f13-restart-exporter LAG_SOURCE=workspace` first if the exporter is currently running against the local source).
