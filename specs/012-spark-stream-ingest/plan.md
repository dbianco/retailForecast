# Implementation Plan: Streaming Ingest of Sales Events into Bronze

**Branch**: `feature/F12-spark-stream-ingest` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows the F11 plan.

## Summary

Two Spark paths read `retail.sales.line.v1` and append to `bronze_sales_stream`: a local PySpark script (Docker Kafka,
local Delta, the accepted path) and a continuous Lakeflow pipeline, `retail_stream_pipeline` (Confluent Cloud with SASL,
ships NOT RUN). Both use one decoding module built on the Confluent Schema Registry client. A separately run SQL file
creates the reconciliation view. The workspace resources live in their own bundle, `stream/`, so `databricks.yml` and
`retail_daily` do not change. Decisions and evidence: [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.11+ and SQL (Databricks dialect); JDK 17, 21 or 25 (25.0.3+) for local Spark, not 27

**Primary Dependencies**: `pyspark` 4.3.0, `delta-spark` 4.5.0, `spark-sql-kafka-0-10_2.13` 4.3.0,
`confluent-kafka[avro,schemaregistry]` (exact version pinned at implementation)

**Storage**: Delta. Local: `./tmp/stream/`. Workspace: `<catalog>.<schema>.bronze_sales_stream`

**Testing**: pytest with DuckDB for the view and fakes for the decoder (CI); Spark plus Docker integration test (manual,
skipped without `STREAM_IT=1`)

**Target Platform**: developer laptop with Docker; Databricks serverless pipelines (not verified)

**Project Type**: data pipeline

**Performance Goals**: queryable under 60 s after publication (30 s trigger locally)

**Constraints**: no secrets in source, configuration, logs or output; no change to the daily job or batch tables;
Free Edition allows one active pipeline per type and restricts outbound internet to trusted domains

**Scale/Scope**: about 25k events for the default adapter range, 2.5M for the full history

## Constitution Check

No constitution exists, so the gates come from `CLAUDE.md` and `docs/plan.md`.

| Gate | Before research | After design |
| --- | --- | --- |
| Code, comments, logs and test names in English | pass | pass |
| Batch tables, forecast, `data/` and `retail_daily` unchanged (FR-008, FR-023) | at risk | pass (separate bundle) |
| Every per-store table is filtered or not granted to region groups (F7) | required | pass |
| Track B: smoke test is T001, with a fallback | required | pass (below) |
| Track B: committed local-runnable demo | required | pass (`make f12-local`) |
| Free Edition check | required | pass with findings (below) |

## Free Edition check

- One active pipeline per type: stop the stream before `retail_daily`, start it afterwards (D1).
- Outbound internet is limited to trusted domains. Whether Confluent Cloud is reachable is **not verified**; if it is not,
  the workspace path cannot run on Free Edition. T001 (a-network) checks it.
- A continuous pipeline consumes the daily compute quota, and exceeding it stops all compute for the day. The
  documentation says to stop the stream after a demo.
- Whether a service principal can be created and used as `run_as` there is **not verified**.

## Design

### Ingest (FR-001 to FR-007, FR-011)

- `src/stream_decode_lib.py`: Confluent wire format to the contract columns, using the **writer** schema from the
  registry and mapping fields by name. A missing field becomes null, an added field is ignored.
- `src/stream_ingest_lib.py`: Kafka options from a settings object, and the one transformation from the Kafka source
  DataFrame to the [table columns](./contracts/stream-table.md). Both paths call it.
- Local `src/01b_stream_ingest.py`: `processingTime='30 seconds'`, Delta sink with checkpoint, `startingOffsets=earliest` and
  `failOnDataLoss=true` (in the shared Kafka options, so the workspace path gets them too). The `availableNow` variant is a
  comment.
- Workspace `src/pipeline/retail_stream_pipeline.py`: one streaming table, `continuous: true`, serverless, table property
  `pipelines.reset.allowed=false` so a full refresh cannot drop history the topic no longer holds. Secrets are read with
  `dbutils.secrets.get`.
- Settings and mode selection: [configuration contract](./contracts/configuration.md).

### Bad records and data loss

A record that cannot be decoded is stored in `bronze_sales_stream` with null contract fields, `decode_error` and
`raw_value`; it is counted by `decode_error IS NOT NULL` (and by a warn-only pipeline expectation) and excluded from the
view. A registry that is unreachable or refuses the credentials is **not** a bad record: the batch fails and offsets do
not advance. Lost progress or expired events fail the query (`failOnDataLoss`), locally with a logged error and a non-zero
exit, in the workspace as a failed update in the pipeline event log. Nothing is skipped automatically; the documented
recovery is an explicit reset.

### Broker time

The topic uses `message.timestamp.type=LogAppendTime`. Compose sets it on the local topic (also altering an existing
one); in Confluent Cloud the administrator sets it. The table keeps `timestamp_type`, so a topic left on create time is
visible, and the lag tool warns about it.

### Reconciliation and access (FR-012 to FR-015)

`src/01c_stream_reconciliation.sql`, run on demand by a `retail-hq` member as the job `stream_reconciliation` of the
`stream/` bundle. It creates `v_sales_batch_vs_stream` and `v_sales_stream_status`, then grants: the comparison view to
`account users` (it filters with `retail_can_see_region` through `dim_store`), the status view and `bronze_sales_stream`
to `retail-hq`. It needs the table, so it runs after the stream has started once. It is not in `05c` or in
`retail_pipeline.sql`: both run in the daily job, which must succeed when the table is absent. View rules:
[data model](./data-model.md).

**Who runs it**: the identity that deploys and runs `retail_daily` (owner of the schema, `silver_sales` and `dim_store`),
in `retail-hq`. Another identity needs `USE CATALOG`, `USE SCHEMA`, `CREATE TABLE` on the schema, `SELECT` on
`silver_sales` and `dim_store`, and `MANAGE` plus `SELECT` on `bronze_sales_stream`. The file grants the bronze table to
`retail-hq` before it creates the views.

The comparison is one `SELECT` between `-- comparison:begin` and `-- comparison:end` in that file, with unqualified table
names and no region; the view wraps it with the region join and filter. For local acceptance, `make f12-reconcile` runs
the extracted text in local Spark over the local table and the CSVs of `data/sales/` filtered by the silver rules.

### Lag (FR-016)

One JSON object from both paths, produced by `make f12-lag` (`src/stream_lag_lib.py`):
[lag contract](./contracts/lag.md). Spark does not commit offsets to a consumer group, so "records waiting" is broker end
offsets minus the next offsets that the ingest stored. F13 reads this instead of the consumer group API.

### Identity and security (FR-017, FR-018)

The pipeline's `run_as` is a service principal used by nothing else: `USE CATALOG`, `USE SCHEMA`, `CREATE TABLE` (it
then owns `bronze_sales_stream`, so it can append) and `READ` on the secret scope `retail_stream`. Ownership also allows
dropping that table, which is more than FR-018 asks and cannot be removed. No volume grant unless the D4(a) fallback is
built. Confluent Cloud: its own service account with read-only access, see
[configuration](./contracts/configuration.md).

