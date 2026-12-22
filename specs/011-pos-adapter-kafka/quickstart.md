# Quickstart: validating F11

Prerequisites: Docker, a JDK 21 to 27. Configuration: [adapter-config](./contracts/adapter-config.md).

```bash
docker compose -f docker-compose.kafka.yml up -d --wait
./gradlew :pos-adapter:test
./gradlew :pos-adapter:bootRun
docker compose -f docker-compose.kafka.yml exec schema-registry kafka-avro-console-consumer \
  --bootstrap-server kafka:29092 --topic retail.sales.line.v1 --from-beginning --max-messages 5 \
  --property schema.registry.url=http://localhost:8081
./gradlew :pos-adapter:printEvents
```

| # | Check | Expected |
| --- | --- | --- |
| V1 | Run with no `.env` (US1.1) | exit 0; summary with published and skipped counts |
| V2 | Console consumer and `printEvents` (US1.2) | all seven fields; numbers readable in `printEvents` |
| V3 | Unit tests over all committed CSVs (US1.3, SC-002) | zero unit differences; skips 167 and 168, zero units 4,888 |
| V4 | Two runs, and a sub-range (US1.4, SC-003) | identical events for the same days |
| V5 | README recipe: register a required field without default, then an optional one (US2.1, US2.2) | rejected with a compatibility error; accepted |
| V6 | Break the avsc, or the JSON copy, or a decimal scale, and run the tests with the baseline (US2.3, US2.4) | each fails |
| V7 | Cloud, with the adapter key: run; then try to consume, delete the topic, write another topic (FR-016) | run succeeds; the three attempts are refused |
| V8 | Cloud with a wrong secret (US3.2) | exit 2, message names the problem, no secret in output |
| V9 | `java -jar` full range, send SIGTERM (FR-014) | exits within 30 s with status 0; topic count equals acknowledged count |
| V10 | `ADAPTER_RATE_EVENTS_PER_SEC=100` over one day | rate not above 100/s |
| V11 | Broker stopped | exit 1 within about a minute |
| V12 | Fresh clone, timed (SC-001, FR-018) | under 30 minutes; `gradle-wrapper.jar` present |

V7 and V8 depend on the T001 gate. Stop with `docker compose -f docker-compose.kafka.yml down -v`.
