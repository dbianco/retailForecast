---

description: "Task list for F13: observability core (metrics, one dashboard, one alert)"
---

# Tasks: Observability Core (F13)

**Input**: Design documents in `specs/013-observability-core/`: plan.md, spec.md (decision D1), research.md,
data-model.md, contracts/, quickstart.md, reviews/plan-review.md

**Tests**: Included. FR-019 requires them. In each story, write the tests first and see them fail.

**Layout**: follows the F12 `tasks.md`. `.specify/` has no scripts or templates; do not reinitialise it.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/013-observability-core`, `OBS` means `observability/local`, `POS` means
`adapters/pos-adapter/src/main/java/com/retailforecast/pos` (tests under `src/test/java`, same package).

Rules for every task: Python stays 3.9 compatible for ruff; CI tests need no broker, Docker, workspace or Spark;
new test files have names unique in `tests/`; F12 code under `src/` keeps its behaviour. A workspace or cloud check
that cannot be run is recorded in `FEATURE/gates.md` under "Unverified items" as `NOT RUN`; ticking such a task never
means it passed.

## Plan review warnings and where they are settled

These decisions override the design documents where they differ; T002 brings those documents in line.

| # | Point | Decision | Tasks |
| --- | --- | --- | --- |
| W1 | `ADAPTER_ENV_FILE=/dev/null` also drops the non-cloud settings of the root `.env` | `scripts/run_adapter_local.sh` writes a copy of the root `.env` without the six cloud keys under `tmp/` and points `ADAPTER_ENV_FILE` at it, so `ADAPTER_*` and `KAFKA_TOPIC_SALES` still apply. A variable set in the shell still wins | T001, T017, T024 |
| W2 | `docs/plan.md` wants the smoke test before any code, but the endpoint must exist to be scraped | T001 is a thin slice that is kept, and it is the first task. Only the code the smoke test needs is written in it; its adapter tests follow in T006 | T001, T002, T006 |
| W3 | How the workspace demo reads `v_sales_stream_status` is not said | The script reads only Prometheus: it waits on the exporter's offset-age series with `source="workspace"`. It needs no identity of its own for the view | T029 |
| W4 | `EXECUTE IMMEDIATE` with a `\|\|` string has not run in a workspace | Listed as unverified in `gates.md` and `research.md` | T002, T035, T038 |
| W5 | Plan test (b) says the `offsets` function uses its own `AdminClient`; research R5 says it replaces the bootstrap server | Follow R5: `dataclasses.replace(settings, bootstrap_servers=...)` and call F12's `broker_offsets`. No second offset reader | T010, T013 |

---

## Phase 1: Setup (smoke test first)

- [X] T001 **Smoke test (FR-017). First task; stop and report before anything else if the broker or the host cannot be
  reached from a container.** Write only this slice:
  (1) `adapters/pos-adapter/build.gradle` adds `io.micrometer:micrometer-registry-prometheus` (BOM version);
  (2) new `POS/metrics/MetricsServer.java` (JDK `HttpServer`, `PrometheusMeterRegistry`, only
  `/actuator/prometheus`, 404 otherwise, a busy port logs a warning) with the two counters of
  `FEATURE/contracts/metrics.md`, read from `EventPublisher.acknowledged()` and `failed()` and present at 0 before
  publishing;
  (3) `POS/AdapterProperties.java` and `application.yml` get the three settings of
  `FEATURE/contracts/configuration.md` ("Adapter"); `POS/run/BackfillJob.java` starts the server, receives the
  publisher from `BackfillRunner.java` through a small listener, and lingers after the run until the time is over or a
  stop is requested, returning the run's exit code. `ShutdownCoordinator` is not changed;
  (4) `docker-compose.kafka.yml`: listener `DOCKER` on 9094 (research R3), advertised as
  `host.docker.internal:${KAFKA_DOCKER_PORT:-9094}`, published as
  `${KAFKA_DOCKER_BIND:-127.0.0.1}:${KAFKA_DOCKER_PORT:-9094}:9094`;
  (5) `OBS/compose.yml` with `prometheus`, `alertmanager` and `webhook` (image tags pinned to exact versions,
  `extra_hosts: host.docker.internal:host-gateway`, ports on `127.0.0.1`), `OBS/prometheus/prometheus.yml` (scrape and
  evaluation 5 s, adapter target by `file_sd` from an inline compose `configs` entry, research R11),
  `OBS/alertmanager/alertmanager.yml` (`FEATURE/contracts/alert.md`; password through `password_file` from a compose
  secret, research R9), `OBS/receiver/webhook_receiver.py` and `Dockerfile` (standard library only, per the contract),
  and `OBS/.env.example` with `WEBHOOK_PASSWORD`;
  (6) `scripts/run_adapter_local.sh` (W1): runs `./gradlew :pos-adapter:bootRun` with
  `KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:${KAFKA_PORT:-9092}`,
  `SCHEMA_REGISTRY_URL=http://127.0.0.1:${SCHEMA_REGISTRY_PORT:-8081}`, the four API key variables unset, and
  `ADAPTER_ENV_FILE` set to the filtered copy;
  (7) `OBS/README.md` naming scrape interval 5 s, evaluation interval 5 s and the threshold of 300 s on offset age
  (no `for`), and `tests/observability/test_observability_readme.py` with
  `test_observability_local_readme_states_intervals` asserting the three values.
  **Run and record in new `FEATURE/gates.md`** (date, versions, commands, output, verdict), with a top section
  "Unverified items": (a) two scrapes within 30 s show an increase of
  `retail_adapter_events_published_total`; (b) `amtool alert add` in the `alertmanager` container produces one log
  line in `webhook`; (c) a throwaway `python:3.11-slim` container with `confluent-kafka==2.16.2` reads the watermark
  offsets of `retail.sales.line.v1` through `host.docker.internal:9094`; (d) the README values match; (e) workspace
  observer check: `NOT RUN`.