## T001: smoke test (first task, before any code)

| Part | Pass criterion | Status |
| --- | --- | --- |
| Local | A record written with the Registry serializer to a topic on the local broker is decoded by the real client and written to a local scratch Delta table `_smoke_stream`: the row has the expected names and types, the checkpoint directory holds a committed offset, and a second run adds no row | NOT RUN |
| (a) | A scratch continuous pipeline on Free Edition stays running 2 minutes and is stopped | NOT RUN (needs a workspace) |
| (a-network) | From serverless compute the Confluent bootstrap and registry hosts are reachable | NOT RUN (needs a workspace) |
| (b) | Both pipelines exist and each starts separately | NOT RUN (needs a workspace) |
| Cloud | The local criterion against Confluent Cloud | NOT RUN, deferral "F12 T001 cloud" |
| Job identity | The service principal can write its progress storage (only for the fallback) | NOT RUN |

If (a) fails (the continuous pipeline is rejected): build the fallback (continuous job looping `availableNow`, checkpoint
volume) and record the limit. It is not built before that. If only (a-network) fails: no fallback (a job has the same
network); the workspace path cannot run on Free Edition and only the local path ships. If (b) fails: ship only the local
path.

## Spec review warnings (specify-review.md)

| Warning | Resolution |
| --- | --- |
| 1. Tools and files named in the spec | Accepted; F12 and D1-D5 require them. Spec unchanged. |
| 2. Workspace source not named | Confluent Cloud, Kafka `SASL_SSL` with `PLAIN`, registry over `https` with basic auth. |
| 3. No pass criterion for the Kafka smoke part | T001 table above; the job-identity check is NOT RUN. The F12 rule in `docs/plan.md` is amended. |
| 4. Broker receive time | Kept. `LogAppendTime`, set by compose locally and by the administrator in the cloud. |
| 5. Lag form for F13 | Lag contract; F13 amended. |
| 6. Bad records and data loss | See "Bad records and data loss"; tested locally (quickstart V6, V7). |
| 7. Where the view lives | `01c_stream_reconciliation.sql` in the `stream/` bundle, with its own grants. |
| 8. SC-003 on local output | Adopted: it follows from D2, under which only the local path is accepted. The workspace view stays NOT RUN. The coordinator can overrule. |

