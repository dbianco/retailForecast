# Research: F11 (2026-12-22)

## R1. Runtime and build

- **Decision**: Spring Boot 3.5.16, Gradle wrapper 9.9.4 (with `distributionSha256Sum`), `options.release = 21`, no
  toolchain download.
- **Rationale**: FR-018 allows "a JDK"; Gradle supports Java 27 only from 9.8. Spike on JDK 27.0.1: Boot plugin 3.5.16,
  compile, `@SpringBootTest` and `bootRun` passed; resolved kafka-clients 3.9.2 and Avro 1.11.5.
- **Limits**: outside Boot 3.5's documented matrix (Java 17 to 25, Gradle 7.6/8.4+), and 3.5 is past open-source support.
  CI runs on Temurin 21. Tests use hand-written fakes and `MockProducer`, no Mockito (not tried on 27).
- **Rejected**: Boot 4.x (F11 says 3.x); Gradle 8.14 (cannot run on 27); toolchain auto-provisioning (another download).

## R2. Kafka client

- **Decision**: plain `KafkaProducer<String, GenericRecord>` with `acks=all`, idempotence, key = `basket_id`.
- **Rationale**: one topic, send and flush; `MockProducer` covers unit tests. GenericRecord avoids code generation.
- **Rejected**: spring-kafka and the Avro Gradle plugin (more moving parts for one producer).

## R3. Contract types and readability

- **Decision**: `unit_price` `decimal(10,2)`, `discount_pct` `decimal(5,4)` (coordinator), `qty` int,
  `event_ts` `timestamp-millis`; serializer with `avro.use.logical.type.converters=true`.
- **Evidence** (throwaway cp 7.9.9 broker and registry): `kafka-avro-console-consumer` prints decimals as escaped bytes,
  for example `"unit_price":"\u0003Ã"` for 9.63; with logical type converters on the consumer it fails with
  `ClassCastException`.
- **Decision**: README shows the console consumer (F11 acceptance) and `./gradlew :pos-adapter:printEvents`, a small
  consumer that prints the numbers (US1 scenario 2). Local stack only: the cloud adapter key cannot read.
- **Rejected**: `double` (contradicts the decision, loses exactness); scaled integers (same).

## R4. Compatibility check in CI

- **Decision**: a JUnit test calls Confluent's `AvroSchema.isBackwardCompatible` (the registry's own rule) on the working
  copy against the base branch copy. The CI job extracts it with `git show <base sha>:<path>` into `build/` and passes
  `CONTRACT_BASELINE_DIR` (`fetch-depth: 0`). PR: base SHA; push: `github.event.before`. A contract file that exists on
  the base and is missing now fails; a new file passes.
- **Also**: the test fails if a logical type, precision or scale changes. Evidence: the 7.9.9 registry reported
  precision 10 to 12 and scale 2 to 3 as compatible, although old readers would misread the values. It rejected a new
  field without default and accepted one with default.
- **Fixtures**: unit tests also prove the checker rejects a breaking and accepts a compatible change (US2 scenarios 1-3).
- **Rejected**: a committed baseline file (the same PR can edit it and pass); querying the registry (FR-004 and US2 need
  no registry or credentials); Gradle registry plugin (needs a server).
- A breaking change that is really wanted becomes a new `...v2.avsc` and topic.
- Fail closed in CI: an unset `CONTRACT_BASELINE_DIR`, a missing directory or a missing `extracted.ok` marker fails the
  test, so the check cannot pass without comparing anything.

## R5. JSON Schema copy

- **Decision**: hand-committed file; a unit test derives the expected JSON Schema from the `.avsc` and compares parsed JSON
  (FR-002). Decimals are strings with a pattern that encodes precision and scale; `event_ts` is a `date-time` string.
- **Rejected**: JSON numbers (lose scale, `multipleOf` is unreliable); generating at build time (nothing to read in git).

## R6. Baskets and determinism

- **Decision**: per `(sale_date, store_id)`, rows sorted by `product_id`; each row's units split into chunks of 1 to 4;
  N = largest chunk count; each product's chunks go to distinct baskets chosen by a partial shuffle.
  RNG is `java.util.Random` (algorithm fixed by its specification) seeded from SHA-256 of `seed|sale_date|store_id`.
- **Rationale**: at most one line per product per basket (FR-009). Seeding per store-day means any date range yields the
  same events for a day, so partial replays dedupe.
- `basket_id` = `<store_id>-<yyyyMMdd>-<nnnn>`; `event_ts` = 09:00 UTC + basket index × (12 h / N).
- FR-010 reading: the key `(sale_date, store_id, product_id)` orders source rows into grouping.
- Publish order: date, store, basket, product. Changing the algorithm or seed changes `(basket_id, product_id)` content,
  so a topic should hold one seed. A golden-file test freezes the output.
- **Rejected**: an `event_id` field (the natural key suffices); one RNG across the range (output depends on the start date).

## R7. Configuration, secrets, logs

- `.env` at the repository root, read with `spring.config.import=optional:file:.env[.properties]`; `bootRun` runs from
  the root. Values must be plain `KEY=value` (no quotes).
- Logs: Spring Boot's built-in structured console format (`logstash`), no extra dependency. The serializer's config dump
  showed `basic.auth.user.info = [hidden]`; a test captures the startup log with fake secrets and asserts none appears.

## R8. Failure, rate, shutdown

- Preflight before reading data: `partitionsFor(topic)` and a registry lookup, so bad credentials fail fast.
- `max.block.ms` 10 s, `delivery.timeout.ms` 60 s; the first send error stops the run.
- Exit codes: 0 ok, 1 publish or broker failure, 2 configuration or credentials (as the repo's scripts do).
- Rate: small pacing limiter with an injectable clock; 0 or unset = unlimited.
- SIGTERM: Spring's shutdown hook is off; our hook stops the runner, which drains with `close(Duration)` (never
  `flush()`, which has no timeout), logs the last date and counts, and the hook ends with `Runtime.halt(exitCode)`, hard
  halting at 28 s. Verify with `java -jar` (a signal sent to Gradle does not reach the app reliably).

## R9. Local stack

- KRaft single broker plus registry, images 7.9.9, ports bound to `127.0.0.1`, host ports overridable
  (`KAFKA_PORT`, `SCHEMA_REGISTRY_PORT`; 8081 is often taken), a one-shot service creating the topic with 6 partitions.
  Registry compatibility `backward`. Internal listener `kafka:29092` for the console tools.

## R10. Confluent Cloud access

- Basic clusters have no RBAC for Kafka resources, so the adapter service account gets a `WRITE` ACL on the topic only
  (`DESCRIBE` is implied; idempotent writes need nothing more on current brokers).
- Registry: role `DeveloperRead` on subject `retail.sales.line.v1-value` only. Availability under Essentials is **not
  confirmed**; T001 checks it (cloud run deferred). Fallback: the narrowest read-only registry role, recorded in
  `gates.md` as a deviation from FR-016 and approved by the owner before granting; never registry write or admin. With no
  acceptable role, US3 stays unverified.
- Trial and payment: [billing FAQ](https://docs.confluent.io/cloud/current/billing/billing-faq.html),
  [free trial](https://docs.confluent.io/cloud/current/get-started/free-trial.html). Essentials includes 100 schemas
  ([packages](https://docs.confluent.io/cloud/current/stream-governance/packages.html)).

## R11. CI job

- New job `adapter`: checkout, `actions/setup-java` (Temurin 21), Gradle cache, extract baseline, `./gradlew
  :pos-adapter:test`. Pin actions by SHA like the other jobs. Making it a required check is a repository setting.