- [X] T002 Bring the design documents in line with the table above and with the plan's amendment list:
  `FEATURE/plan.md` (W1 wrapper; W2 noted as a deviation in the Constitution Check; W3; W5),
  `FEATURE/contracts/configuration.md` (W1; `KAFKA_DOCKER_BIND`), `FEATURE/research.md` (W4 marked **not verified**),
  `FEATURE/spec.md` (D1: `v_sales_batch_vs_stream` is unchanged in rows, columns, filter and grant; FR-010: three
  supporting panels, records waiting, reconciliation and collection status), `FEATURE/checklists/requirements.md`
  (D1 is confirmed) and the F13 entry of `docs/plan.md` (health view and observer grants as in FR-008 and FR-016).

## Phase 2: Foundational (blocks all stories)

- [X] T003 [P] Add `prometheus-client` (exact version) to `requirements-test.txt`, create
  `OBS/exporters/requirements.txt` with the same pin plus `confluent-kafka==2.16.2` (with the extras only if
  importing `stream_ingest_lib` needs them) and an exact `databricks-sdk`, and add `observability/local`,
  `observability/local/exporters` and `observability/local/receiver` to `pythonpath` in `pyproject.toml`.
- [X] T004 [P] Complete `OBS/.env.example` with every name of `FEATURE/contracts/configuration.md` ("Stack"), each with
  a one-line comment, secrets empty (FR-015), and no `DATABRICKS_TOKEN` entry. Confirm with `git check-ignore` that
  `observability/local/.env` is ignored.

**Checkpoint**: the smoke test passed and the test tooling installs.

## Phase 3: User Story 1 - See the pipeline move (P1) 🎯 MVP

**Goal**: one command starts the stack; a short backfill shows publish rate and offset age on one dashboard.

**Independent test**: F11 broker and `make f12-local` running, stack up, `make f13-backfill`, open
`http://localhost:3000` (quickstart V1, V2).

