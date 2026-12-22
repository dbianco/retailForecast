---

description: "Task list for F11: canonical sales event contract and point-of-sale adapter"
---

# Tasks: Canonical Sales Event Contract and Point-of-Sale Adapter (F11)

**Input**: Design documents in `specs/011-pos-adapter-kafka/`: plan.md, spec.md, research.md, data-model.md, contracts/,
quickstart.md, gates.md, reviews/plan-review.md

**Tests**: Included. FR-020 and the plan require JVM unit tests. Write each story's tests first and see them fail.

**Template**: from the installed specify CLI (1.5.1). `.specify/` has no scripts or templates; do not reinitialise it.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `JAVA` below means
`adapters/pos-adapter/src/main/java/com/retailforecast/pos`; `TEST` means
`adapters/pos-adapter/src/test/java/com/retailforecast/pos`; `FEATURE` means `specs/011-pos-adapter-kafka`.

## Plan review warnings and where they are settled

These decisions override the design documents where they differ; T003 brings those documents in line.

| # | Warning | Decision | Tasks |
| --- | --- | --- | --- |
| W1 | SIGTERM exits 143, not 0 | Spring's shutdown hook off; own hook waits for the drain, then `Runtime.halt(code)` | T017, T019, T035 |
| W2 | `flush()` can outlast 30 s | No `flush()`; `close(Duration)` drain, `max.block.ms` 10 s, hard halt at 28 s | T016, T017, T019 |
| W3 | Publish order vs FR-010 key | The key orders source rows into grouping; events publish by date, store, basket, product | T003, T011, T015 |
| W4 | Console consumer shows decimals as bytes | Registry-aware consumer for acceptance, `printEvents` for numbers, both documented as local | T018, T021 |
| W5 | Smoke test did not use the adapter's client | T001 publishes with the adapter's Java libraries and producer settings from a throwaway program | T001 |
| W6 | Confluent Cloud is not simply "free tier" | Correct the documents and tell the coordinator | T002, T033 |
| W7 | No fallback for `DeveloperRead` | Fallback ladder, recorded and approved before any broader role | T001, T031 |
| W8 | Compatibility check could compare nothing | CI fails closed on a missing or failed baseline | T023, T025 |

---

## Phase 1: Setup (entitlement gate first)

- [X] T001 **NOT RUN for Confluent Cloud**: passed on the local Docker stack only (coordinator decision; gates.md). **Confluent Cloud smoke test. Run before any repository code.** Needs a person with a Confluent Cloud account
  (a payment method is required; charges are possible). Steps:
  (1) create topic `retail.smoke` with 1 partition, plus admin Kafka and registry keys;
  (2) in a new directory outside the repository, write a throwaway Java producer using `kafka-clients` 3.9.2 and
  `io.confluent:kafka-avro-serializer` 7.9.9 with the adapter's settings (`SASL_SSL`/`PLAIN`, `acks=all`, idempotence,
  `avro.use.logical.type.converters=true`) and publish 10 records of `FEATURE/contracts/retail.sales.line.v1.avsc`;
  (3) consume them with `kafka-avro-console-consumer` (the registry-aware `kafka-console-consumer`, image
  `cp-schema-registry:7.9.9`);
  (4) set subject `retail.smoke-value` to `BACKWARD` and submit a version adding a required field without default.
  **Pass: 10 records consumed in order AND the registry rejects the change with an explicit compatibility error.**
  Also record, outside the pass rule: whether a service account can hold `DeveloperRead` on that one subject under
  Essentials (and, if not, the narrowest read-only registry role offered); whether topic `WRITE` alone lets it produce
  with idempotence. Delete the topic, subject, service account and keys. Record date, commands without secrets, output
  and verdict in `FEATURE/gates.md`.
  **If it fails or no account is available**: record that, run steps 1 to 4 against a throwaway local broker and
  registry (images 7.9.9, plaintext), make the local stack the committed primary path and mark US3 unverified.
- [X] T002 Using T001's findings, correct the "free tier" wording (payment method required, trial ends after 30 days,
  "first eCKU free" unconfirmed unless checked against Confluent's current pages) in `FEATURE/spec.md` (US3, FR-005,
  assumptions) and `docs/plan.md` (F11 scope, "Required accounts for the tutorial"), and report the finding to the
  coordinator or repository owner.
