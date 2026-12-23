---

description: "Task list for F13b: observability extensions"
---

# Tasks: Observability Extensions (F13b)

**Input**: Design documents in `specs/019-observability-extensions/`: spec.md, plan.md, research.md (R1 to R13),
data-model.md, contracts/ (selection.md, telemetry.md, hosted.md), quickstart.md, gates.md, reviews/

**Tests**: Included (spec FR-019, plan Design 6). In each story, write the tests first and see them fail.

**Layout**: follows the F17 `tasks.md`. `.specify/` does not exist: do not create it; no constitution check.

## Format: `[ID] [P?] [Story?] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/019-observability-extensions`.

Rules for every task:

- Code, comments, log messages and test names in English. Python stays 3.9 compatible.
- Automated tests need no account, workspace, broker, Docker or network (FR-019).
- **The local path is primary. Datadog, workspace and Confluent steps are NOT RUN** and stay so in `FEATURE/gates.md`.
  No text claims they work (FR-021).
- No command uses a Databricks profile (never `DEFAULT`), and no data is sent to an external service. Downloading pinned
  jars and images is allowed.
- **F14b (specs/020) shares this worktree.** Never touch or report its files: `specs/020-forecast-client/`,
  `adapters/pos-adapter/forecast-client/`, `apps/forecast_demo/`, `tests/forecast_demo/`,
  `tests/fixtures/forecast_endpoint_contract.json`, `contracts/events/retail.sales.forecast.v1.*`,
  `adapters/pos-adapter/src/test/java/com/retailforecast/pos/contract/JsonSchemaParityTest.java`, `uv.lock` (and any
  other file F14b adds or changes). `adapters/pos-adapter/build.gradle`, `pyproject.toml`,
  `settings.gradle` and possibly `Makefile`, `README.md`, `CLAUDE.md`, `.env.example` hold its changes too: read the file
  again just before editing, only add to it, never restore or reformat it. `settings.gradle` needs no change here.
