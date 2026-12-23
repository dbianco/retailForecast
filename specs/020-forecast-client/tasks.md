---

description: "Task list for F14b: forecast client, enriched event and prediction demo"
---

# Tasks: Forecast Client, Enriched Event and Prediction Demo (F14b)

**Input**: Design documents in `specs/020-forecast-client/`: spec.md, plan.md, research.md (R1 to R12),
data-model.md, contracts/, quickstart.md, reviews/

**Tests**: Included (spec FR-020). In each phase, write the tests first and see them fail.

**Order**: run tasks in the order they are listed, which is not always number order. Java compiles a module's whole test
source set, so a test of a class that does not exist yet stops every other test of that module from running. Each Java
test task therefore sits just before the implementation that satisfies it.

**Layout**: follows the 013 and 018 `tasks.md`. `.specify/` does not exist: do not create it, do not read or write
`.specify/feature.json`; no constitution check.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/020-forecast-client`, `ADAPTER` means `adapters/pos-adapter`, `JAVA` means
`adapters/pos-adapter/src/main/java/com/retailforecast/pos`, `CLIENT` means `adapters/pos-adapter/forecast-client`.

Rules for every task:

- Code, comments, logs, documents and test names in English. Python keeps Python 3.9 syntax (ruff `target-version`),
  although the demo runs on 3.11.
- Tests need no broker, registry, workspace, network beyond loopback or credentials.
- No command, script or example uses the `DEFAULT` Databricks profile. No data goes to an external service.
- No test reads the root `.env`. Every command that means to use the stand-in, in any document, sets
  `FORECAST_ENDPOINT_URL=http://127.0.0.1:8077/invocations` itself (the adapter and the demo), because the root `.env`
  of someone who did F14 holds the workspace URL and the environment is what wins over it.
- `src/`, `serving/`, `databricks.yml` and `.github/workflows/ci.yml` are not edited. No new workspace grant.
- With the switch off, F11 and F13 behaviour does not change.
- A workspace, Datadog or Confluent Cloud step is `NOT RUN` in `FEATURE/gates.md`; nothing claims it works.
- Another pipeline writes `specs/019-observability-extensions/` and may edit shared files (`README.md`, `CLAUDE.md`,
  `pyproject.toml`, `docker-compose.kafka.yml`, `.env.example`, `settings.gradle`). Never touch its directory. In
  shared files read again just before editing and change only the lines needed; never rewrite a whole file.
- Do not commit unless the owner asks.

## Plan review warnings

