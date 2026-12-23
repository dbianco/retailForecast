# Feature Specification: Streaming Ingest of Sales Events into Bronze

**Feature Branch**: `feature/F12-spark-stream-ingest`

**Created**: 2026-12-22

**Status**: Completed (2026-12-22), workspace gates pending

**Input**: User description: "F12. Spark Structured Streaming ingest from Kafka to bronze Delta" (full text: `docs/plan.md`, section F12). Where "Decisions and planning constraints" differs from it, the decisions win.

## User Scenarios & Testing *(mandatory)*

The user is an onboarding engineer who has published sales events with the F11 adapter and now wants to see them arrive in the lakehouse and agree with the daily batch.

### User Story 1 - See published events arrive on a laptop (Priority: P1)

With the F11 local broker and schema registry running, the engineer starts the local ingest with one command, runs the adapter, and finds the events in a local `bronze_sales_stream`.

**Why this priority**: It needs no account, teaches the whole pattern, is the accepted path of this feature, and F13 builds its alert demo on it.

**Independent Test**: On a fresh clone, start the local broker and the local ingest, run a short backfill and count the rows written.

**Acceptance Scenarios**:

1. **Given** the local broker is up, **When** the ingest is started and the adapter runs for 30 seconds, **Then** every published event is in `bronze_sales_stream` with the fields and types of the event contract.
2. **Given** a running ingest, **When** new events are published, **Then** they appear without restarting it.
3. **Given** an ingest stopped while events are still being published, **When** it is started again, **Then** it continues from where it stopped, with no event lost or written twice.

---

### User Story 2 - See the stream running in the workspace (Priority: P2)

The engineer opens the workspace and sees a stream ingest running on its own, apart from the daily batch, and keeping `bronze_sales_stream` up to date. To run the daily batch on Free Edition, the engineer stops the stream, runs the batch and starts the stream again.

**Why this priority**: It is the production shape of the story. It ships without having been run (see FR-018).

**Independent Test**: In a workspace with a reachable source, start the stream, publish a short backfill and check the table, the running state and the lag; then stop it, run the daily job and restart it.

**Acceptance Scenarios**:

1. **Given** the stream is running, **When** the adapter publishes for 30 seconds, **Then** the events are in `bronze_sales_stream` less than 60 seconds after publication.
2. **Given** the stream is running, **When** the engineer opens the workspace, **Then** they can see that it is running, what it last processed and how far behind it is.
3. **Given** the stream is stopped, **When** the daily job runs, **Then** it completes as before this feature, whether or not the stream has ever run.
4. **Given** the daily job has finished, **When** the stream is started again, **Then** it ingests what was published meanwhile, with no event lost or written twice.

---

### User Story 3 - Check the stream against the batch (Priority: P2)

The engineer queries `v_sales_batch_vs_stream` for a replayed business day and sees that the stream and the batch agree.

**Why this priority**: It proves the stream is trustworthy, and F13 shows the difference.

**Independent Test**: Replay one day and query the view; then remove or alter one event and check that the view reports it.

**Acceptance Scenarios**:

1. **Given** a fully replayed day, **When** the view is queried, **Then** it reports zero bad rows.
2. **Given** the same day replayed twice, **When** the view is queried, **Then** duplicate events do not change the totals.
3. **Given** a day with missing units, **When** the view is queried, **Then** the affected store and product are reported as bad with both figures and the difference.
4. **Given** a user limited to some regions, **When** they query the view, **Then** they see only stores of those regions.

---

### Edge Cases

- A record that cannot be decoded (not registry-encoded, unknown schema, corrupt) is counted and kept visible for diagnosis; it does not stop the stream and is not silently dropped.
- A new backward-compatible version of the contract is published while the stream runs: events of both versions are ingested.
- The broker or registry is unreachable or not provisioned: the failure is visible and names the problem without printing secrets; restarting resumes without loss.
- The stored progress is lost or the topic no longer holds the events after it: this is reported rather than skipping data silently.
- The stream is left running when the daily job starts on Free Edition: the batch refresh may not be able to start (behaviour not verified); the documented steps say to stop the stream first.
- The stream stays stopped longer than the topic keeps events: those events are lost to the stream; the batch is unaffected.
- No events have ever arrived: the table is empty or absent, the daily job still completes, and the reconciliation reports no comparable days, not zero differences for every batch day.
- A day is only partly replayed: it is reported as different.

## Requirements *(mandatory)*

### Functional Requirements