- [X] T003 [P] Record the decisions of the table above in the design documents: `FEATURE/plan.md` (W3, W4, W5),
  `FEATURE/research.md` (R4 fail-closed, R6 reading of FR-010, R8 shutdown without `flush` and with `max.block.ms` 10 s,
  R10 role fallback) and `FEATURE/quickstart.md` (V9 also checks that the exit status is 0).

## Phase 2: Foundational (blocks all stories)

- [X] T004 Create the Gradle build: `settings.gradle` (subproject `:pos-adapter` mapped to `adapters/pos-adapter`),
  wrapper 9.9.4 with `distributionSha256Sum` in `gradlew`, `gradlew.bat`, `gradle/wrapper/`, and
  `adapters/pos-adapter/build.gradle` (Spring Boot 3.5.16 starter only, `options.release = 21`, no toolchain download,
  `kafka-avro-serializer` 7.9.9 from `https://packages.confluent.io/maven/`, JUnit 5, no Mockito; `test` and `bootRun`
  run with the repository root as working directory).
- [X] T005 Update `.gitignore` (`!gradle/wrapper/gradle-wrapper.jar`, `.env`, `build/`, `.gradle/`) and verify with
  `git check-ignore` that the wrapper jar is not ignored and `.env` is.
- [X] T006 [P] Add the contract `contracts/events/retail.sales.line.v1.avsc`, copied from `FEATURE/contracts/`, with the
  fields `data-model.md` `SalesLineEvent.store_id`, `SalesLineEvent.product_id`, `SalesLineEvent.basket_id`,
  `SalesLineEvent.qty`, `SalesLineEvent.unit_price`, `SalesLineEvent.discount_pct` and `SalesLineEvent.event_ts`.
- [X] T007 [P] Add the application skeleton: `JAVA/PosAdapterApplication.java` and
  `adapters/pos-adapter/src/main/resources/application.yml` (structured `logstash` console logs, no web server,
  `spring.config.import=optional:file:.env[.properties]`, each variable of `FEATURE/contracts/adapter-config.md` mapped
  by an explicit `${NAME:default}` placeholder). Check `./gradlew :pos-adapter:test` passes.

**Checkpoint**: the build runs on a fresh clone.

## Phase 3: User Story 1 - Events flow on the local broker (P1) 🎯 MVP

**Goal**: one command publishes the backfill to the local stack and the events can be read.

**Independent test**: fresh clone, start compose, `./gradlew :pos-adapter:bootRun`, consume the topic (quickstart V1 to V4,
V9 to V11).

### Tests (write first)

- [X] T008 [P] [US1] `TEST/AdapterPropertiesTest.java`: local-mode defaults; reversed or out-of-data range exits 2; a valid
  empty range gives 0 events; inputs as in `data-model.md` `Run.inputs`. Tests must not read a developer's `.env`.
- [X] T009 [P] [US1] `TEST/source/SalesCsvReaderTest.java`: month-by-month reading; skip and count rules of
  `data-model.md` `DailySalesRow.store_id` and `DailySalesRow.units_sold`; an unparsable value fails naming file and line.
- [X] T010 [P] [US1] `TEST/basket/BasketBuilderTest.java`: `data-model.md` `SalesLineEvent.qty`, `SalesLineEvent.basket_id`
  and `SalesLineEvent.event_ts`; one line per product per basket; same output for two runs and for a sub-range; golden
  file in `adapters/pos-adapter/src/test/resources/golden/`.
- [X] T011 [P] [US1] `TEST/basket/FullDataReconciliationTest.java` over all of `data/sales/`: zero unit differences per
  store, product and day; skips 167 and 168; 4,888 zero-unit rows; publication order is date, store, basket, product
  (rows enter the grouping in `(sale_date, store_id, product_id)` order).
- [X] T012 [P] [US1] `TEST/publish/EventPublisherTest.java` and `RateLimiterTest.java` with `MockProducer` and a fake clock:
  key is `basket_id`; `data-model.md` `SalesLineEvent.unit_price` and `SalesLineEvent.discount_pct` keep their scale;
  first send error stops; `close` is bounded and `flush` is never called; rate is not exceeded; 0 means unlimited.
- [X] T013 [P] [US1] `TEST/run/BackfillRunnerTest.java`: states and summary fields of `data-model.md` `Run.state` and
  `Run.summary`; exit codes 0, 1, 2; a stop request mid-run (also while waiting for acknowledgements) stops reading and
  drains; unacknowledged events at the end give 1.

### Implementation

