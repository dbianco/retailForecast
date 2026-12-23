# Implement review — claude — 2026-12-23

verdict: PASS
round: 1

## Summary
Reviewed the uncommitted F14b work on feature/F13b-F14b-optional-extensions (20 modified and 34 new files outside specs/): the code matches the ticked tasks and contracts and I found no blocking defect, only the warnings below; pytest (1365 passed, 63 skipped), ruff, sqlfluff and `:pos-adapter:test` with the client module pass (CompatibilityTest skipped, no baseline given), and the Docker quickstart and workspace/cloud steps were not re-run by this review.

## Findings
- category: correctness
  severity: warn
  detail: `adapters/pos-adapter/src/main/java/com/retailforecast/pos/run/BackfillRunner.java:212-213` (T022, plan warning W4) calls `publisher.publish(line)` then `enrichment.publish(line)` with no stop check between them, and each send can block for `max.block.ms` = 10 s (`EventPublisher.java:448`, copied to the second producer). One thread does block on only one send at a time, but both can block one after the other: 10 + 10 + 15 s close = 35 s, over the 28 s the plan and `contracts/configuration.md` state is kept. It needs a narrow case (the line send blocks almost 10 s yet succeeds, then the enriched one blocks); checking the stop flag before `enrichment.publish`, or correcting the stated worst case, would settle it.
- category: security
  severity: warn
  detail: `apps/forecast_demo/demo_sources.py`, `connect`: the token comes from `WorkspaceClient(profile=settings.profile)` (issued for the profile's host) but is sent to `settings.host`, which `demo_settings` reads separately from `DATABRICKS_HOST`, including from the root `.env` (that value never reaches the SDK). If the two name different hosts, the profile's credential goes to the other host. Nothing checks that they match; using the profile's own `config.host`, or refusing a mismatch, would close it.
- category: test-coverage
  severity: warn
  detail: T027 "no second producer is created" and "no forecast preflight runs" are not really exercised. `BackfillJobTest.createsOneProducerWithTheSwitchOff` counts only the injected `producers` supplier, while the second producer is built with `new KafkaProducer<>` inside `BackfillJob.java`, so the count is 1 either way. `BackfillRunnerTest.createsNoSecondProducerAndAsksNothingWithTheSwitchOff` uses the constructor without enrichment and never wires `endpoint`, so its `endpoint.requests` assertion cannot fail. The behaviour is correct by inspection (`settings.enrichment() == null` branch, covered for the settings in `AdapterPropertiesTest`).
- category: test-coverage
  severity: warn
  detail: T014 "summary fields present", T021 and T027 "the summary has exactly the F11 fields": no test reads the logged `Run summary` line. The eight `forecast_*` / `not_enriched_*` keys in `BackfillRunner.log` and the "forecast token was rejected or has expired" message could be renamed or dropped with all tests passing; only the `RunSummary.enrichment()` record is asserted.
- category: drift
  severity: warn
  detail: `specs/020-forecast-client/quickstart.md:3-4` still says "Nothing here has been run yet", while `gates.md` "Local results" (T038) records runs of sections A, B and C.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