**Ingest**

- **FR-001**: The ingest MUST read the topic `retail.sales.line.v1`, decode each record with its schema from the schema registry and append it to `bronze_sales_stream`. No catalog, schema or location is hard-coded.
- **FR-002**: Each row MUST carry all contract fields with their types (decimals exact), the time the broker received the record, the ingest time and the record's topic, partition and offset. The workspace and local paths MUST produce the same columns and types.
- **FR-003**: The ingest MUST resume from its stored progress after a stop or failure without losing or duplicating records still held by the topic.
- **FR-004**: There MUST be two ingest paths: a workspace one and a local one that works offline.
- **FR-005**: The workspace ingest MUST be a standalone process that only fills `bronze_sales_stream`, stays running until stopped and processes events as they arrive.
- **FR-006**: The local ingest MUST stay running and pick up new events about every 30 seconds until stopped.
- **FR-007**: A once-a-day catch-up variant MUST be documented as a comment and MUST NOT be what ships.
- **FR-008**: The existing batch refresh and daily job MUST be unchanged by the workspace ingest, and the daily job MUST complete whether or not the stream has ever run.
- **FR-009**: On Free Edition the operator MUST be able to stop and start the workspace ingest with one command each, and the documentation MUST say to stop it before each daily run and start it afterwards, and why.

**Local path**

- **FR-010**: One committed command MUST start the local ingest against the F11 local broker and registry, with its data and progress kept in a local folder that version control ignores.
- **FR-011**: The connection security (authenticated or plaintext) MUST be chosen by configuration from the environment.

**Reconciliation and monitoring**

- **FR-012**: `v_sales_batch_vs_stream` MUST compare, per business day, store and product, the batch `silver_sales` with the stream: units, and net revenue computed as in F11 (`qty x unit_price x (1 - discount_pct)`, rounded after summing), with both values, the differences and a bad-row flag.
- **FR-013**: A row is bad when units differ, or net revenue differs by more than 0.01 USD per batch source row.
- **FR-014**: The view MUST count each `(basket_id, product_id)` once, and MUST compare only business days that have stream events.
- **FR-015**: The view MUST follow the F7 rules: filtered by the viewer's regions and granted explicitly.
- **FR-016**: Each path MUST expose its lag (age of the newest processed record, and records waiting) in a form F13 can read.

**Security**

- **FR-017**: Cloud credentials MUST come from the workspace secret store (locally from the ignored `.env`), and MUST NOT appear in source, configuration values, logs or output.
- **FR-018**: The workspace ingest MUST run as its own service identity, used by nothing else. Its rights are limited to: use of the catalog and schema, creating and appending to `bronze_sales_stream`, and reading its own secrets. Only if the fallback of the decisions below is used, it also gets write access to the progress storage.

**Verification and delivery**

- **FR-019**: A committed integration test MUST publish a record with the registry's serializer to the local broker, read it through the local ingest's decoding logic with a real decoder and registry client, and assert the stored row. A shape-only test does not satisfy it.
- **FR-020**: Tests of the reconciliation view's comparison MUST run in the existing CI checks.
- **FR-021**: The first task MUST be the smoke test T001 defined below, recorded in `gates.md`.
- **FR-022**: The documentation MUST describe both paths, state that the local one is the accepted tutorial path, and state the Free Edition constraint.
- **FR-023**: The F4 forecast and the existing batch tables MUST be unchanged; batch stays the system of record.

Acceptance of F12 rests on the local path. Nothing may claim that the cloud or workspace ingest works until it has been run.

### Key Entities

- **Sales line event**: the F11 contract record; identified by basket and product.
- **Stream bronze row**: one received event plus where and when it was received.
- **Reconciliation row**: batch and stream totals for one business day, store and product, with differences and a flag.
- **Ingest progress**: the stored position of the stream and its lag.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After a 30-second adapter run, 100% of published events are in `bronze_sales_stream`.
- **SC-002**: With the ingest running, an event is queryable less than 60 seconds after publication (measured locally for acceptance; the workspace measurement is NOT RUN).
- **SC-003**: For a fully replayed day, the reconciliation comparison reports zero bad rows (for acceptance, on local ingest output against the valid source rows; on the workspace view it is NOT RUN).
- **SC-004**: Stopping and restarting the ingest mid-run loses and duplicates zero events.
- **SC-005**: A new engineer with the F11 local stack running sees events in the local table within 15 minutes following the documentation.
- **SC-006**: No credential appears in the repository or in any log line.

