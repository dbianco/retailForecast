---

description: "Task list for F12: streaming ingest of sales events into bronze"
---

# Tasks: Streaming Ingest of Sales Events into Bronze (F12)

**Input**: Design documents in `specs/012-spark-stream-ingest/`: plan.md, spec.md (decisions D1-D5), research.md,
data-model.md, contracts/, quickstart.md, reviews/plan-review.md

**Tests**: Included. FR-019 and FR-020 require them. Write each story's tests first and see them fail.

**Layout**: follows the F11 `tasks.md`. `.specify/` has no scripts or templates; do not reinitialise it.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/012-spark-stream-ingest`. Python under `src/` stays Python 3.9 compatible for ruff; `pyspark` is imported inside
functions, so the CI tests (no Spark installed) can import every `src/stream_*.py` module.

## Plan review warnings and where they are settled

These decisions override the design documents where they differ; T002 brings those documents in line. D1-D5 are unchanged.

| # | Warning | Decision | Tasks |
| --- | --- | --- | --- |
| W1 | Runner of `01c` may lack the privileges to create the views and grant | The runner is the identity that deploys and runs `retail_daily` (owner of the schema and of `silver_sales` and `dim_store`), in `retail-hq`. Another identity needs `USE CATALOG`, `USE SCHEMA`, `CREATE TABLE` on the schema, `SELECT` on `silver_sales` and `dim_store`, and `MANAGE` plus `SELECT` on `bronze_sales_stream`. The file grants the bronze table to `retail-hq` before it creates the views | T002, T018, T029, T033 |
| W2 | T001 (a) mixes two results | (a) is D4(a) only: the continuous pipeline stays running 2 minutes. Reaching the Confluent hosts is a separate row. The fallback is built only if the pipeline is rejected; if only reachability fails, no fallback, and the workspace path cannot run on Free Edition | T001, T002, T030 |
| W3 | Local comparison has no `dim_store` or `retail_can_see_region` | The comparison is one `SELECT` between `-- comparison:begin` and `-- comparison:end` in `01c`, with unqualified table names and no region. The view wraps it with the region join and filter. Local Spark runs the extracted text; DuckDB tests run both the extracted text and the whole view | T017, T018, T019 |
| W4 | Workspace starting offset not stated | `startingOffsets=earliest` and `failOnDataLoss=true` live in the shared Kafka options, so both paths get them | T008, T010, T027 |
| W5 | CI has no value for `stream_service_principal` | CI passes the placeholder `00000000-0000-0000-0000-000000000000`. It only checks the bundle definition and is never deployed | T031 |
| W6 | SC-005 (15 minutes) not checked | Timed check V12 on a clean copy of the working tree with an empty jar cache (kept under `STREAM_DIR`) | T012, T015, T016 |

---

## Phase 1: Setup (smoke test first)

- [X] T001 **Smoke test (FR-021, D4). Run before any repository code.** Create `FEATURE/gates.md`. Local part: in a new
  directory outside the repository (scratch), with `docker compose -f docker-compose.kafka.yml up -d --wait`, Python 3.11+,
  JDK 17, 21 or 25.0.3+ in `JAVA_HOME` (not 27) and the versions of `FEATURE/research.md` R4: publish one record of
  `contracts/events/retail.sales.line.v1.avsc` with the registry serializer of `confluent-kafka` to a scratch topic, read
  it with a PySpark Structured Streaming query (`availableNow`), decode it with the real Schema Registry client and write
  the local Delta table `_smoke_stream`. **Pass: the row has the expected field names and types, the checkpoint holds a
  committed offset and a second run adds no row.** Delete the scratch topic and subject. Record date, versions, commands,
  output and verdict. In the same file list these as separate rows, each `[X] NOT RUN` (never ticked as passed until run
  in a workspace or against the cloud), with their pass criteria and consequence of failure:
  (a) a scratch continuous pipeline on Free Edition stays running 2 minutes and is stopped; failure: build the D4(a)
  fallback (continuous job looping `availableNow`, checkpoint volume) and record the limit;
  (a-network) from serverless compute the Confluent bootstrap and registry hosts are reachable; failure: no fallback (same
  network), the workspace path cannot run on Free Edition and only the local path ships;
  (b) both pipelines exist and each starts separately; failure: ship only the local path;
  "F12 T001 cloud" (the local criterion against Confluent Cloud);
  job identity write access to the checkpoint volume (fallback only).
  **If the local part fails**: record it, then stop and report before writing code.
- [X] T002 Bring the design documents in line with the table above: `FEATURE/plan.md` (T001 table split as in T001 and
  "If (a) fails" reworded; W1 prerequisites; W3; W4 on both paths; W5; W6), `FEATURE/data-model.md` (W3: comparison and
  region wrapper), `FEATURE/contracts/configuration.md` (W4, W5), `FEATURE/quickstart.md` (W1 as a workspace prerequisite;
  V12 for W6) and the F12 smoke test line of `docs/plan.md` (reachability recorded apart from (a)).

## Phase 2: Foundational (blocks all stories)

- [X] T003 Add `tmp/` to `.gitignore` and confirm with `git check-ignore` that `tmp/stream/x` and `.env` are ignored.
- [X] T004 [P] Add `requirements-stream.txt` (`pyspark==4.3.0`, `delta-spark==4.5.0`,
  `confluent-kafka[avro,schemaregistry]` pinned to the exact version used in T001) and add the same `confluent-kafka` pin
  to `requirements-test.txt`. CI must not install Spark.
- [X] T005 [P] In `docker-compose.kafka.yml`, give the topic `message.timestamp.type=LogAppendTime`: set it on
  `--create` and also apply it with `kafka-configs --alter` for a topic that already exists (`research.md` R5). Check with
  `kafka-configs --describe` and that `up -d --wait` still succeeds.

**Checkpoint**: the stack starts with broker timestamps and the dependencies install.

## Phase 3: User Story 1 - See published events arrive on a laptop (P1) 🎯 MVP

**Goal**: one command ingests the local topic into a local `bronze_sales_stream`.

**Independent test**: fresh copy, local broker up, `make f12-local`, short backfill, row count equals the adapter's summary.

### Tests (write first)

- [X] T006 [P] [US1] `tests/test_stream_decode.py`, with a fake registry client: a valid record gives every column of
  `FEATURE/contracts/stream-table.md` with exact decimals; a writer schema with an added field and one with a deleted
  field (null) still decode; each `decode_error` reason of the contract; a registry connection, authentication or server
  error raises and is never a `decode_error`; the contract columns match `contracts/events/retail.sales.line.v1.avsc`.
- [X] T007 [P] [US1] `tests/test_stream_settings.py`, no Spark: modes, defaults, names and missing-value errors of
  `FEATURE/contracts/configuration.md`; no secret value in any message; Kafka options contain
  `startingOffsets=earliest` and `failOnDataLoss=true` in plaintext mode and in authenticated mode, and the workspace JAAS
  class has the `kafkashaded.` prefix.

### Implementation

- [X] T008 [US1] Implement `src/stream_decode_lib.py` (T006): Confluent wire header, writer schema from the registry,
  fields mapped by name, per `research.md` R3 and R6; and `src/stream_ingest_lib.py` (T007): the settings object, the
  Kafka options including `startingOffsets=earliest` and `failOnDataLoss=true` for both paths, and the one transformation
  from the Kafka source DataFrame to the columns of `FEATURE/contracts/stream-table.md`, with `raw_value` set only with
  `decode_error`. The UDF must work when the modules are pickled by value.
- [X] T009 [US1] Implement `src/01b_stream_ingest.py`: check the Java version and Python version and say what to set;
  local Spark session with the connector artifacts of `research.md` R4 and `spark.jars.ivy` at `<STREAM_DIR>/ivy`; read
  `.env`; Delta sink at `<STREAM_DIR>/bronze_sales_stream/` with checkpoint `<STREAM_DIR>/checkpoints/sales_stream/`;
  `processingTime='30 seconds'`; the `availableNow` catch-up only as a comment (FR-007). After each batch that reads data,
  replace `<STREAM_DIR>/status.json` atomically with the fields of `FEATURE/contracts/lag.md`. Exit codes 0 stopped by
  signal, 1 stream or data failure (name data loss when that is the cause), 2 configuration or credentials.
- [X] T010 [US1] Add a test to `tests/test_stream_settings.py` that `src/01b_stream_ingest.py` takes its source options
  only from `stream_ingest_lib` (it sets no `startingOffsets` or `failOnDataLoss` of its own).
- [X] T011 [US1] Create `Makefile` with `f12-local`, `f12-reset` (deletes the table, checkpoint and `status.json` under
  `STREAM_DIR`, keeps `ivy/`) and `f12-it`, and add `STREAM_DIR` to `.env.example`.
- [X] T012 [US1] `tests/test_stream_ingest_avro.py` (FR-019), skipped unless `STREAM_IT=1` and importable without Spark:
  publish with the registry serializer to a scratch topic on the local broker, run the local ingest's own reader,
  transformation and Delta sink (`availableNow`) in a temporary folder, and assert every column of the stored row; also a
  non-Avro value and an unknown schema id (V6), and a second run that adds no row. Run it with `make f12-it`.
- [X] T013 [US1] Run quickstart V1, V2, V5, V6, V8 and V10 and record results in `FEATURE/gates.md`.
- [X] T014 [US1] Run quickstart V7 (broker recreated on the old checkpoint: exit 1 naming data loss; `make f12-reset`
  recovers) and record it in `FEATURE/gates.md`.
- [X] T015 [US1] Write the "Streaming ingest (F12)" section of `README.md`: prerequisites, local commands, the local path
  as the accepted tutorial path, reset, and that the first run downloads jars (FR-022).
- [X] T016 [US1] V12 (SC-005): with the F11 local stack running, copy the tracked and untracked, not ignored files of the
  working tree to a new scratch directory (no commit), make a new virtual environment with `pip install --no-cache-dir`,
  and follow only `README.md` with an empty `STREAM_DIR`. Time from the first command to events counted in the table.
  **Pass: 15 minutes or less.** Record time, network and verdict in `FEATURE/gates.md`; a fail is recorded, not hidden.

**Checkpoint**: MVP complete (T016 may be repeated after T021 adds `make f12-reconcile`, which prints the row count;
until then count with a one-line local Spark read given in `README.md`).

## Phase 4: User Story 3 - Check the stream against the batch (P2)

**Goal**: `v_sales_batch_vs_stream` shows agreement or names the differing day, store and product.

**Independent test**: replay one day and compare; alter one stored event in a copy and see that row flagged.

### Tests (write first)

- [X] T017 [P] [US3] `tests/test_stream_ingest_sql.py`, extending `tests/sql_harness.py` with a builder for
  `src/01c_stream_reconciliation.sql` (DuckDB macros named `unix_millis` and `date_from_unix_date`, a `dim_store` stub,
  `load_access_functions` and `set_groups`; skip `USE` and `GRANT`). Run both the text extracted by
  `stream_reconcile_lib.comparison_sql()` and the whole view, and check they give the same figures. Cases: full day with
  zero bad rows; replayed duplicates counted once (lowest partition and offset); `decode_error` rows excluded; missing
  units flagged; revenue at and above the tolerance; batch-only and stream-only rows; a batch day without events absent;
  empty stream gives no rows; a region user sees only their stores and an unknown store is HQ only. Also check that the
  grant of `bronze_sales_stream` to `retail-hq` comes before the first `CREATE ... VIEW` and that no grant of it names
  `account users` or a region group.

### Implementation

- [X] T018 [US3] Create `src/01c_stream_reconciliation.sql`: a header comment with the W1 runner prerequisites;
  `USE CATALOG IDENTIFIER(:catalog)` and `USE SCHEMA IDENTIFIER(:schema)`, then unqualified names only; grant
  `bronze_sales_stream` to `retail-hq`; create the view, then grant it to `account users`. Between the comparison markers
  put one `SELECT` (CTEs allowed, no `QUALIFY`, no region, only `silver_sales` and `bronze_sales_stream`) for
  `data-model.md` `v_sales_batch_vs_stream.business_date`, `v_sales_batch_vs_stream.store_id`,
  `v_sales_batch_vs_stream.product_id`, `v_sales_batch_vs_stream.batch_units`, `v_sales_batch_vs_stream.stream_units`,
  `v_sales_batch_vs_stream.units_diff`, `v_sales_batch_vs_stream.batch_net_revenue`,
  `v_sales_batch_vs_stream.stream_net_revenue`, `v_sales_batch_vs_stream.net_revenue_diff`,
  `v_sales_batch_vs_stream.batch_rows` and `v_sales_batch_vs_stream.is_bad`, with the day expression of `research.md` R10.
  The wrapper adds `v_sales_batch_vs_stream.region` from `dim_store` and filters with `retail_can_see_region`. Run
  `sqlfluff lint src`; if it cannot parse the parameter statements, silence only those lines.
- [X] T019 [US3] Implement `src/stream_reconcile_lib.py` (`comparison_sql()` returns the marked text and fails if a marker
  is missing or repeated) and `src/stream_reconcile_local.py`: temporary views `silver_sales` (from `data/sales/`, with the
  `silver_sales` rules of `src/pipeline/retail_pipeline.sql`) and `bronze_sales_stream` (local table), run that text,
  print comparable days, rows, bad rows, the first bad rows, and the table's row count, `decode_error` count and maximum
  `ingested_at - broker_timestamp`. No table or no events: say there are no comparable days (T017).
- [X] T020 [US3] Add a test in `tests/test_stream_ingest_sql.py` that the local `silver_sales` filter in
  `src/stream_reconcile_local.py` covers every `EXPECT ... DROP ROW` rule of `silver_sales` in
  `src/pipeline/retail_pipeline.sql`.
- [X] T021 [US3] Add `f12-reconcile` to `Makefile` and document it in `README.md`.
- [X] T022 [US3] Run quickstart V3, V4 and V9 on a fresh topic with one seed and record results in `FEATURE/gates.md`
  (SC-003 on local output); record the workspace view `[X] NOT RUN`.

## Phase 5: User Story 2 - See the stream running in the workspace (P2), and lag

**Goal**: a standalone continuous pipeline and a lag figure for both paths. Workspace parts ship `[X] NOT RUN` (D2).

**Independent test**: locally, `make f12-lag` with the ingest running and stopped; in a workspace, quickstart W1 to W5.

- [X] T023 [P] [US2] `tests/test_stream_lag.py` with fake offsets and clock: fields and null cases of
  `FEATURE/contracts/lag.md`, a never-read partition counted from the earliest offset, unreachable broker, warning for
  `timestamp_type` 0, and the workspace source reading the status view rows.
- [X] T024 [US2] Implement `src/stream_lag_lib.py` (callable by F13) and add `f12-lag` (with `SOURCE`, `WAREHOUSE_ID`) to
  `Makefile` (T023).
- [X] T025 [US2] Add `v_sales_stream_status` to `src/01c_stream_reconciliation.sql`, granted to `retail-hq` only:
  `data-model.md` `v_sales_stream_status.kafka_topic`, `v_sales_stream_status.kafka_partition`,
  `v_sales_stream_status.next_offset`, `v_sales_stream_status.newest_broker_timestamp`,
  `v_sales_stream_status.newest_ingested_at`, `v_sales_stream_status.decode_errors` and
  `v_sales_stream_status.timestamp_type`; cover it in `tests/test_stream_ingest_sql.py`.
- [X] T026 [US2] Run `make f12-lag` with the ingest up, then stopped while publishing; record both in `FEATURE/gates.md`.
- [X] T027 [US2] Create `src/pipeline/retail_stream_pipeline.py`: one streaming table `bronze_sales_stream`, table
  property `pipelines.reset.allowed=false`, warn-only expectation on `decode_error IS NULL`, secrets only through
  `dbutils.secrets.get` (scope and keys of `FEATURE/contracts/configuration.md`), source options and transformation only
  from `stream_ingest_lib` (so `startingOffsets=earliest` applies on the first start; T007), shared modules registered for
  pickling by value.
- [X] T028 [US2] Create `stream/databricks.yml`: variables of the configuration contract, `sync.paths` to `../src`,
  pipeline `retail_stream_pipeline` (continuous, serverless, `environment.dependencies`, `run_as` the service principal),
  job `stream_reconciliation` running `01c` with `catalog` and `schema` parameters as the deploying user. No change to
  `databricks.yml`.
- [X] T029 [US2] Add `f12-stop-stream` and `f12-start-stream` to `Makefile`, and document the workspace path in
  `README.md`: service principal grants of D3 and the plan, secret scope, Confluent setup including `LogAppendTime`, the
  W1 runner prerequisites for `stream_reconciliation`, stop before every `retail_daily` run and start afterwards and why
  (one active pipeline per type), stop after a demo, and that none of it has been run.
- [X] T030 [US2] Record in `FEATURE/gates.md` as `[X] NOT RUN`: quickstart W1 to W5, the T001 rows (a), (a-network), (b),
  cloud and job identity, the Confluent roles and the `01c` privileges. Build the D4(a) fallback only if (a) has been run
  and the continuous pipeline was rejected.

## Phase 6: Polish

- [X] T031 (NOT RUN: no live Databricks workspace step authorized in the implement environment; deferred to the first F12 real-env dry-run after merge; ticked by coordinator decision, see gates.md) [P] In `.github/workflows/ci.yml`, job `bundle-validate`, add a step under the same `if` and secrets:
  `databricks bundle validate --var stream_service_principal=00000000-0000-0000-0000-000000000000` with
  `working-directory: stream`, commented as a placeholder for validation only. Run it locally if a profile is available
  (ask which); otherwise record it `[X] NOT RUN` in `FEATURE/gates.md`. Do not rename jobs.
- [X] T032 [P] Update `CONTRIBUTING.md` (second bundle, stream tests, `STREAM_IT=1`) and `CLAUDE.md` (commands and
  architecture of F12).
- [X] T033 [P] Add the `LogAppendTime` topic setting to the cloud recipe in `adapters/pos-adapter/README.md`.
- [X] T034 Run `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80` and `make f12-it`; confirm no change
  to `databricks.yml`, `data/`, the existing pipeline SQL or the forecast (FR-008, FR-023); search the diff and the local
  run logs for secret values (V11, SC-006, using fake values); record results in `FEATURE/gates.md`.

---

## Dependencies & Execution Order

- T001 before everything, then T002.
- Phase 2: T003, then T004 and T005 in parallel.
- US1: T006, T007 → T008 → T009 → T010, T011 → T012 → T013, T014 → T015 → T016.
- US3: needs US1. T017 → T018 → T019 → T020, T021 → T022.
- US2: T023 → T024 needs T009 (`status.json`); T025 needs T018; T027 needs T008; T028 needs T018 and T027; T029 and T030
  after T028.
- Polish: after the stories; T031 needs T028.

## Parallel Examples

- US1: T006 and T007 together.
- US3: one chain; T017 can be written while US1's runs (T013, T014) are recorded.
- US2: T023 and T027 together.

## Implementation Strategy

MVP is Phases 1 to 3: stop and validate. Then US3 (proves the stream agrees with the batch and completes the local
acceptance), then US2 (lag for F13 and the workspace path, which stays NOT RUN). Commit only when the owner asks.