### Tests (write first; T006 covers the T001 slice, so it may pass at once)

- [X] T005 [P] [US1] Settings cases in `adapters/pos-adapter/src/test/java/com/retailforecast/pos/AdapterPropertiesTest.java`:
  defaults, port 0, an invalid port or linger is a `ConfigurationException` naming the variable.
- [X] T006 [P] [US1] `adapters/pos-adapter/src/test/java/com/retailforecast/pos/metrics/MetricsServerTest.java`:
  both counters at 0 before publishing and equal to the publisher's totals after; other paths 404; a taken port only
  warns; port 0 serves nothing; no configured credential or setting value in the body; linger ends on a stop request
  and the exit code is the run's (FR-006).
- [X] T007 [P] [US1] `tests/observability/test_lag_exporter.py` with fake `measure_lag`, offsets and clock: the lag
  series and `source` label of `FEATURE/contracts/metrics.md`; unknown values are absent, never 0; a failure sets
  `retail_lag_collect_success` to 0 and keeps the last sample only until it expires after two intervals (local: at
  least 30 s), from `data-model.md` Lag sample.taken_at; age is recomputed at each scrape; no `status.json` is a
  success with no age and an unreadable one is a failure; a slow collection does not block a scrape.
- [X] T008 [P] [US1] `tests/observability/test_exporter_config.py`: defaults (interval 5 local, 60 workspace);
  `LAG_SOURCE=workspace` without host, client id, secret or warehouse is a configuration error (exit 2), and so is
  `DATABRICKS_TOKEN` set with it; no secret in any message.
- [X] T009 [P] [US1] `tests/observability/test_stack_definition.py` (PyYAML): `OBS/compose.yml` has exactly
  `prometheus`, `grafana`, `alertmanager`, `webhook` and `lag-exporter`; every published port binds `127.0.0.1`; no
  literal secret and no `DATABRICKS_TOKEN`; `OBS/dashboards/retail-core.json` holds the five panels and queries of
  `FEATURE/contracts/metrics.md`, the two main ones first, with their no-data texts.
- [X] T010 [P] [US1] `tests/observability/test_exporter_sources.py` with
  `test_exporter_sanitises_env_and_injects_offsets_for_local`: with all six cloud variables set, a `local` collection
  calls `measure_lag` with none of them; the passed `offsets` reads through
  `host.docker.internal:${KAFKA_DOCKER_PORT}` (W5); the process environment is unchanged; a `workspace` collection
  passes the six through and overrides no `offsets`.

### Implementation

- [X] T011 [US1] Make T005 and T006 pass in `POS/AdapterProperties.java`, `POS/metrics/MetricsServer.java`,
  `POS/run/BackfillJob.java` and `BackfillRunner.java`; run `./gradlew :pos-adapter:test`.
- [X] T012 [US1] `OBS/exporters/lag_exporter.py`: configuration (T008), a background lag thread, a custom collector
  that yields only known values, `GET /metrics` on 9108, `STREAM_DIR` passed to `measure_lag` as the absolute mounted
  path, redacted log lines, expiry per research R6.
- [X] T013 [US1] In `lag_exporter.py`, the source wrapper around `src/stream_lag_lib.measure_lag` (T010, research R5,
  W5). On `workspace`, build the client as
  `WorkspaceClient(host=..., client_id=..., client_secret=..., auth_type="oauth-m2m")` so no other credential can be
  picked up, and pass `statements` and `warehouse_id`.
- [X] T014 [US1] `OBS/exporters/Dockerfile` and the `lag-exporter` service in `OBS/compose.yml`: `src/` and
  `${STREAM_DIR_HOST:-../../tmp/stream}` mounted read-only, only the variables it needs, `extra_hosts`; add its scrape
  job to `OBS/prometheus/prometheus.yml`.