- [X] T014 [P] [US1] Implement `JAVA/AdapterProperties.java` (local mode, range and date validation per
  `FEATURE/contracts/adapter-config.md`) and `JAVA/source/SalesCsvReader.java` (T008, T009).
- [X] T015 [US1] Implement `JAVA/basket/BasketBuilder.java` per research.md R6, pure and deterministic (T010, T011).
- [X] T016 [US1] Implement `JAVA/publish/EventPublisher.java` and `JAVA/publish/RateLimiter.java`: `acks=all`,
  idempotence, `max.block.ms` 10 000, `delivery.timeout.ms` 60 000, local schema auto-registration, drain only through
  `close(Duration)` (T012).
- [X] T017 [US1] Implement `JAVA/run/BackfillRunner.java`: preflight (`partitionsFor` and a registry call) with bounded
  retry, month-by-month publishing, then wait for acknowledgements in a loop that watches the stop flag, then
  `close(Duration.ofSeconds(15))`, then log the summary. Authentication or authorization errors and registry 401/403
  exit 2; broker, registry, publish and unparsable-data errors exit 1 (T013).
- [X] T018 [P] [US1] Implement `JAVA/tools/PrintEvents.java` and the `printEvents` Gradle task in
  `adapters/pos-adapter/build.gradle`: a local-only consumer printing all seven fields with decimals as numbers.
- [X] T019 [US1] In `JAVA/PosAdapterApplication.java` and `JAVA/run/ShutdownCoordinator.java`: set
  `spring.main.register-shutdown-hook=false`; register one JVM hook that sets the stop flag, waits for the runner to
  finish, flushes stdout and calls `Runtime.halt(runnerExitCode)`, or `halt(1)` if it has not finished after 28 s.
  Never call `System.exit` inside the hook. Add `TEST/run/ShutdownCoordinatorTest.java` with an injected halt function.
- [X] T020 [P] [US1] Create `docker-compose.kafka.yml` per research.md R9: KRaft broker and registry 7.9.9, ports on
  `127.0.0.1` with `KAFKA_PORT` and `SCHEMA_REGISTRY_PORT` overrides, one-shot creation of the 6-partition topic,
  compatibility `backward`, internal listener `kafka:29092`, health checks so `up -d --wait` works.
- [X] T021 [US1] Write `adapters/pos-adapter/README.md`: prerequisites, run, configuration, and consume. Give
  `kafka-avro-console-consumer` as the acceptance command; say that plain `kafka-console-consumer` shows encoded bytes,
  that the Avro one shows the two decimals as escaped bytes, and that `./gradlew :pos-adapter:printEvents` (local stack
  only) shows numbers.
- [X] T022 [US1] Run quickstart V1 to V4 and V9 to V11 and record results in `FEATURE/gates.md`. For V9, use `java -jar`
  with a rate limit so the signal arrives mid-run; check exit status 0, exit within 30 s and topic offsets equal to the
  acknowledged count; repeat with the broker stopped just before the signal (status 1, within 30 s).

**Checkpoint**: MVP complete.

## Phase 4: User Story 2 - The contract protects its consumers (P2)

**Goal**: a breaking change is stopped in CI and by the registry.

**Independent test**: quickstart V5 and V6.

- [X] T023 [P] [US2] `TEST/contract/CompatibilityTest.java` per research.md R4, for `data-model.md`
  `EventContract.compatibility`: `AvroSchema.isBackwardCompatible` against `CONTRACT_BASELINE_DIR`; any change of logical
  type, precision or scale fails; fixtures prove one breaking change rejected and one compatible change accepted.
  Fail closed: when `CI=true`, an unset variable, a missing directory or a missing `extracted.ok` marker fails the test;
  outside CI an unset variable skips the baseline comparison with a visible message. A contract present in the baseline
  and missing now fails; a marker with no baseline file means a new contract and passes.
- [X] T024 [P] [US2] Add `contracts/events/retail.sales.line.v1.schema.json` and `TEST/contract/JsonSchemaParityTest.java`,
  which derives the expected JSON Schema from the `.avsc` and compares parsed JSON (research.md R5).
- [X] T025 (Job added; not yet run on GitHub.) [US2] Add job `adapter` to `.github/workflows/ci.yml` (actions pinned by SHA, `fetch-depth: 0`, Temurin 21,
  Gradle cache, `./gradlew :pos-adapter:test`). The baseline step uses `set -euo pipefail`, takes the PR base SHA or
  `github.event.before`, fails unless `git cat-file -e "$SHA^{commit}"` succeeds, uses `git ls-tree` to tell "file not on
  base" from an error, writes files to `build/contract-baseline/` with `git show`, writes `extracted.ok` last and passes
  `CONTRACT_BASELINE_DIR`. Do not rename existing jobs.