- Java tests: `./gradlew :pos-adapter:test -x :pos-adapter:forecast-client:test` (the excluded module is F14b's).
- `observability/local/compose.yml`, `ShutdownCoordinator.java`, `alert_demo.py` and `retail-core.json` are not edited.
- Paths in a compose override file are relative to `observability/local/` (the folder of the first `-f` file).
- Do not commit or push unless the owner asks.

## Plan review warnings (reviews/plan-review.md)

The design documents are not edited; where they differ, the tasks below win.

| # | Warning | How it is settled | Tasks |
| --- | --- | --- | --- |
| W1 | quickstart.md "Hosted path offline" step 1 names only the F11 stack, but `make f13-backfill` also needs the F13 Prometheus and lag exporter | Gate L8 runs `scripts/run_adapter_local.sh` with the backfill settings, so F11 is the only prerequisite; the README gives that command | T034, T048 |
| W2 | L8 needs no account, but `datadog` without `DD_API_KEY` exits 2 | Only `ext.py` (and so `make f13b-up`) checks the key and site. The wrapper checks the selection value and the two ports, never the key or site, and passes no key | T003, T005, T006, T034 |
| W3 | The drill's stand-in takes the name `host.docker.internal`, which an `extra_hosts` entry would override; the drill would also replace a running hosted Agent | `compose.drill.yml` resets `extra_hosts` and published ports, and runs under its own project name `retail-f13b-drill` | T032, T033, T035 |

## Tasks review warnings (reviews/tasks-review.md)

As above, the tasks win over the design documents.

| # | Warning | How it is settled | Tasks |
| --- | --- | --- | --- |
| TW1 | The `bootRun` wiring of T011 and T023 (wrong checksum, `none` adds nothing) is never exercised | Manual checks on the real adapter in T026, recorded in gates L7 and L11 | T026 |
| TW2 | plan.md "Risks" says `datadog` sends container metrics, but the Agent gets no container-runtime socket | No socket is added. T035 records what the Agent runs and whether it starts without a configured hostname; T047 is worded from that record, not from plan.md | T033, T035, T047 |

---

## Phase 1: Setup (smoke slice)

**Purpose**: settle the three doubts before building on them (plan.md, "Task order and risks").

- [X] T001 Smoke slice with throwaway code under the git-ignored `tmp/f13b-smoke/` (nothing committed from it): (L1) a
  Spring Boot 3.5.16 `StructuredLoggingJsonMembersCustomizer`, set with `logging.structured.json.customizer`, masks a
  substitute secret in a library log record and in a stack trace; (L2) one manual `opentelemetry-api` span reaches a
  Tempo 3.1.2 container through OpenTelemetry Java agent 2.34.0 with the settings of research.md R2; (L8) a parent and
  child span come out of `dd-java-agent` 1.70.0 with the settings of R2 and `DD_WRITER_TYPE=LoggingWriter` (no account,
  nothing sent). If one fails, apply the fallback of research.md (R6 for L1, R2 for L2 and L8) and use it in the later
  tasks. Note what worked, and any changed setting, beside gates L1, L2 and L8 in `FEATURE/gates.md`; they stay
  `NOT RUN` until repeated on the real adapter (T018, T026, T034)
- [X] T002 In `pyproject.toml`, add `observability/datadog` to `tool.pytest.ini_options.pythonpath` and `tool.ruff.src`,
  and a `tool.ruff.lint.per-file-ignores` entry `"src/11_metrics_export.py" = ["E402", "E501"]` (the `src/0*.py` glob
  does not cover it). Additive only (shared with F14b)

---

## Phase 2: Foundational (selection)

**Purpose**: `OBSERVABILITY_EXT` (FR-001 to FR-003, contracts/selection.md, research.md R4). Blocks every story.

- [X] T003 Write `tests/observability/test_ext_selection.py` (stand-in process runner, temporary settings file) for
  data-model.md `Extension selection.Rules`: default `none`; environment or make variable beats
  `observability/local/.env`; an unknown value exits 2 and lists the three values; `datadog` without `DD_API_KEY` in that
  file, or with an unknown `DD_SITE`, exits 2 naming it and runs no command (a shell `DD_API_KEY` does not count); `none`
  and `local` pass no `DD_*` key to compose; the compose files and `up -d --remove-orphans` per value; `down` removes
  orphans. Add `tests/observability/test_adapter_wrapper.py`: run `scripts/run_adapter_local.sh` with a stub `./gradlew`
  in a temporary copy and check that it exports only `OBSERVABILITY_EXT`, `TEMPO_OTLP_PORT` and `DD_APM_PORT` from the
  stack's file (a non-empty shell value wins), refuses an unknown value or a non-numeric port with exit 2, accepts
  `datadog` with no key or site, and never exports a key (plan review W2)
- [X] T004 [P] Create `src/datadog_site.py`: the documented site list of research.md R9, default `datadoghq.com`, and one
  check function that raises with the setting's name; compare the list with Datadog's site documentation (read only) and
  keep the file standard library only (used by `ext.py`, the publisher, apply and the export)
- [X] T005 Create `observability/local/ext.py` with `up` and `down` per contracts/selection.md: read the settings of its
  table, pass `DD_API_KEY`, `DD_APP_KEY` and `DD_SITE` to compose from `observability/local/.env` only (overriding shell
  values), create `tmp/observability/logs/` before `up`, run `docker compose -f observability/local/compose.yml
  [-f observability/local/compose.ext-<name>.yml] up -d --remove-orphans`; `down` uses the base file with
  `--remove-orphans`. Exit codes 0, 1, 2; no secret in any output
- [X] T006 [P] Change `scripts/run_adapter_local.sh`: read `OBSERVABILITY_EXT`, `TEMPO_OTLP_PORT` and `DD_APM_PORT` from
  `observability/local/.env` (parse the lines, do not `source` the file), validate the value and ports only (not the key
  or site), export only those three; keep the cloud-key filtering as it is
- [X] T007 [P] Add to `Makefile` the targets `f13b-up` and `f13b-down` calling `observability/local/ext.py` (pass
  `OBSERVABILITY_EXT` through), with the file's `$(PYTHON)`; add to `observability/local/.env.example` the settings of
  contracts/selection.md that are new (`OBSERVABILITY_EXT`, `TEMPO_OTLP_PORT`, `DD_APM_PORT`, `DD_API_KEY`,
  `DD_APP_KEY`, `DD_SITE`), empty, each documented, secrets marked (FR-018)

**Checkpoint**: T003 passes; `make f13b-up` with `none` gives the F13 core.

---

## Phase 3: User Story 1 - Read the adapter's logs on a laptop (P1) MVP

**Goal**: masked adapter records searchable in Grafana through Loki, also after the run ends.

**Independent test**: with only the broker and the stack, `make f13b-up OBSERVABILITY_EXT=local`, run a backfill, search
the log panel (gates L4, L7).

### Tests

- [X] T008 [P] [US1] Write `adapters/pos-adapter/src/test/java/com/retailforecast/pos/LogRedactionTest.java`: substitute
  secrets (the four of `Settings`, `DD_API_KEY`, `DD_APP_KEY`) are `***` in every string member of a record, including
  the message, key-values, a library logger's record and `stack_trace` (data-model.md `Log record.message`,
  `Log record.stack_trace`, masking rule of `Log record`); empty values replace nothing
