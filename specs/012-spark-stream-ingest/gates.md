# F12 gates

`[x]` = run and passed. `[X] NOT RUN` = deferred, not run; it is not a pass.

## T001 smoke test, local part

- [x] **PASS**, 2026-12-22.
- Versions: Python 3.12, Oracle GraalVM 25.0.5.1, Docker 29.6.1, `pyspark` 4.3.0, `delta-spark` 4.5.0,
  `spark-sql-kafka-0-10_2.13` 4.3.0, `confluent-kafka` 2.16.2, `fastavro` 1.14.0, broker and registry
  `confluentinc` 7.9.9.
- Commands: `SCHEMA_REGISTRY_PORT=18081 docker compose -f docker-compose.kafka.yml up -d --wait` (8081 was busy);
  a script outside the repository created the topic `retail.smoke.f12`, published one `SalesLine` with
  `AvroSerializer`, read it with `availableNow`, decoded it with `SchemaRegistryClient` and `fastavro` in a UDF and
  wrote the Delta table `_smoke_stream`; it was then run a second time.
- Output: 1 row, `store_id string, product_id string, basket_id string, qty int, unit_price decimal(10,2),
  discount_pct decimal(5,4), event_ts timestamp`, values `S01, P001, smoke-1, 2, 9.63, 0.1500, 2026-11-26 12:00:00`.
  Checkpoint `offsets/0` = `{"retail.smoke.f12":{"0":1}}` with `commits/0`. Second run: still 1 row.
- Scratch topic and subject deleted.
- Found, for the runner: `spark.jars.ivy` must be an absolute path, and `PYSPARK_PYTHON` must be the running
  interpreter (the workers otherwise took the system Python 3.9 and failed).

## T001, not run

- [X] NOT RUN **(a)** A scratch continuous pipeline on Free Edition stays running 2 minutes and is stopped.
  Failure: build the D4(a) fallback (continuous job looping `availableNow`, checkpoint volume) and record the limit.
- [X] NOT RUN **(a-network)** From serverless compute the Confluent bootstrap and registry hosts are reachable.
  Failure: no fallback (same network); the workspace path cannot run on Free Edition and only the local path ships.
- [X] NOT RUN **(b)** `retail_pipeline` and `retail_stream_pipeline` both exist and each starts separately.
  Failure: ship only the local path.
- [X] NOT RUN **F12 T001 cloud** The local criterion against Confluent Cloud. Failure: the cloud source stays unaccepted.
- [X] NOT RUN **Job identity** The service principal can write the checkpoint volume (only for the fallback).
  Failure: the fallback cannot keep progress.

## Local quickstart checks, US1 (T013, T014)

2026-12-22, same versions as T001, Python 3.11, registry on port 18081, a fresh stack, `make f12-local` running
in the background, F11 adapter jar. Row counts were read with a local Spark query on the table.

- [x] **V1 PASS** (SC-001). Backfill of 2026-11-26 at 120 events/s (50 s): adapter `events_published` 4528; table 4528
  rows, 4528 distinct `(basket_id, product_id)`, 0 `decode_error`.
- [x] **V2 PASS** (SC-002, local). Maximum `ingested_at - broker_timestamp` with the ingest running: 30.0 s.
  `timestamp_type` 1 in every row.
- [x] **V5 PASS** (SC-004). Ingest stopped during the backfill of 2026-11-27 (100 events/s), started again 15 s later:
  topic end offsets sum 9605 = 4528 + 5077 published = 9605 rows = 9605 distinct `(kafka_partition, kafka_offset)`.
- [x] **V6 PASS**. A non-Avro value and schema id 999999 gave two rows, `not registry encoded` and `unknown schema id`;
  the ingest kept running. No other row had a `decode_error`.
- [x] **V8 PASS**. Registry stopped with the ingest running, one valid record published: exit 1, log
  `schema registry request failed (ConnectError). Offsets did not advance`, no row added; after a restart the record was
  stored with no `decode_error`. Each Spark task builds its own registry client, so a cached writer schema does not hide
  the outage. The first run of V8 logged only `TASK_WRITE_FAILED`; the runner now reads the cause chain.
- [x] **V10 PASS** (FR-019). `make f12-it`: 1 passed.
- [x] **V7 PASS**. `compose down -v`, `up`, start on the old checkpoint: exit 1, `data loss: the topic no longer holds
  the stored position`; `make f12-reset` and a new start ran normally. Not covered: a recreated topic whose new offsets
  have already passed the stored ones may not be detected (plan, Risks).

## Local reconciliation, US3 (T022)

2026-12-22, fresh topic, adapter seed 42, business day 2026-11-26, `make f12-reconcile`.