| # | Warning | How it is settled | Tasks |
| --- | --- | --- | --- |
| W1 | The fixture input must be on the client module's own test task | `inputs.file` of the fixture and `workingDir = rootDir` on `:pos-adapter:forecast-client:test` | T002 |
| W2 | Settings reach `AdapterProperties` through `application.yml` | Four entries added there, with a test that reads the file | T016, T017 |
| W3 | streamlit 1.69.0 needs Python 3.11; the quickstart has no install step | `apps/forecast_demo/requirements.txt`; 3.11 and the install command in the READMEs and quickstart B | T001, T036, T037 |
| W4 | A blocked send is not in the stop bound; draining waits for the line producer only | Draining waits for both producers. On close the two producers close **at the same time** (lines 15 s, enriched 8 s). Only one send can be blocked (one thread, `max.block.ms` 10 s), so the worst case is 10 + 15 = 25 s, inside 28 s. Not counted: a first enriched send blocked in the registry (T015, 5 s connect and 5 s read on top of `max.block.ms`), accepted as unlikely because the line send precedes it | T022, T023, T024 |
| W5 | The demo has no case for 429, 5xx, timeout, other 400 or 404 | The demo deliberately makes one attempt and does not retry (FR-007 retry is the adapter client's). The message per case is in T031 | T030, T031 |

W4 is stated in `contracts/configuration.md`. W5 is stated in the spec's edge cases, `contracts/demo-screen.md` and the
README (T037): the demo does not retry, the user submits again.

## Where the plan entry does not match the code

Recorded in `FEATURE/spec.md` (items 1 to 11) and `FEATURE/plan.md` (five findings of R12). They still hold. The ones
that change tasks: the endpoint returns no feature row; the scoring principal reads no offline rows in `enforced` mode;
only 56 days can be scored; `:pos-adapter:test` does not run a nested module's tests; `JsonSchemaParityTest` and
`printEvents` know the line contract only.

---

## Phase 1: Setup

- [X] T000 NOT RUN: Track B entitlement smoke test (`docs/plan.md`, "Entitlement smoke test as T001 of every Track B
  PRD"). That list has no F14b entry, so this feature's test is: with F14 deployed on Free Edition, from a laptop, with
  the scoring principal's token and never the `DEFAULT` profile, one `POST` to the invocations URL with one record
  inside the served window, then one outside it. Pass: the first answers 200 with one prediction of three numbers within
  180 s, cold start included; the second answers 400 with a message containing `feature date out of horizon`. No
  workspace is available, so it has not run. It is recorded as gate S0 in `FEATURE/gates.md` and does not block local
  work. It is numbered T000 to keep the other task numbers.
- [X] T001 [P] Create `apps/forecast_demo/requirements.txt` (needs Python 3.11 or newer, said in a comment):
  `streamlit==1.69.0`, `pandas`, `numpy`, `scikit-learn`, `requests` with the pins of `requirements-test.txt`,
  `databricks-sql-connector` and `databricks-sdk` with the pins of `apps/catalog_search/requirements.txt`. In
  `pyproject.toml` add `apps/forecast_demo` to pytest `pythonpath`, coverage `source` and ruff `src`, and
  `apps/forecast_demo/app.py` to coverage `omit`.
- [X] T002 [P] Create the module: `include ':pos-adapter:forecast-client'` in `settings.gradle` (projectDir
  `adapters/pos-adapter/forecast-client`), and `CLIENT/build.gradle`: `java-library`, Java release 21, UTF-8,
  `mavenCentral()`, `implementation platform('org.springframework.boot:spring-boot-dependencies:3.5.16')`,
  `jackson-databind`; tests: JUnit Jupiter, AssertJ, platform launcher. No Spring dependency. Its `test` task:
  `useJUnitPlatform()`, `workingDir = rootDir`,
  `inputs.file(rootProject.file('tests/fixtures/forecast_endpoint_contract.json'))` (W1). In `ADAPTER/build.gradle`:
  `implementation project(':pos-adapter:forecast-client')` and
  `tasks.named('test') { dependsOn ':pos-adapter:forecast-client:test' }`. `./gradlew :pos-adapter:test` passes.

---

## Phase 2: Foundational (blocks all stories)

**Goal**: one committed statement of the F14 contract, and a local stand-in that speaks it (FR-014, FR-015).

- [X] T003 Tests first: `tests/forecast_demo/test_standin_contract.py` and the fixture
  `tests/fixtures/forecast_endpoint_contract.json` (request, response, and the message of each refusal: missing field,
  bad date, out of horizon, no features, schema differs; first and last date of a sample window). The test builds each
  of them from `src/serving_lib.py` (`REQUEST_FIELDS`, `score`'s columns, `check_request`, `feature_window` dates) and
  fails on any difference (research R7).
- [X] T004 Tests first: `tests/forecast_demo/test_standin_server.py`, per `FEATURE/contracts/forecast-endpoint.md`
  "Stand-in only": window 2026-11-03 to 2026-12-28; `POST /invocations` answers in request order; refusals are 400
  `INVALID_PARAMETER_VALUE` with the `serving_lib` text; a missing field; empty records and a body over 1 MiB refused;
  `GET /feature-row` (200 with `null` for empty values, 404); `GET /health`; bound to `127.0.0.1`. Start it on port 0.
  Build the window once per module.
- [X] T005 Implement `apps/forecast_demo/standin.py` (research R6), making T003 and T004 pass. Insert `src/` on
  `sys.path`; read `data/sales`, `data/stores`, `data/products`, `data/promotions`; drop rows with no store, no date or
  negative units; `feature_window(add_features(build_panel(...)), last_sales_date, "standin")`. Left-join the request on
  the three keys (`sale_date` = `feature_date`, request order kept) and call `serving_lib.score` with three stand-in
  models (point = mean of `lag_28` to `lag_49`, 0 when all empty; low 0.6 x, high 1.4 x). When a request field is
  absent or null, call `check_request` before the join. `ThreadingHTTPServer`, port `STANDIN_PORT` (8077). No token
  check.

**Checkpoint**: `python apps/forecast_demo/standin.py` answers the contract.

---

## Phase 3: User Story 1 - Sales events arrive with their forecast (P1) MVP

**Goal**: with `ADAPTER_ENRICH_FORECAST=true`, each published line has an event on `retail.sales.forecast.v1`.

**Independent test**: quickstart B1 to B3.

### Contract

- [X] T006 [US1] Tests first: in `ADAPTER/src/test/java/com/retailforecast/pos/contract/JsonSchemaParityTest.java`
  run the check for both contracts and map `double` to `number`.
- [X] T007 [US1] Create `contracts/events/retail.sales.forecast.v1.avsc`, `.schema.json` and `.md` per
  `FEATURE/contracts/enriched-event.md` (field types, `doc` on every field, all required, everything under "What the
  document must say", cloud mode NOT RUN); data-model.md "Forecast key" `sale_date`. In `ADAPTER/build.gradle`,
  `processResources` also copies the new `.avsc` into `contracts/`. T006 and `CompatibilityTest` pass.

### Forecast client (module)

- [X] T010 [P] [US1] Tests first: `CLIENT/src/test/java/com/retailforecast/forecast/EndpointUrlTest.java` (FR-008 and
  "URL rules" of `FEATURE/contracts/configuration.md`: `https`, or `http` for loopback; no user info; loopback means
  source `standin`, else `endpoint`; token required unless loopback; the token never appears in a message).
- [X] T011 [US1] Implement in `CLIENT/src/main/java/com/retailforecast/forecast/`: `ForecastKey`
  (data-model.md "Forecast key" `store_id`, `product_id`, `sale_date`), `ForecastAnswer` (sealed: forecast, refused,
  unavailable; data-model.md "Forecast answer", with the HTTP status kept on unavailable), `EndpointUrl`,
  `HttpTransport` and its `java.net.http` implementation (`sendAsync`, 60 s timeout, redirects never followed, stop
  checked every 100 ms). T010 passes.
- [X] T008 [P] [US1] Tests first: `CLIENT/src/test/java/com/retailforecast/forecast/ForecastClientTest.java` with a fake
  transport, clock and sleeper: batches of one date and at most 100 keys; duplicate and cached keys not asked; 24 h
  expiry; horizon refusal settles the whole date; "no features" bisected until the key is alone; other 400, 404,
  unreadable 200, wrong prediction count and 3xx are rejected; 401/403; retries of connection error, timeout, 408, 429,
  5xx with pauses 1, 2, 4, 8, 16, 16 within 180 s; open state after the first Unavailable; stop flag ends a wait and an
  in-flight request.
- [X] T009 [P] [US1] Tests first: `CLIENT/src/test/java/com/retailforecast/forecast/ContractFixtureTest.java` reads
  `tests/fixtures/forecast_endpoint_contract.json`: the client writes the fixture's request, reads its response and
  classifies each refusal message.
- [X] T012 [US1] Implement `ForecastClient` there (same directory): `lookup(keys, stopRequested)` returning an answer per
  key and counting requests; data-model.md "Client state"; `FEATURE/contracts/forecast-endpoint.md`; research R1, R3,
  R4. Records carry the three fields only. T008 and T009 pass.

### Adapter

- [X] T015 [US1] In `JAVA/publish/EventContract.java` add `FORECAST_SCHEMA` (the second resource). In
  `JAVA/publish/EventPublisher.java` add the second producer's config: a copy of `producerConfig` with
  `client.id=pos-adapter-forecast` and registry `http.connect.timeout.ms` and `http.read.timeout.ms` of 5000; the line
  producer's config is unchanged.
- [X] T016 [US1] Tests first: extend `ADAPTER/src/test/java/com/retailforecast/pos/AdapterPropertiesTest.java`: the four
  settings of `FEATURE/contracts/configuration.md` (switch `true`/`false` only; topic default and different from the
  sales topic; URL required and valid; token required unless loopback; token redacted and absent from `toString`). Add
  one test that loads `application.yml` and checks the four `adapter.*` entries exist with those variable names (W2).
- [X] T017 [US1] Add the four fields to `JAVA/AdapterProperties.java` and, in
  `ADAPTER/src/main/resources/application.yml`, `enrich-forecast: "${ADAPTER_ENRICH_FORECAST:}"`,
  `topic-forecast: "${KAFKA_TOPIC_FORECAST:}"`, `forecast-endpoint-url: "${FORECAST_ENDPOINT_URL:}"`,
  `forecast-endpoint-token: "${FORECAST_ENDPOINT_TOKEN:}"` (W2). T016 passes.
- [X] T013 [US1] Tests first: `ADAPTER/src/test/java/com/retailforecast/pos/enrich/ForecastEnrichmentTest.java` with
  `MockProducer`: one event per line for which there is an answer, key `basket_id`, fields of
  `FEATURE/contracts/enriched-event.md`, `sale_date` = UTC date of `event_ts`; repeated keys asked once; a synchronous
  error or failed callback stops enriched sending only; counters of data-model.md "Run counters" and its invariant.
- [X] T018 [US1] Implement `JAVA/enrich/ForecastEnrichment.java` (interface with a no-op) and the enabled
  implementation in the same package: day lookup, per-line send after the line, own acknowledged, failed and
  outstanding counts, `close(timeout)`. T013 passes.
- [X] T019 [US1] Tests first: add `ADAPTER/src/test/java/com/retailforecast/pos/enrich/ForecastPreflightTest.java`:
  missing forecast topic or cloud subject, and HTTP 401, 403, 404 of the preflight call, map to exit 2; unreachable
  endpoint does not fail preflight (research R5).
- [X] T020 [US1] Implement `JAVA/enrich/ForecastPreflight.java`: `AdminClient.describeTopics` for the forecast topic
  (bounded to 10 s), in cloud mode `getVersion` of the subject, then one real client call for the first store, product
  and day of the range (read with a throwaway `SalesCsvReader.Counters`). T019 passes.
- [X] T021 [US1] Add the enrichment counters to `JAVA/run/RunSummary.java` as an optional nested record, `null` when
  off; log its eight fields only when present, plus "the forecast token was rejected or has expired" when
  `not_enriched_auth` is above zero.
- [X] T014 [US1] Tests first: extend `ADAPTER/src/test/java/com/retailforecast/pos/run/BackfillRunnerTest.java` with a
  fake client and two `MockProducer`s: line events equal those without enrichment (value and key) when all answers
  succeed, when the endpoint is unreachable and when the second producer fails; comparison is by count per
  `(basket_id, product_id)`; every row of the exit-code table of `FEATURE/contracts/configuration.md`, the line run's
  code winning; preflight failures publish nothing; summary fields present.
- [X] T022 [US1] Change `JAVA/run/BackfillRunner.java`: run the forecast preflight inside preflight, after the line one;
  before each day's lines, look up that day's distinct keys; publish the line first, then its enriched event; the
  draining loop waits while the line publisher **or** the enriched producer has outstanding events, and ends on a line
  error or a stop (W4). Exit codes per the table.
- [X] T023 [US1] In the same file, close the two producers at the same time: start the enriched `close(8 s)` on its own
  thread, run the line `close(15 s)`, then join (W4). Add a test in `BackfillRunnerTest` that fails if the closes are
  sequential (two producers whose `close` each block until both have started). Each wait for "both closes started" has a
  time limit, so a sequential implementation fails the test instead of hanging the run.
- [X] T024 [US1] Wire it in `JAVA/run/BackfillJob.java`: build the client, the second `KafkaProducer` and the
  enrichment only when on; add the token to redaction; stop flag passed to the client. `ShutdownCoordinator` and
  `PosAdapterApplication` unchanged. T014 passes; `./gradlew :pos-adapter:test` passes.

### Local stack

- [X] T025 [P] [US1] In `docker-compose.kafka.yml`, `create-topics` also creates `retail.sales.forecast.v1` (6
  partitions, replication 1) by appending to the existing command chain; the line topic's settings do not change.
- [X] T026 [P] [US1] In `JAVA/tools/PrintEvents.java` take a second argument naming the topic and print the fields of the
  record's own schema; without it the output is byte for byte as today (`FEATURE/contracts/configuration.md`).

**Checkpoint**: quickstart B1 to B3 works against the stand-in.

---

## Phase 4: User Story 2 - Nothing changes when enrichment is off (P1)

**Goal**: unset or `false` behaves as F11 and F13. **Independent test**: the F11 tests and one backfill each way.

- [X] T027 [US2] Tests in `AdapterPropertiesTest.java` and `BackfillRunnerTest.java`: unset and `false`; a bad
  `FORECAST_ENDPOINT_URL` or missing token is ignored; `ADAPTER_ENRICH_FORECAST=yes` is exit 2; no second producer is
  created; no forecast preflight runs; the summary has exactly the F11 fields. Fix `BackfillJob.java`,
  `AdapterProperties.java` or `BackfillRunner.java` where one fails. Existing tests pass without changed expectations.

---

## Phase 5: User Story 3 - See one prediction end to end (P2)

**Goal**: a one-form app showing point, range and feature row (FR-016, FR-017).

**Independent test**: quickstart B4. Needs Phase 2 only, not US1.

- [X] T028 [P] [US3] Tests first: `tests/forecast_demo/test_demo_settings.py`, per the settings table of
  `FEATURE/contracts/configuration.md`: default URL is the stand-in, environment wins over root `.env`, empty means not
  set, `DEFAULT` profile refused, `CATALOG` and `SCHEMA` characters, URL rules, secret never in a message.
- [X] T029 [US3] Implement `apps/forecast_demo/demo_settings.py`. T028 passes.
- [X] T030 [US3] Tests first: `tests/forecast_demo/test_demo_service.py` and `test_demo_sources.py` with fakes: every
  result case of `FEATURE/contracts/demo-screen.md` and of T031; exactly one attempt; data-model.md "Feature row (demo)"
  `values`, `origin`, state and each unavailable reason; the workspace read is a parameterized `SELECT` on the three
  keys; no Databricks import on the loopback path.
- [X] T031 [US3] Implement `apps/forecast_demo/demo_service.py` (rules and messages) and `demo_sources.py` (invocation
  with a 60 s timeout and no retry, no redirects; `GET /feature-row`; warehouse read with the named profile, Databricks
  libraries imported inside the function). No number is shown for any failure. Messages (W5): timeout: "no answer within
  60 s; the endpoint may be starting from zero, submit again"; 429: "the endpoint is busy (429); wait and submit
  again"; 5xx: "the endpoint failed (status); it may be starting, submit again"; 401/403: "the token was rejected or has
  expired"; 404: "nothing answers at this path (404); check FORECAST_ENDPOINT_URL"; other 400, unreadable 200 or wrong
  count: "the endpoint rejected the request (status)"; not reachable: how to start the stand-in, or to check the URL.
  T030 passes.
- [X] T032 [US3] Tests first: `tests/forecast_demo/test_demo_screen.py` with `AppTest` and patched sources (as
  `tests/forecast_review/test_app_screen.py`): a valid submit shows point, range, stand-in warning and row; an
  out-of-window date shows the refusal and no number; an unavailable row keeps the forecast.
- [X] T033 [US3] Implement `apps/forecast_demo/app.py` per `FEATURE/contracts/demo-screen.md`: store and product lists
  from `data/`, date default 2026-11-24, values sent through the click callback, the result showing its own key, the two
  row labels. T032 passes.

**Checkpoint**: both programs of quickstart B2 and B4 run offline.

---

## Phase 6: Polish and cross-cutting

- [X] T034 [P] In `.env.example` document `ADAPTER_ENRICH_FORECAST`, `KAFKA_TOPIC_FORECAST`, `STANDIN_PORT` and the demo
  settings (`DATABRICKS_HOST`, `DATABRICKS_PROFILE`, `WAREHOUSE_ID`, `CATALOG`, `SCHEMA`), and reword the F14 comment on
  `FORECAST_ENDPOINT_URL` and `FORECAST_ENDPOINT_TOKEN` (now also read by the adapter and the demo). A name already in
  the file is not repeated.
- [X] T035 [P] Complete `FEATURE/gates.md` (it exists with gate S0 of T000): add gates W1 to W4 and C1 of
  `FEATURE/plan.md` under "Unverified items", all NOT RUN, and a place for the local results of T038.
- [X] T036 [P] Update `ADAPTER/README.md`: switch, settings, exit codes, `printEvents` on the second topic, cached and
  best-effort limits, never summing the triplet; cloud mode (NOT RUN): the administrator's commands to create the topic
  and register the schema, write on the topic and read on its subject (FR-013).
- [X] T037 Update `README.md` (FR-021: local walkthrough with `python3.11 -m venv .venv`,
  `pip install -r apps/forecast_demo/requirements.txt` before the stand-in and app (W3), workspace variant marked NOT
  RUN with a named profile), add the same install step to section B of `FEATURE/quickstart.md`, and add the F14b entry
  to `CLAUDE.md` (commands and architecture). In the README, the walkthrough's adapter and demo commands both set the
  stand-in URL as in quickstart B, with the reason; the workspace variant is the same commands without that setting. Say
  that the demo makes one attempt and does not retry: after a timeout, 429 or 5xx the user submits again.
- [X] T038 Run `ruff check .`, `pytest --cov --cov-fail-under=80` (the F17 drift test included) and
  `./gradlew :pos-adapter:test`. Then, if Docker is available, run `FEATURE/quickstart.md` B and C in a Python 3.11
  environment, including Ctrl-C during a wait (within 30 s) and the default week on and off (SC-004); record results
  and times in `FEATURE/gates.md`. What was not run is NOT RUN there.

---

## Dependencies

- Phase 1 then Phase 2. US1 needs both. US2 needs US1's code. US3 needs Phase 2 only.
- US1: T006 → T007; T010 → T011 → T008, T009 → T012; then T015 → T016 → T017 → T013 → T018 → T019 → T020 → T021 → T014
  → T022 → T023 → T024. T015 needs T007. T025 and T026 are independent.
- Polish: T038 last.

## Parallel examples

- Setup: T001 with T002.
- US1: T008 with T009; T025 with T026.
- US3 can be built beside US1 (T028 to T033).
- Polish: T034, T035, T036.

## Implementation strategy

MVP: Phases 1 to 3 (enriched events against the stand-in). Then US2 to prove no regression (required before any merge,
P1), then US3, then polish.