The spec's other open items: the local trigger is 30 s; the paths share the decoding and mapping modules but not the
runner, so FR-019 exercises the workspace's decoding code, while its execution there stays NOT RUN.

## Project Structure

```text
specs/012-spark-stream-ingest/   plan.md research.md data-model.md quickstart.md contracts/ (gates.md, tasks.md later)
stream/databricks.yml            own bundle: retail_stream_pipeline, job stream_reconciliation
src/stream_decode_lib.py  src/stream_ingest_lib.py  src/stream_lag_lib.py
src/01b_stream_ingest.py         local runner
src/stream_reconcile_local.py    local comparison
src/pipeline/retail_stream_pipeline.py
src/01c_stream_reconciliation.sql
Makefile  requirements-stream.txt
tests/test_stream_ingest_sql.py  tests/test_stream_decode.py  tests/test_stream_lag.py
tests/test_stream_ingest_avro.py (integration)
```

Modified: `docker-compose.kafka.yml` (timestamp type), `tests/sql_harness.py`, `requirements-test.txt`
(`confluent-kafka`), `.gitignore` (`tmp/`), `.env.example`, `.github/workflows/ci.yml` (also validate `stream/`),
`README.md`, `CONTRIBUTING.md`, `CLAUDE.md`, `adapters/pos-adapter/README.md` (topic setting in the cloud recipe).

Make targets: `f12-local`, `f12-reconcile`, `f12-lag`, `f12-reset`, `f12-it`, `f12-stop-stream`, `f12-start-stream`.

## Implementation order (for tasks.md)

T001 local; decoder with unit tests; ingest module and local runner with the compose change (US1); integration test;
view with DuckDB tests and local comparison (US3); lag; pipeline and bundle (US2, NOT RUN); CI and documentation.

## Risks

- Unverified in any workspace: Python UDF access to the registry from a serverless pipeline, importing the shared modules
  there (registered for pickling by value), `environment.dependencies`, and `sync.paths` outside the bundle folder.
  Fallback for decoding: the built-in `from_avro` with registry options.
- A Python UDF is slower than `from_avro`; acceptable at demo volume.
- Databricks recommends a continuous job around a pipeline; D1 chose the pipeline's continuous mode, which also means
  performance-optimized compute.
- One seed per topic (F11): replaying with another seed makes new basket ids and the view reports the day as different.
- A topic deleted and recreated may not be detected if the new offsets pass the stored ones; `make f12-reset` after any
  `compose down`.

## Complexity Tracking

| Addition | Why Needed | Simpler Alternative Rejected Because |
|----------|------------|--------------------------------------|
| Second bundle `stream/` | The service principal and secrets must not be required to deploy the daily demo | A resource in `databricks.yml` makes every `bundle deploy` depend on them |
| Python decoder instead of `from_avro` | One tested decoder for both paths; open-source Spark has no registry support | Two decoders leave the workspace one untested |

## Added by tasks

- CI validates `stream/` with the placeholder `stream_service_principal=00000000-0000-0000-0000-000000000000`; it only
  checks the bundle definition and is never deployed.
- SC-005 is checked by V12 of the quickstart.
