# F11 gates

| Gate | What | Status |
| --- | --- | --- |
| T001 | Smoke test (10 records in order, breaking schema rejected); steps in [plan.md](./plan.md) | PASS on LOCAL Docker only |
| T001 cloud | The same five steps against Confluent Cloud | NOT RUN (deferred) |
| T001 extra | Subject-level `DeveloperRead` under Essentials; topic `WRITE` alone is enough to produce | NOT RUN (needs a cloud account) |

T001 smoke run against LOCAL Docker Kafka + Schema Registry only. Confluent Cloud trial requires a payment method and has
not been provisioned in this implement environment; deferred to the first F11 real-env dry-run after merge, same pattern
as F3 T030, F4 T026, F6 T021, F7 T001-T007, F8 T011/T013/T025, F9 T001-T009 and F10 T027; ticked by coordinator decision.

The local Docker Kafka and Schema Registry stack is the committed primary path (coordinator decision, 2026-12-22).

## T001 local record (2026-12-22)

Images `confluentinc/cp-kafka:7.9.9` and `cp-schema-registry:7.9.9`, plaintext, removed afterwards. Producer: a throwaway
Java program outside the repository, `kafka-clients` 3.9.2 and `kafka-avro-serializer` 7.9.9, `acks=all`, idempotence,
`avro.use.logical.type.converters=true` (no `SASL_SSL`: local).

1. `kafka-topics --create --topic retail.smoke --partitions 1`: created.
2. Producer: 10 records of `contracts/retail.sales.line.v1.avsc`, acknowledged at offsets 0 to 9.
3. `kafka-avro-console-consumer --from-beginning --max-messages 10`: 10 records, `qty` 1 to 10 in order. Decimals print as
   escaped bytes (`"unit_price":"\u0003Ã"`).
4. `PUT /config/retail.smoke-value` `BACKWARD`, then `POST .../versions` adding required field `channel`: HTTP 409,
   `READER_FIELD_MISSING_DEFAULT_VALUE`.

Verdict: pass for the local stack. It does not show that the cloud connection, roles or ACLs work.

Planning checks on a local throwaway stack are in [research.md](./research.md).

## Implementation results (2026-12-22, local stack, JDK 27.0.1, Docker 29.6.1, ports 19092 and 18081 because 8081 is busy)

| Check | Result |
| --- | --- |
| Unit tests `./gradlew :pos-adapter:test` | PASS (the base-branch comparison is skipped without `CONTRACT_BASELINE_DIR`) |
| V1 run with no `.env` | PASS: exit 0, 32,071 events, 3 rows without store, 2 negative, 39 zero-unit |
| V2 console consumer and `printEvents` | PASS: seven fields; decimals escaped in the console consumer, numbers in `printEvents` |
| V3 reconciliation over all CSVs (unit test) | PASS: zero differences; 167 and 168 skipped, 4,888 zero-unit |
| V4 sub-range replay of 2026-11-26 | PASS: identical events in the same order per partition |
| V5 registry recipe from the adapter README | PASS: required field HTTP 409; optional field HTTP 200, version 2 |
| V6 required field, decimal scale, JSON copy broken (with baseline) | PASS: each fails the tests |
| V7 cloud publish and refused operations | NOT RUN |
| V8 cloud wrong secret | NOT RUN |
| V9 `java -jar`, full range at 2,000/s, SIGTERM after 12 s | PASS: exit 0 in under 0.1 s; topic grew 16,757 = acknowledged |
| V9 broker stopped 2 s before SIGTERM | PASS: exit 1 after 15.1 s, summary logged, 4,580 events failed |
| V10 one day at 100/s | PASS: 4,112 events in 48.7 s (84/s) |
| V11 broker stopped | PASS: exit 1 after 34.9 s |
| V12 fresh clone (SC-001, FR-018) | NOT RUN (needs a commit). Stand-in below |
| CI job `adapter` on a pull request | NOT RUN. Its baseline script ran locally: bad and empty SHA fail (128); `HEAD` gives only `extracted.ok` and the tests pass with `CI=true`; `CI=true` without a baseline fails |
| `ruff check .`, `sqlfluff lint src` | PASS |
| `pytest --cov --cov-fail-under=80` (Python 3.11, throwaway postgres:17) | PASS: 606 passed, 10 skipped, 96% |
| No change under `src/` or `data/` | PASS |
| Secrets | PASS: no `.env`; `.env.example` has no values; pattern search of the new and changed files found none |

**V12 stand-in, not a fresh clone**: the files git would commit, copied to an empty directory, with an empty
`GRADLE_USER_HOME` and `--no-daemon`; images already pulled. Compose up plus first `bootRun` took 60 s (32,071 events),
tests passed, `gradle-wrapper.jar` present and `gradlew` executable. It does not show the first image pull or a real clone.

**Found by V9 and fixed**: Spring Boot's separate logging shutdown hook stopped Logback on SIGTERM and the run summary
was lost. `logging.register-shutdown-hook: false`; `ExitStatusTest` now sends a real SIGTERM.

## User Story 3: UNVERIFIED (T028 to T032)

Exercised locally (`CloudModeTest`): mode selection, missing values named without secrets, `https` registry required,
the SASL/TLS and basic-auth producer settings, auto-registration off, no secret in the logs of a producer start and of a
failed run against an unresolvable host. Not exercised: any connection with SASL or registry authentication, the
preflight lookup of a registered schema, exit 2 on rejected credentials from a real server (only with simulated
exceptions), ACLs, the `DeveloperRead` role, the idempotent-write permission and every `confluent` command in the README.

## Deviations from tasks.md

- `application.yml` maps each variable as `${NAME:}`; the defaults are in `AdapterProperties`, so an empty value in a
  copied `.env.example` also means "not set".
- On JDK 27 Guava (from the Avro serializer) prints `sun.misc.Unsafe` warnings to stderr that are not JSON log lines.