- [X] T015 [US1] Add the `grafana` service (named volume, port `127.0.0.1:${GRAFANA_PORT:-3000}`, admin password from
  `.env`, anonymous viewer), `OBS/grafana/provisioning/datasources/` and `dashboards/` provider files, and
  `OBS/dashboards/retail-core.json` (T009). Add the Prometheus named volume.
- [X] T016 [US1] Create `OBS/alert_demo.py` with the source check only (subcommand `check-source`): query
  `retail_lag_collect_success` in Prometheus, compare its `source` label with `LAG_SOURCE`; with no sample, wait 7 s
  and retry once; exit non-zero with the message of `FEATURE/plan.md` "Demo". Cover it with fake HTTP in
  `tests/observability/test_alert_demo.py`.
- [X] T017 [US1] `Makefile`: `f13-backfill` (`LAG_SOURCE` default `local`; runs `check-source` first; rate 100, linger
  15, `ADAPTER_FROM_DATE` and `ADAPTER_TO_DATE` both 2026-11-30 unless set; `local` through
  `scripts/run_adapter_local.sh`; `workspace` fails if any of the six cloud variables is empty in the shell and
  `OBS/.env`) and `f13-restart-exporter` (rewrite only the `LAG_SOURCE` line of `OBS/.env`, then
  `docker compose -f observability/local/compose.yml up -d --force-recreate lag-exporter`).
- [X] T018 [US1] Run quickstart V1, V2, V4, V6 and, with them, the port and no-data edge cases of `FEATURE/spec.md`;
  record results in `FEATURE/gates.md`.
- [X] T019 [US1] In `OBS/README.md` and the new "F13 observability" section of `README.md`, document the US1 steps:
  prerequisites, `.env`, the compose command, `make f13-backfill`, the dashboard address, ports, the Linux overrides
  (`ADAPTER_METRICS_ADDRESS`, `KAFKA_DOCKER_BIND`; not tested), stop after a demo, and `make f12-reset` if the broker
  topic was lost. Then time SC-001 by following only the README and record it (pass: 15 minutes or less).

**Checkpoint**: MVP complete; dashboard works with no workspace.

## Phase 4: User Story 2 - Be told when the consumer stops (P1)

**Goal**: `make f13-alert-demo` stops the consumer, the alert reaches the receiver, the consumer returns and the alert
resolves.

**Independent test**: with US1 running, run the demo and read the `webhook` log (quickstart V3, V5).

### Tests (write first)

- [X] T020 [P] [US2] `tests/observability/test_webhook_receiver.py`: the answer table of
  `FEATURE/contracts/alert.md` (200, 401, 413, 400); refuses to start without a password; one JSON line per alert with
  `data-model.md` Alert notification.received_at, Alert notification.alertname, Alert notification.severity,
  Alert notification.status, Alert notification.value, Alert notification.starts_at and Alert notification.ends_at;
  neither password nor authorization header in any log.
- [X] T021 [P] [US2] `OBS/prometheus/rules_test.yml` for `promtool`: fires just above 300 with no pending time, not at
  300, not when the series is absent, resolves when it falls or disappears; reconciliation series never fire it.
- [X] T022 [P] [US2] Demo cases in `tests/observability/test_alert_demo.py` with fake runner, clock and Prometheus:
  local step order of FR-013 (publish, stop, publish, wait 360 s, publish, restart, wait for resolved); fails at once
  with no consumer or no stack; refuses before stopping anything when the root `.env` has a cloud key or a non-local
  broker; refuses when the stream directory differs from `STREAM_DIR_HOST`; an interruption prints the restart
  command; the producer is never stopped (FR-014).

### Implementation

- [X] T023 [US2] Add `OBS/prometheus/rules.yml` (exactly the rule of `FEATURE/contracts/alert.md`), load it and the
  Alertmanager target in `prometheus.yml`, mount both rule files in `OBS/compose.yml`, finish the receiver (T020), and
  run `docker compose -f observability/local/compose.yml run --rm --entrypoint promtool prometheus test rules /etc/prometheus/rules_test.yml`.