## Decisions and planning constraints

**Decided by the coordinator (2026-12-22).** These replace the choices the F12 worker had applied, and supersede the `processingTime` wording in `docs/plan.md` F12, which the plan stage will amend.

### D1. Trigger and workspace path (option B1)

- The workspace path is a new standalone Lakeflow pipeline, `retail_stream_pipeline`, in continuous mode on serverless. It only ingests `bronze_sales_stream` from Kafka.
- The existing retail pipeline keeps its triggered refresh, so `retail_daily` is unchanged.
- This replaces the continuous job that looped an `availableNow` catch-up.
- Two code paths are kept: local PySpark Structured Streaming (offline tutorial, same schema) and the workspace pipeline.
- **Free Edition constraint**: it allows [one active pipeline per pipeline type](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations). The operator stops the stream pipeline before each `retail_daily` run and restarts it afterwards. Planned commands: `databricks pipelines stop`, and the make targets `f12-stop-stream` and `f12-start-stream`.
- Why not `processingTime`: [serverless notebooks and jobs reject it](https://docs.databricks.com/aws/en/compute/serverless/limitations).

### D2. Acceptance (option A)

- Local Docker Kafka is the committed acceptance path.
- Cloud and workspace ingest ship marked `[X] NOT RUN` in `gates.md`, as in F7, F9, F10 and F11. The mark records a deferral, not a pass.

### D3. Ingest identity

- Approved: create and append to `bronze_sales_stream`, and read its own secrets from Databricks Secrets.
- `retail_stream_pipeline` runs as its own service principal.

### D4. Smoke test T001

- (a) Free Edition serverless accepts a continuous pipeline: a scratch pipeline stays running for 2 minutes, then is stopped. If it fails, F12 falls back to a continuous job looping `availableNow`, and `gates.md` records the limit.
- (b) `retail_pipeline` (triggered) and `retail_stream_pipeline` (continuous) can both exist and each be started separately. If it fails, F12 ships only the local path and the workspace pipeline is NOT RUN.
- Kafka part: runs locally against the F11 Docker Kafka and Schema Registry with the real Avro decoder and Schema Registry client, not a shape stub.
- Cloud run: `[X] NOT RUN`, appended to the deferral chain as "F12 T001 cloud".
- **Status today: none of T001 has been run.** (a) and (b) need a real workspace and MUST NOT be ticked as passed until run there.

### D5. Documentation

- The plan stage amends `docs/plan.md` F12 Scope: standalone continuous pipeline, two code paths, the one-pipeline-per-type constraint and the stop-before-batch steps.
- It amends F13 Scope and Acceptance: the consumer-stop stimulus names `databricks pipelines stop` for the workspace path next to the local `pkill`.
- `quickstart.md` documents the stop and restart around `retail_daily`.

### Names carried from the feature description

Not part of the decisions above; kept so the plan stage has them.

- Local path: `src/01b_stream_ingest.py`, started with `make f12-local`; data under `./tmp/stream/bronze_sales_stream/`, checkpoint under `./tmp/stream/checkpoints/sales_stream/`.
- Catalog and schema come from the bundle variables.
- Checkpoint volume `/Volumes/<catalog>/<schema>/checkpoints/sales_stream/`: a pipeline manages its own progress, so this is needed only by the D4(a) fallback.

### Open for the plan stage

- Where `v_sales_batch_vs_stream` is created and granted, given that `retail_daily` is unchanged and the stream table may not exist on a first run (FR-008).
- The description says the local and workspace paths share one source file; with D1 they do not. FR-019 exercises the local decoder only, so the workspace decoding stays NOT RUN.
- The local trigger is not fixed by D1; the serverless limit does not apply to a local session.

## Assumptions

- Dependencies: F11 (contract, adapter, `docker-compose.kafka.yml`) is merged. The local run also needs what a local Spark session needs (Python and a JDK).
- The business day of an event is the UTC date of `event_ts`, as F11 sets it.
- Lag is measured from the time the broker received the record, not from `event_ts`, which is synthetic.
- `bronze_sales_stream` holds per-store rows without a region; like `bronze_sales`, it is not granted to region groups. Readers use the filtered view.
- How SC-003 is accepted without a workspace is the worker's reading of D2; the decisions do not say.
- Out of scope: feeding gold tables, the forecast or the dashboard from the stream; metrics stack and alerts (F13); live-tick publishing; dead-letter topics.