- [X] T009 [P] [US1] Write `tests/observability/test_extension_stack.py`, local part: `compose.yml` still has its five
  services; `compose.ext-local.yml` publishes only on `127.0.0.1`, pins image versions, mounts the log folder read only,
  sets `GF_PATHS_PROVISIONING` and a separate Grafana data volume; the extension's provisioning loads both
  `retail-core.json` and `retail-signals.json`; its Prometheus data source equals the core's; `retail-signals.json`
  parses and has the logs panel with `{service="pos-adapter"}`; the Alloy config sets only the label `service`

### Implementation

- [X] T010 [US1] Create `adapters/pos-adapter/src/main/java/com/retailforecast/pos/LogRedaction.java`, the customizer
  proven in T001, applying the rule of research.md R6 to every string value (data-model.md `Log record`)
- [X] T011 [US1] In `adapters/pos-adapter/build.gradle`, when `bootRun` sees `OBSERVABILITY_EXT` `local` or `datadog`,
  set `LOGGING_FILE_NAME=tmp/observability/logs/adapter.log`, `LOGGING_STRUCTURED_FORMAT_FILE=logstash` and
  `logging.structured.json.customizer`; in `none` set nothing (FR-002). Additive only (shared with F14b)
- [X] T012 [P] [US1] Create `observability/local/loki/loki.yaml` (single binary, filesystem storage in a volume, no
  authentication, internal only)
- [X] T013 [P] [US1] Create `observability/local/alloy/config.alloy`: `local.file_match` and `loki.source.file` over the
  mounted `adapter.log`, the record's `@timestamp` as the entry time, the only label `service="pos-adapter"`
  (data-model.md `Log record.labels`; drop `filename`), write to Loki
- [X] T014 [US1] Create `observability/local/compose.ext-local.yml` with `alloy` (`grafana/alloy:v1.23.0`, positions
  volume) and `loki` (`grafana/loki:3.7.11`, volume), and the `grafana` override: `GF_PATHS_PROVISIONING`, mounts of
  `grafana/provisioning-ext/` and `dashboards-ext/`, volume `grafana_data_ext` (research.md R4)
- [X] T015 [P] [US1] Create `observability/local/grafana/provisioning-ext/datasources/` (the Prometheus source copied
  from the core, plus Loki with uid `loki`) and `provisioning-ext/dashboards/` (providers for the core and extension
  dashboard folders)
