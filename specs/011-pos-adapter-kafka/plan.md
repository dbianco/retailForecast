# Implementation Plan: Canonical Sales Event Contract and Point-of-Sale Adapter

**Branch**: `feature/F11-pos-adapter-kafka` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Note**: Template from the installed specify CLI (1.5.1); `.specify/` has no scripts, so nothing was initialised.

## Summary

A Spring Boot command-line adapter reads the committed `data/sales/*.csv`, splits each daily row into synthetic basket
lines and publishes them as Avro events to `retail.sales.line.v1`, on a local Docker broker and registry or on Confluent
Cloud. The contract lives in `contracts/events/`, and JVM unit tests guard it against the base branch without any broker.
`discount_pct` is `decimal(5,4)` with 0 when there is no promotion (coordinator decision, 2026-12-22).
Decisions and evidence: [research.md](./research.md).

## Technical Context

**Language/Version**: Java, `options.release = 21`, any JDK 21 to 27; Gradle wrapper 9.9.4

**Primary Dependencies**: Spring Boot 3.5.16 (starter only, no web), kafka-clients 3.9.2 (Boot BOM),
`io.confluent:kafka-avro-serializer` 7.9.9 (brings Avro); images `cp-kafka` and `cp-schema-registry` 7.9.9

**Storage**: none; reads `data/sales/*.csv` (335,520 rows), writes to Kafka

**Testing**: JUnit 5 through `./gradlew :pos-adapter:test`; broker and registry by the manual recipe in [quickstart.md](./quickstart.md)

**Target Platform**: developer laptop (macOS/Linux with Docker); CI `ubuntu-latest`

**Project Type**: command-line service (one Gradle subproject at `adapters/pos-adapter/`)

**Performance Goals**: first event under 2 minutes on later runs; default range about 25k events; full history about 2.5M events

**Constraints**: no secrets in logs or repository; shutdown within 30 s; memory bounded to one month of rows;
no change to Databricks code or `data/`

**Scale/Scope**: 12 stores, 40 products, 699 days, 6.3M units

## Constitution Check

No `.specify/memory/constitution.md` exists, so the gates come from `CLAUDE.md` and `docs/plan.md`.

| Gate | Before research | After design |
| --- | --- | --- |
| Code, comments, logs and test names in English | pass | pass |
| `data/` and its injected bad rows untouched | pass | pass |
| No change to existing Databricks code (FR-021) | pass | pass |
| Branch `feature/F11-...` | pass | pass |
| Track B: entitlement smoke test is T001, with a fallback | required | pass (below) |
| Track B: committed local-runnable demo | required | pass (compose plus console recipe) |
| Free Edition check | required | pass with a finding (below) |

## Free Edition check

F11 runs outside Databricks and uses no workspace feature. Its external dependency is Confluent Cloud, and that is **not
unconditionally free**: per Confluent's billing FAQ a payment method is required to create any resource, and the trial
($400) ends after 30 days, after which the organization is suspended unless a payment method is on file. `docs/plan.md`
and FR-005 say "free tier"; "first eCKU free" could not be confirmed. Consequence: the local stack is the path every
engineer can follow, and the cloud path needs an account that accepts possible charges.

## T001: Confluent Cloud smoke test (first task, before any code)

`tasks.md` MUST start with it. No repository code: a throwaway Java program publishes with the adapter's client
libraries, serializer and producer settings, and the console consumer of `cp-schema-registry:7.9.9` reads the records.

1. Create topic `retail.smoke` with **one partition** (so order is well defined) and admin keys for Kafka and the registry.
2. Produce 10 Avro records with the throwaway Java producer, using the v1 schema in `contracts/`.
3. Consume them with `kafka-console-consumer` (registry-aware variant `kafka-avro-console-consumer`).
4. Set subject `retail.smoke-value` to `BACKWARD`; submit a schema adding a required field without default.
5. **Pass**: 10 records consumed in order AND the registry rejects the change with an explicit compatibility error.
6. Also record (not part of the pass rule): whether a service account can be given `DeveloperRead` on one subject under
   the Essentials package, and whether topic `WRITE` alone lets it produce (FR-016). Delete the topic and subject.

Record the result in [gates.md](./gates.md). **If it fails or no account is available**: the local stack becomes the
committed primary path, the same five steps run against it, and User Story 3 (P3) is marked unverified.

