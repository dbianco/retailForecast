# Review — specify — 2026-12-22

verdict: PASS

## Summary
The spec covers the F11 scope and acceptance criteria and justifies its deviations; the warnings are points to settle during planning, and its implementation detail comes from the F11 request itself.

## Findings
- category: leakage
  severity: warn
  detail: The spec names tools, files and commands, e.g. "`./gradlew :pos-adapter:bootRun`", "`docker-compose.kafka.yml`", "`contracts/events/retail.sales.line.v1.avsc`", "JDK", "Confluent Cloud", "`kafka-console-consumer`" (US1, US3, FR-001, FR-005, FR-011, FR-012, FR-017 to FR-019). Not blocking because F11 itself requires these, and the checklist records the three unchecked items as accepted.
- category: coherence
  severity: warn
  detail: FR-020 "CI MUST run only the adapter's JVM unit tests" reads as excluding both the existing Python and SQL checks in CI and the checks that FR-002, FR-004 and US2 scenarios 3-4 require of CI. F11 means that, for the adapter, only JVM unit tests run (no broker or registry). Plan should read it that way and say whether the schema checks are JVM unit tests.
- category: gaps
  severity: warn
  detail: US2 scenario 3 and FR-004 require CI to reject a breaking change "without needing a broker, a registry or credentials", but the spec does not say what the change is compared against (for example a committed baseline of the registered version, and who updates it). Plan must decide this.
- category: gaps
  severity: warn
  detail: US1 scenario 4 and the edge case "identifiers let a consumer recognise duplicates" rely on event identifiers, but FR-003 lists no event id. State the duplicate key (FR-009 implies `basket_id` + `product_id`) or add a field before the v1 contract is fixed.
- category: gaps
  severity: warn
  detail: FR-016 limits the cloud principal to writing its topic, but the spec does not say who creates the topic, registers the schema or sets `BACKWARD` on the project-owned registry (FR-004, FR-005), or whether the adapter registers schemas at run time. FR-016 also has no acceptance scenario or success criterion, although the checklist says all requirements have clear acceptance criteria.

## Checklist
- Coverage of F11 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: FAIL
- No open gaps for next stage: PASS