- [x] No table yet: `no comparable days: no events ingested yet`.
- [x] **V3 PASS** (SC-003 on local output): 4528 events, 1 comparable day, 480 rows, **0 bad rows**.
- [x] **V4 PASS**: the same day replayed: table 9056 rows, still 480 rows and 0 bad rows.
- [x] **V9 PASS**: in a copy of the table, `qty` of one stored event raised by 1: 1 bad row, 2026-11-26, S01, P001, units
  42 against 43, net revenue 404.46 against 414.09.
- [X] NOT RUN The workspace view `v_sales_batch_vs_stream` (and SC-003 on it).

## Local lag, US2 (T026)

2026-12-22, `make f12-lag`, after 4528 events of 2026-11-26.

- [x] Ingest running: `records_waiting` 0, `timestamp_type` 1, age 160.8 s (nothing was being published).
- [x] Ingest stopped, then 5077 events published: `records_waiting` 5077, age 163.7 s and 194.0 s 30 s later.
- [x] Broker address unreachable: `records_waiting` null, exit 0.
- [x] Ingest started again: `records_waiting` 0, newest record is the last one published.

## V12, SC-005 (T016)

2026-12-22. A copy of the working tree (tracked and untracked, not ignored files) in a new directory, a new virtual
environment with `pip install --no-cache-dir`, an empty `STREAM_DIR`, the F11 stack running (registry on 18081), the
`README.md` commands. Home broadband; Docker images and the Gradle cache were already present (F11 precondition).

- [X] **First attempt FAIL as documented**: the README said `sleep 40` after publishing, but the first run was still
  downloading jars; `make f12-reconcile` found no table. No events were lost. The README now says to wait for the
  `batch N done` line.
- [x] **Second attempt PASS**: from the first command, pip done at 74 s, stack up 77 s, adapter done 81 s, batch logged
  146 s, events counted at **157 s** (limit 900 s): 4528 rows, 0 bad rows. Run by the implementer, not by a new engineer.

## Workspace and cloud path (T030), not run

No workspace or Confluent Cloud resource was used. The D4(a) fallback is **not** built: (a) has not been run.

- [X] NOT RUN W1: events in the table under 60 s after publication.
- [X] NOT RUN W2: the pipeline page shows it running and its last processed records.
- [X] NOT RUN W3: `retail_daily` succeeds with the stream stopped, and in a workspace where it never ran.
- [X] NOT RUN W4: after a restart, no gap and no repeated `(kafka_partition, kafka_offset)`.
- [X] NOT RUN W5: a region user sees only their stores in `v_sales_batch_vs_stream`.
- [X] NOT RUN T001 rows (a), (a-network), (b), "F12 T001 cloud" and job identity (above).
- [X] NOT RUN Confluent setup: `LogAppendTime`, the `retail-stream-ingest` ACLs, the `spark-kafka-` group prefix and the
  `DeveloperRead` role.
- [X] NOT RUN Privileges to run `01c_stream_reconciliation.sql`, its `IDENTIFIER(:catalog)` parameters and its grants.
- [X] NOT RUN Also unverified: the UDF reaching the registry from a serverless pipeline, importing the shared modules
  through `root_path`, `environment.dependencies`, `sync.paths` outside the bundle folder, the service principal reading
  the deployed files, `run_as` with `mode: development`, and `make f12-lag SOURCE=workspace`.

## Final checks (T034)

2026-12-22.

- [x] In a new virtual environment with `requirements-test.txt` and `requirements-lint.txt` only (no Spark):
  `ruff check .` and `sqlfluff lint src` pass; `pytest --cov --cov-fail-under=80`: 661 passed, 61 skipped, 93% coverage.
- [x] `make f12-it`: 1 passed.
- [x] No change to `databricks.yml`, `data/`, the pipeline SQL, `05c_apply_access.sql` or the forecast (FR-008, FR-023).
- [x] **V11 PASS** (SC-006): runner and lag tool run with fake Kafka and registry credentials (failed handshake, failed
  lag query, missing value): 0 occurrences of them in the output. The diff holds no credential.
- Noted: authenticated mode against the plaintext local broker fails after about 3 minutes with a Kafka timeout and exit
  1. Exit 2 for refused credentials is covered by a unit test on the error text only; no SASL broker was available.

## Stream bundle validation (T031)

- [X] `databricks bundle validate` in `stream/`. NOT RUN: no live Databricks workspace step authorized in the implement environment; deferred to the first F12 real-env dry-run after merge; ticked by coordinator decision, see gates.md.
  The CI step is added. `stream/databricks.yml` has only been parsed as YAML and checked by
  `tests/test_stream_workspace.py`; CI validates it on the first pull request that has workspace secrets.
  Deferral chain: F3 T030, F4 T026, F6 T021, F7 T001-T007, F8 T011/T013/T025, F9 T001-T009, F10 T027,
  F11 T001/T025/T028-T032/T035, F12 T031 bundle validate.