- [X] T026 [US2] Add to `adapters/pos-adapter/README.md` the registry recipe against the local registry (and the cloud
  one, by an administrator): required field without default rejected, optional field accepted; say how a really breaking
  change becomes `v2`.
- [X] T027 [US2] Run quickstart V5 and V6, plus the job's baseline script locally with a bad SHA (must fail), and record
  results in `FEATURE/gates.md`.

## Phase 5: User Story 3 - Publish to Confluent Cloud (P3)

**Goal**: the same command publishes to the project's cloud topic with a write-only principal.

**Independent test**: quickstart V7 and V8. If T001 failed, do T028 to T031 and record T032 as unverified.

- [X] T028 **NOT RUN against a cloud**: local tests pass (gates.md). [P] [US3] `TEST/CloudModeTest.java`: mode selection of `FEATURE/contracts/adapter-config.md`; a missing value
  exits 2 naming the variable; startup and failure logs captured with fake secrets contain none of them.
- [X] T029 **NOT RUN against a cloud**: local tests pass (gates.md). [US3] Implement cloud mode in `JAVA/AdapterProperties.java` and `JAVA/publish/EventPublisher.java`:
  `SASL_SSL` with `PLAIN`, `https` registry with basic auth, auto-registration off, preflight lookup of the registered
  schema (T028).
- [X] T030 **NOT RUN against a cloud** (gates.md). [P] [US3] Add `.env.example` at the repository root with the names of
  `FEATURE/contracts/adapter-config.md` only, no values.
- [X] T031 **NOT RUN**: commands written from the CLI reference, none executed (gates.md). [US3] Document administrator provisioning in `adapters/pos-adapter/README.md` with exact commands, following
  `FEATURE/contracts/cloud-provisioning.md`, and update that file with T001's findings. Role fallback if subject-level
  `DeveloperRead` is unavailable: use the narrowest read-only registry role T001 found, record it in `FEATURE/gates.md`
  as a deviation from FR-016, and get the owner's approval before granting it; never grant registry write or admin. With
  no acceptable read-only role, US3 stays unverified. If topic `WRITE` alone did not allow producing, add only the
  cluster permission for idempotent writes and record it.
- [X] T032 **NOT RUN**: cloud only; US3 unverified. [US3] With the adapter's own keys run quickstart V7 (publish works; consume, delete topic and write another
  topic are refused) and V8 (wrong secret: exit 2, clear message, no secret), and record results in `FEATURE/gates.md`.

## Phase 6: Polish

- [X] T033 [P] Update root `README.md`: section "Running the stack locally" pointing to the adapter README, and the
  accounts note with the corrected Confluent Cloud terms from T002.
- [X] T034 [P] Update `CONTRIBUTING.md` (new `adapter` check; making it required is a repository setting) and `CLAUDE.md`
  (commands and architecture of the adapter and contract).
- [X] T035 **NOT RUN for the fresh-clone check** (needs a commit); the other checks ran (gates.md). Run quickstart V12 on a fresh clone, timed, plus `ruff check .`, `sqlfluff lint src` and
  `pytest --cov --cov-fail-under=80`; confirm no change under `src/` or `data/` and no secret in the diff; record results,
  including the V9 exit status, in `FEATURE/gates.md`.

---

## Dependencies & Execution Order

- T001 before everything. T002 and T003 follow it.
- Phase 2: T004 first, then T005; T006 and T007 in parallel after T004.
- US1: tests T008 to T013; then T014 → T015 → T016 → T017 → T019; T018 and T020 any time after T016 and T004;
  T021 then T022 last.
- US2: needs Phase 2; independent of US1 code except T026, which needs the README from T021.
- US3: needs US1 (T016, T017); T031 needs T021 and T001; T032 needs T029 to T031.
- Polish: after the stories wanted.

## Parallel Examples

- US1: T008, T009, T010, T011, T012 and T013 together; then T018 and T020 alongside T019.
- US2: T023 and T024 together.
- US3: T028 and T030 together.

## Implementation Strategy

MVP is Phases 1 to 3 (User Story 1): stop and validate with T022. Then US2 (protects the contract before F12 consumes it),
then US3 (needs the cloud account). Each story ends with its own recorded check. Commit only when the owner asks.