## Plan review decisions

- Publish order (FR-010): the key `(sale_date, store_id, product_id)` orders source rows into basket grouping; events are
  then published by date, store, basket, product.
- Console consumer: decimals show as escaped bytes. Acceptance uses the registry-aware consumer; `printEvents` shows
  numbers. Both are documented as local commands.
- Smoke test: uses the adapter's Java libraries and producer settings, not `kafka-avro-console-producer`.

## Review warnings (specify-review.md)

| Warning | Resolution |
| --- | --- |
| 1. Tools and files named in the spec | Accepted; F11 requires them. Versions and design choices live here, spec unchanged. |
| 2. FR-020 reads as excluding other CI checks | Read as: for the adapter, CI runs only JVM unit tests. Existing jobs stay. The schema checks (FR-002, FR-004) **are** JVM unit tests. |
| 3. Nothing to compare a change against | The base branch copy of the contract (PR base SHA, or the previous head on a push). See research R4. |
| 4. No event identifier | No new field. Duplicate key is `(basket_id, product_id)`, unique by FR-009 and stated in the schema `doc`. Keep one seed per topic. See R6. |
| 5. Who creates topic, schema, compatibility | An administrator, by the committed recipe [cloud-provisioning](./contracts/cloud-provisioning.md); local: compose creates the topic and the adapter registers the schema. In the cloud the adapter never registers. FR-016 is verified by quickstart V7. |

## Project Structure

### Documentation (this feature)

```text
specs/011-pos-adapter-kafka/
├── plan.md  research.md  data-model.md  quickstart.md  gates.md
├── contracts/    # event schema draft, adapter configuration, cloud provisioning
└── tasks.md      # next step (/speckit-tasks)
```

### Source Code (repository root)

```text
settings.gradle  gradlew  gradlew.bat  gradle/wrapper/      # root, so ./gradlew :pos-adapter:bootRun works
docker-compose.kafka.yml                                    # broker, registry, one-shot topic creation
.env.example                                                # names only
contracts/events/
├── retail.sales.line.v1.avsc
└── retail.sales.line.v1.schema.json
adapters/pos-adapter/
├── build.gradle  README.md
└── src/
    ├── main/java/com/retailforecast/pos/
    │   ├── PosAdapterApplication, AdapterProperties (validation, local or cloud mode)
    │   ├── source/    SalesCsvReader (month by month, skip counting)
    │   ├── basket/    BasketBuilder (pure, deterministic)
    │   ├── publish/   EventPublisher, RateLimiter
    │   ├── run/       BackfillRunner (lifecycle, shutdown, summary, exit code)
    │   └── tools/     PrintEvents (readable local consumer)
    ├── main/resources/application.yml
    └── test/java/com/retailforecast/pos/...
```

Modified: `.gitignore` (`!gradle/wrapper/gradle-wrapper.jar`, `.env`, `build/`, `.gradle/`), `.github/workflows/ci.yml`
(new job `adapter`), root `README.md` ("Running the stack locally"), `CONTRIBUTING.md` (new check), `CLAUDE.md`.

**Structure Decision**: Gradle root at the repository root with one subproject mapped to `adapters/pos-adapter`; later
adapters and `forecast-client` (F14b) join the same build.

## Implementation order (for tasks.md)

T001 smoke test; then build skeleton and `.gitignore` (first proof that the wrapper is committed); contract files and
their tests; CSV reader; basket builder; publisher and runner; compose and local run; cloud mode and provisioning;
CI job; documentation. Each story is testable on its own, in priority order.

## Risks

- Spring Boot 3.5 left open-source support on 2026-06-30, and it documents Java up to 25 and Gradle 7/8. `docs/plan.md`
  says 3.x, so the plan keeps it; a spike built, tested and ran on JDK 27 with Gradle 9.9.4. Moving to 4.x is a later call.
- Decimal fields are unreadable in the console consumer (research R3). Mitigated by `PrintEvents`.
- The registry accepts decimal scale or precision changes as compatible (R4). Guarded by a unit test only, so a change
  registered by hand is not stopped by the registry.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Extra consumer tool `PrintEvents` | US1 scenario 2 asks for readable fields | The console consumer prints decimals as raw bytes |