- [X] T024 [US2] Local path of `OBS/alert_demo.py` (T022, `FEATURE/plan.md` "Demo"): preflight using
  `stream_ingest_lib.load_env` for the root `.env`; stop with `pkill -f src/01b_stream_ingest.py`; publish through
  `scripts/run_adapter_local.sh`; restart the consumer in the background with a log under `tmp/`; confirm firing and
  resolved through Prometheus and the `webhook` log.
- [X] T025 [US2] Add `f13-alert-demo` to `Makefile` (`LAG_SOURCE`, `PYTHON` as in F12; `check-source` first).
- [X] T026 [US2] Run quickstart V3 and V5; record in `FEATURE/gates.md` the times of the last ingested record, firing
  and resolved notifications (SC-002: 5 to 6 minutes; SC-003). A miss is recorded, not hidden.
- [X] T027 [US2] Document the demo, the manual restart command and the idle-alert behaviour (it also fires when nothing
  is published for 5 minutes) in `OBS/README.md` and the F13 section of `README.md`.
- [X] T028 [US2] Tests in `tests/observability/test_alert_demo.py` for the workspace branch: missing credentials or
  an unreachable service exits non-zero with "workspace path not available in this environment" before stopping
  anything; order with `make f12-stop-stream` and `make f12-start-stream`.
- [X] T029 [US2] Workspace branch of `OBS/alert_demo.py` (T028): the steps of `FEATURE/plan.md` "Demo", reading only
  Prometheus (W3). Record the live run in `FEATURE/gates.md` as `NOT RUN` (US2 scenario 4).

**Checkpoint**: local acceptance complete.

## Phase 5: User Story 3 - Cross-check the stream against the batch (P3)

**Goal**: with observer credentials the reconciliation difference appears; without them it is absent.

**Independent test**: DuckDB tests for the views; the stack with and without credentials (live part `NOT RUN`).

### Tests (write first)

- [X] T030 [P] [US3] In `tests/test_stream_ingest_sql.py` (extend `build_stream_reconciliation_db` in
  `tests/sql_harness.py` only if needed): `v_sales_batch_vs_stream` gives the same rows and columns as before;
  `v_stream_reconciliation_health` returns, per `data-model.md`
  v_stream_reconciliation_health.sale_date, v_stream_reconciliation_health.bad_row_count,
  v_stream_reconciliation_health.total_batch_units, v_stream_reconciliation_health.total_stream_units,
  v_stream_reconciliation_health.total_units_delta, v_stream_reconciliation_health.total_net_revenue_delta and
  v_stream_reconciliation_health.missing_in_stream_count, for any group membership, including opposite differences
  that must not cancel and an empty stream. Amend the grant assertions: the two chain-wide views are granted to exactly
  `retail-hq` and the six `retail-region-*` groups of `src/05_access_control.sql`, one `GRANT` each;
  `bronze_sales_stream` stays `retail-hq` only; no other object in `01c` names a region group.
- [X] T031 [P] [US3] In `tests/test_access_control_sql.py`, `test_v_sales_comparison_all_has_no_grants`: no `GRANT` in
  any `.sql` file under `src/` names that view.
- [X] T032 [P] [US3] `tests/observability/test_observer_grants_sql.py` with
  `test_01d_grants_one_execute_immediate_per_statement_and_uses_parameters`, asserting (a) to (e) of
  `FEATURE/plan.md`, plus: the only objects granted are the catalog, the schema and the two views (FR-016).
- [X] T033 [P] [US3] `tests/observability/test_reconciliation_collector.py` with a fake statement API: the summed
  series of `FEATURE/contracts/metrics.md`; no rows or no credentials gives absent series (never 0); failure sets
  `retail_reconciliation_collect_success` 0; expiry from `data-model.md` Reconciliation sample.taken_at; runs every
  900 s by default, never per scrape; only `v_stream_reconciliation_health` is queried.