- [X] T016 [P] [US1] Create `observability/local/dashboards-ext/retail-signals.json` with the "Adapter log stream" panel
  (contracts/telemetry.md, empty shows "no data"), refresh 5 s
- [X] T017 [US1] Run `pytest tests/observability` and the Java tests (command in "Rules for every task"); fix failures
- [X] T018 [US1] With the F11 stack, the F13 core's `.env` and `make f12-local` running: `make f13b-up
  OBSERVABILITY_EXT=local`, `OBSERVABILITY_EXT=local make f13-backfill`; check that the run summary is searchable within
  15 s and still there after the adapter exits (L4); `make f13b-up OBSERVABILITY_EXT=none` leaves only the F13 services
  and dashboard (L7, first half); repeat L1 by reading a masked record from the real log file if a substitute secret can
  be passed. Record results in `FEATURE/gates.md`; what cannot be run stays `NOT RUN` with the reason

**Checkpoint**: US1 works alone.

---

## Phase 4: User Story 2 - Follow a publish in a trace (P2)

**Goal**: two-span publish traces in Tempo, waterfall and duration distribution.

**Independent test**: run a backfill, select a trace in the signals dashboard (L2, L3, L5, L6).

### Tests

- [X] T019 [P] [US2] Write `adapters/pos-adapter/src/test/java/com/retailforecast/pos/publish/PublishTracerTest.java`
  with the OpenTelemetry in-memory SDK: per traced publish a root and a child span (data-model.md `Span sales.publish`,
  `Span sales.send`), the root ending in the producer callback, failure as status plus `error.type` class name only (no
  key, value or message text); the bound of data-model.md `Trace bound` with an injected clock; same records, counts and
  exceptions with and without tracing; no record headers. Add the `testImplementation` OpenTelemetry SDK testing
  dependency and `implementation 'io.opentelemetry:opentelemetry-api'` (BOM versions) to
  `adapters/pos-adapter/build.gradle`
- [X] T020 [P] [US2] Write `adapters/pos-adapter/src/test/java/com/retailforecast/pos/run/RunEndingTest.java` for
  research.md R7 and contracts/selection.md `TELEMETRY_DRAIN_SECONDS`: 0 when off; 3 by default, capped at 5 when on;
  `finished(exitCode)` is called before the wait; after a stop request no wait and one warning before `finished`; a
  stopped run that finishes late but within the limit halts with the run's code (real `ShutdownCoordinator`, fake halt)

### Implementation

- [X] T021 [US2] Create `adapters/pos-adapter/src/main/java/com/retailforecast/pos/publish/PublishTracer.java`
  (`GlobalOpenTelemetry`, the bound, fixed attributes only) and use it in `publish/EventPublisher.java`, keeping the
  two-argument constructor
- [X] T022 [US2] Create `adapters/pos-adapter/src/main/java/com/retailforecast/pos/RunEnding.java` and use it in
  `PosAdapterApplication.java`: `finished`, then the drain, then `System.exit`. "On" is a system property that `bootRun`
  sets only when it attaches an agent; read `TELEMETRY_DRAIN_SECONDS` from the Spring environment when the context
  started (so the `.env` file works), else use the default. `ShutdownCoordinator` is unchanged and no hook is added
- [X] T023 [US2] In `adapters/pos-adapter/build.gradle` (research.md R11, R2; contracts/telemetry.md): a task that
  resolves `opentelemetry-javaagent:2.34.0` or `dd-java-agent:1.70.0` into `build/agents/` and checks a pinned SHA-256,
  failing with the file name and expected checksum; `bootRun` depends on it only when an extension is on and adds
  `-javaagent`, the system property of T022 and the agent's settings. `local`: traces only, propagators `none`, service
  `pos-adapter`, command-line resource keys disabled, batch delay 500 ms, sample all, OTLP/HTTP to
  `127.0.0.1:${TEMPO_OTLP_PORT}`, manual API instrumentation only. `datadog`: the settings of R2 (as adjusted in T001),
  agent `127.0.0.1:${DD_APM_PORT}`, service `pos-adapter`, sample all. In `none` nothing is downloaded or set
- [X] T024 [US2] Create `observability/local/tempo/tempo.yaml` (single binary, local storage, OTLP/HTTP, TraceQL metrics
  usable), add `tempo` (`grafana/tempo:3.1.2`, `127.0.0.1:${TEMPO_OTLP_PORT:-4318}`, volume) to
  `compose.ext-local.yml`, and a Tempo source with uid `tempo` in `grafana/provisioning-ext/datasources/`, all under
  `observability/local/`; extend `tests/observability/test_extension_stack.py` for them
- [X] T025 [US2] Add to `observability/local/dashboards-ext/retail-signals.json` the three trace panels and the
  `trace_id` variable of contracts/telemetry.md (recent traces with a row link, waterfall, heatmap of
  `{ name = "sales.publish" } | histogram_over_time(duration)`); assert them in
  `tests/observability/test_extension_stack.py`
- [X] T026 [US2] Run the automated tests, then quickstart.md "Local path" steps 1 to 6: waterfall (L2), distribution
  panel (L3; if it does not render, use the fallback histogram of research.md R3 and update T025's test), same published
  count and exit code as with `none` (L5), Tempo container stopped gives the same result and one exporter warning (L6),
  back to `none` and the F13 alert demo passes as before (L7). Check the `bootRun` wiring by hand (tasks review TW1):
  (a) with `none`, after removing `adapters/pos-adapter/build/agents/` and any old `adapter.log`, run a backfill: the
  adapter's JVM has no `-javaagent` (`jcmd <pid> VM.command_line` during the linger), and neither the log file nor
  `build/agents/` appears (L7); (b) change one character of the pinned OpenTelemetry SHA-256 in `build.gradle` and run
  with `local`: the run fails before the adapter starts, naming the file and the expected checksum, and publishes
  nothing (L11). Put that line back by editing it (never `git checkout`: the file holds F14b's changes). Record in
  `FEATURE/gates.md`

**Checkpoint**: the local extension is complete; feature acceptance rests here.

---

## Phase 5: User Story 3 - See the adapter in the hosted service (P2)

**Goal**: Datadog Agent path, committed dashboard and monitor, apply step, offline drill. Every Datadog step is NOT RUN.

**Independent test**: automated tests and `make f13b-agent-drill` (L8, L9); with an account, D1 and D3.

### Tests

- [X] T027 [P] [US3] Write `tests/observability/test_datadog_agent_definition.py`: `compose.ext-datadog.yml` publishes
  only `127.0.0.1:${DD_APM_PORT}`, pins the Agent image, gives each service only what contracts/hosted.md "Services"
  lists (no observer, warehouse or Confluent variable, no literal secret, no `:?` on a `DD_*` variable);
  `agent/logs.yaml` matches the adapter's log file name; the OpenMetrics configuration matches `MetricsServer`'s path,
  port variable and counter names, has `min_collection_interval: 5` and gauge types (data-model.md
  `Adapter counters (hosted)`); `compose.drill.yml` uses an `internal` network, a placeholder key, reset `extra_hosts`
  and ports, and is run with project name `retail-f13b-drill`
- [X] T028 [P] [US3] Write `tests/observability/test_datadog_apply.py` with a fake API for contracts/hosted.md "`make
  datadog-apply`" and data-model.md `Hosted definition`: create; update in place; twice leaves one of each; two matches
  change nothing and exit 1; HTTP error exits 1 with status and object name, no key or header; missing key or unknown
  `DD_SITE` exits 2 with no request; shell keys ignored; no delete call
- [X] T029 [P] [US3] Write `tests/observability/test_datadog_definitions.py`: `retail-full.json` and `monitor.json`
  parse; widgets of FR-011 (rate with `monotonic_diff`, both totals, offset age with a 300 marker, records waiting, log
  stream, trace stream) and no gap filling on lag; monitor name, query, `require_full_window: false`,
  `on_missing_data: resolve`, tag `managed_by:retail-f13b`, no `@` handle (research.md R9, FR-013)

### Implementation

- [X] T030 [P] [US3] Create `observability/datadog/agent/logs.yaml`: a `type: file` source for the mounted
  `adapter.log`, `service: pos-adapter`, `start_position: beginning` (data-model.md `Log record.labels`)
- [X] T031 [US3] Create `observability/local/compose.ext-datadog.yml` with `datadog-agent`
  (`gcr.io/datadoghq/agent:7.87.0`): `DD_APM_NON_LOCAL_TRAFFIC=true`, logs enabled, the OpenMetrics check written with
  `configs: content:` using `ADAPTER_METRICS_PORT` (research.md R5, data-model.md `Adapter counters (hosted)`), log
  folder and `../datadog/agent/logs.yaml` read only, `extra_hosts: host.docker.internal:host-gateway`, port
  `127.0.0.1:${DD_APM_PORT:-8126}:8126`
- [X] T032 [P] [US3] Create `observability/datadog/drill/stand_in.py` (standard library) and `drill/samples/` (sample
  counters and log lines, substitute values only): serve the counters, receive metrics, logs and traces, post one sample
  trace to `datadog-agent:8126`, exit 0 only when both totals, the log lines and the trace arrived, else 1
  (research.md R13)
- [X] T033 [US3] Create `observability/datadog/drill/compose.drill.yml` over the hosted override: stand-in with network
  alias `host.docker.internal` on an `internal: true` network shared only with `datadog-agent`; on `datadog-agent`
  `extra_hosts: !reset []`, `ports: !reset []`, a placeholder `DD_API_KEY`, the intake overrides of R13 (check their
  names against the documentation), the sample logs mounted instead of the log folder. Add a `drill` subcommand to
  `observability/local/ext.py` and `make f13b-agent-drill`: project name `-p retail-f13b-drill` (never the running
  stack), placeholders for the base file's two required passwords and the key, start only `datadog-agent` and the
  stand-in, show `agent check openmetrics` and `agent status`, always stop its own containers at the end
- [X] T034 [US3] Gate L8 on the real adapter, F11 stack only (plan review W1, W2): `OBSERVABILITY_EXT=datadog
  DD_WRITER_TYPE=LoggingWriter ADAPTER_FROM_DATE=2026-11-30 ADAPTER_TO_DATE=2026-11-30 ADAPTER_RATE_EVENTS_PER_SEC=100
  scripts/run_adapter_local.sh` with `DD_API_KEY` empty: output shows `sales.publish` and `sales.send`, no other span,
  no record headers, no exception text. Apply the R2 fallback if needed; if it cannot be met, record that the hosted
  path ships without traces and ask the owner. Record in `FEATURE/gates.md`
- [X] T035 [US3] Gate L9: run `make f13b-agent-drill`; also check that a container on its network cannot reach outside
  and that a running stack is untouched. Fix the Agent definitions from what the check shows (collect as counters and
  say so on the dashboard if the gauge type cannot be set, R5). Note beside L9 what the Agent actually collects (the
  checks `agent status` lists, and whether any reports container metrics) and whether it starts with no configured
  hostname (tasks review TW2). If it does not start, set a fixed `DD_HOSTNAME` on `datadog-agent` in
  `compose.ext-datadog.yml`, allow it in T027's test and run the drill again. Add no container-runtime socket. Record in
  `FEATURE/gates.md`
- [X] T036 [P] [US3] Create `observability/datadog/retail-full.json` per research.md R9 and FR-011, with the metric names
  the check collects (T035) and data-model.md `Lag sample`
- [X] T037 [P] [US3] Create `observability/datadog/monitor.json`: `retail_stream_lag_exceeds_5m`,
  `max(last_1m):max:retail.stream.offset_age_seconds{source:local} > 300` and the options of R9 (data-model.md
  `Hosted definition`, `Lag sample`)
- [X] T038 [US3] Create `observability/datadog/apply.py` (standard library HTTPS, `src/datadog_site.py`) per
  contracts/hosted.md, and `make datadog-apply`. Run only against the fake API; confirm `make datadog-apply` with no key
  exits 2 naming it and sends nothing. D1 and D3 stay `NOT RUN` in `FEATURE/gates.md`

**Checkpoint**: tests pass, L8 and L9 recorded; nothing was sent to Datadog.

---

## Phase 6: User Story 4 - The hosted service says the consumer stopped (P3)

**Goal**: lag gauges from the laptop to the monitor. Depends on US3 (compose override and monitor).

**Independent test**: publisher tests with a fake sender; with an account, gate D4.

- [X] T039 [P] [US4] Write `tests/observability/test_datadog_publisher.py` (fake measure and sender) for data-model.md
  `Lag sample` and research.md R8: two gauges with `source:local` and unix time; an unknown value is not sent, never 0;
  `collect_lag` called with source `local`; a renamed topic and broker port are honoured; refused key or unreachable
  site logged once per state change with keys replaced; unknown `DD_SITE` or no key exits 2, nothing sent. Extend
  `test_datadog_agent_definition.py` for `dd-publisher` (contracts/hosted.md "Services")
- [X] T040 [US4] Create `observability/datadog/publisher.py`: reuse `collect_lag` of
  `observability/local/exporters/lag_exporter.py` (F12 `measure_lag` unchanged), every 15 s `POST /api/v2/series` over
  HTTPS with a request timeout
- [X] T041 [US4] Add `dd-publisher` to `observability/local/compose.ext-datadog.yml`: `build: ./exporters`, mounts of
  `../datadog/publisher.py`, `../../src` and `${STREAM_DIR_HOST:-../../tmp/stream}:/stream` read only, the variables of
  contracts/hosted.md only, `extra_hosts` as the lag exporter, command running the publisher. Check by building and
  importing with no network (`docker compose ... run --no-deps` with `--help` or an empty key exits 2); D4 stays
  `NOT RUN` in `FEATURE/gates.md`

**Checkpoint**: the hosted path is complete on paper and offline; D4 NOT RUN.

---

## Phase 7: User Story 5 - See the workspace jobs in the hosted service (P3)

**Goal**: a separate paused job that sends job state and stream lag. Workspace steps NOT RUN.

**Independent test**: library tests with fakes; nothing in `retail_daily` changes.

- [X] T042 [P] [US5] Write `tests/observability/test_metrics_export.py` for data-model.md `Job sample` and
  contracts/hosted.md "Workspace job": heartbeat on every run; success and duration of the daily job; offset age absent
  when `v_sales_stream_status` is missing or empty; no secret scope or key prints "not configured", succeeds, sends
  nothing; unknown `dd_site` fails before sending; send failure raises with no key in the text; 30 s timeout; in
  `databricks.yml` the job `retail_metrics_export` is paused and no `retail_daily` task depends on it
- [X] T043 [US5] Create `src/metrics_export_lib.py` (pure; fake-able readers and sender, `src/datadog_site.py`)
  implementing data-model.md `Job sample`
- [X] T044 [US5] Create `src/11_metrics_export.py` (Databricks notebook format; widgets `catalog`, `schema`, `dd_site`,
  `daily_job_id`; secret scope `retail_observability`, key `dd_api_key`; never prints the key)
- [X] T045 [US5] Add the job `retail_metrics_export` to `databricks.yml` (own job, paused schedule, serverless notebook
  task, `daily_job_id: ${resources.jobs.retail_daily.id}`); change nothing in `retail_daily`. Do not validate or deploy
  (no profile); W1 and W2 stay `NOT RUN` in `FEATURE/gates.md`
- [X] T046 [US5] Run `pytest tests/lineage tests/test_open_access_bundle.py`; classify `src/metrics_export_lib.py` (and
  `src/11_metrics_export.py` if reported) as read-only in `tests/lineage/test_lineage_expected.py`

**Checkpoint**: all five stories done as far as they can run.

---

## Phase 8: Polish and cross-cutting

- [X] T047 [P] Update `observability/local/README.md`: both extensions, on and off (`make f13b-up`/`f13b-down`,
  `--remove-orphans`), use the make targets for short runs (R5), spans lost after a stop and silently at a forced halt
  (R7), ports, Linux note (not tested), what `datadog` sends off the machine (the adapter's counters, traces and log
  lines with local paths, the lag gauges, and whatever else T035 recorded that the Agent collects; container metrics
  only if T035 saw them) and that it may cost money (FR-020)
- [X] T048 [P] Create `observability/datadog/README.md`: account and key needs, apply, the
  drill and what it cannot show, the L8 command of T034 (plan review W1), the export job and its secret, every step that
  is NOT RUN
- [X] T049 [P] Update `adapters/pos-adapter/README.md` (log file, masking, spans, agents, `TELEMETRY_DRAIN_SECONDS`) and
  `.env.example` (that setting, commented; no `DD_*` key, which lives in `observability/local/.env`)
- [X] T050 [P] Update `README.md` (short F13b section) and `CLAUDE.md` (commands, one architecture bullet, "nothing run
  against Datadog or a workspace"), and add the drill and test commands to `CONTRIBUTING.md`
- [X] T051 [P] Amend `docs/plan.md`: F13b section per plan.md "Where the plan entry does not hold" and the two accepted
  departures; remove Pushgateway from F13b in the summary table and in F13's text (research.md R12)
- [X] T052 Gate L10 (SC-001): following only `observability/local/README.md`, time from opening it to the first trace,
  15 minutes at most with downloads; record the time in `FEATURE/gates.md`
- [X] T053 Final checks: `ruff check` and `pytest tests/observability tests/lineage`, then the full `pytest` (a failure
  in F14b's files is ignored, not fixed or reported), `sqlfluff lint src`, the Java tests; `git diff` and `git status`
  show no secret, no file under `tmp/` and no F14b file changed by these tasks; `FEATURE/gates.md` marks every step not
  run as `NOT RUN` (FR-021)

---

## Dependencies and execution order

- Phase 1, then Phase 2, then the stories.
- US1 (Phase 3) needs Phase 2. MVP.
- US2 (Phase 4) needs US1: it extends `compose.ext-local.yml`, the dashboard and `build.gradle`.
- US3 (Phase 5) needs US1 (log file) and US2 (spans, agent download). The two extensions stay independent at run time
  (FR-003); this is a build-order dependency only.
- US4 (Phase 6) needs US3.
- US5 (Phase 7) needs only T002 and T004.
- Phase 8 after the stories in scope. T047 needs T035's record. T052 needs T047.
- Within a story: tests, then implementation, then the gate run. Tasks on the same file run in ID order
  (`build.gradle`: T011, T019, T023; `ext.py`: T005, T033; `compose.ext-datadog.yml`: T031, T041; `Makefile`: T007,
  T033, T038).

## Parallel examples

- Phase 2: T004, T006, T007 (T005 after T004).
- US1: tests T008 with T009; files T012, T013, T015, T016.
- US2: tests T019 with T020.
- US3: tests T027, T028, T029; then T030 with T032; T036 with T037.
- US5 can run beside US2 to US4.
- Polish: T047 to T051.

## Implementation strategy

1. **MVP**: Phases 1 to 3 (selection and local logs). Stop and check US1.
2. Phase 4: traces. The local path, which carries acceptance, is then complete.
3. Phases 5 and 6: the hosted path, offline only.
4. Phase 7: the export. Phase 8: documentation, timed walk-through, gates.