### Implementation

- [X] T034 [US3] `src/01c_stream_reconciliation.sql`: move the marked comparison unchanged into
  `v_sales_comparison_all` (no filter, no grant; the semicolon stays outside the markers); build
  `v_sales_batch_vs_stream` on it with the same columns, region join, filter and grant; add
  `v_stream_reconciliation_health` (`data-model.md` table); grant it and `v_sales_stream_status` to the seven groups.
  Run `sqlfluff lint src`, the two SQL test files and `make f12-reconcile`.
- [X] T035 [US3] Create `src/01d_stream_observer_grants.sql` exactly as in `FEATURE/plan.md` (T032; guard first,
  silence only lines sqlfluff cannot parse), and in `stream/databricks.yml` add the variable `observer_principal_id`
  (default `""`) and the job `grant_observer` with `catalog`, `schema` and `observer_principal_id` parameters. Run
  `databricks bundle validate` in `stream/` with the placeholder principal only if the owner names a profile;
  otherwise record `NOT RUN`.
- [X] T036 [US3] Reconciliation thread in `OBS/exporters/lag_exporter.py` (T033), on whenever host, client id, secret
  and `WAREHOUSE_ID` are all set, with the client of T013.
- [X] T037 [US3] Add the section "On-demand stream views (F13)" after the parsed table of
  `specs/008-region-row-filters/contracts/access-matrix.md`; replace the `retail-hq`-only wording in `README.md` and
  in the `workspace_progress` docstring of `src/stream_lag_lib.py`; document in `README.md` the observer setup (link
  `FEATURE/quickstart.md`), the order `01c` then `01d` (rerun `01d` after `01c`), warehouse quota use, and that none
  of it has been run.
- [X] T038 [US3] Run quickstart V4 again (no credentials: series absent). Record in `FEATURE/gates.md` as `NOT RUN`
  under "Unverified items": the observer check of T001 (e) (both views return rows,
  `v_sales_batch_vs_stream` returns none), US3 scenario 2, workspace lag, service principal creation on Free Edition,
  `EXECUTE IMMEDIATE` with a built string (W4), grants after `CREATE OR REPLACE VIEW`, and the Linux overrides.

## Phase 6: Polish

- [X] T039 [P] Update `CLAUDE.md` (F13 commands and architecture), `CONTRIBUTING.md` (observability tests and the
  `promtool` command), `adapters/pos-adapter/README.md` and `.env.example` (the three metrics settings only).
- [X] T040 Run `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80` and
  `./gradlew :pos-adapter:test`; confirm no change to `databricks.yml`, `data/`, the pipeline SQL or the forecast;
  run quickstart V7 (search logs, `/metrics` of adapter and exporter, and `git diff` for the `.env` values, using fake
  values; FR-015, SC-005); record in `FEATURE/gates.md`.

---

## Dependencies & Execution Order

- T001 before everything, then T002.
- Phase 2: T003 and T004 in parallel.
- US1: T005 to T010 → T011, T012 → T013 → T014 → T015 → T016 → T017 → T018 → T019.
- US2: needs US1. T020 to T022 → T023 → T024 → T025 → T026 → T027; then T028 → T029.
- US3: needs Phase 2, and T012 and T013 for the exporter. T030 to T033 → T034 → T035, T036 → T037 → T038.
  The SQL tasks (T030 to T032, T034, T035) do not need US1 and can run beside it.
- Polish: after the stories.

## Parallel Examples

- US1: T005 to T010 together.
- US2: T020, T021 and T022 together.
- US3: T030, T031, T032 and T033 together.

## Implementation Strategy

MVP is Phases 1 to 3: stop and validate. Then US2, which completes the accepted local path. Then US3, whose live part
stays `NOT RUN` until a workspace is available. Commit only when the owner asks.
