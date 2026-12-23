# Review — specify — 2026-12-23

verdict: PASS
round: 1

## Summary
The spec covers both F13b sub-paths, the selection setting and every acceptance criterion, and its departures from the plan entry hold against the code and are mostly recorded, with warnings on one inaccurate Datadog claim, a loose alert success criterion and a few small omissions.

## Findings
- category: coherence
  severity: warn
  detail: Assumptions, "One agent is not enough for the hosted path", says "no documentation was found for direct log submission outside test tooling". This is wrong. The Java tracer configuration page that the same bullet cites lists DD_AGENTLESS_LOG_SUBMISSION_ENABLED, "Enables direct log submission to Datadog without routing logs through the Datadog Agent" (checked 2026-12-23, also in dd-trace-java metadata/supported-configurations.json). The default assumption (run a Datadog Agent) can still stand because of traces and runtime metrics, but correct the sentence so that planning weighs the direct log route, including its effect on FR-017.
- category: coherence
  severity: warn
  detail: SC-006 says the hosted alert "fires within 7 minutes of the consumer being stopped", but the F13b entry requires it to fire "on the same 6-minute consumer-stop stimulus", as US4 scenario 1 says. observability/local/alert_demo.py restarts the consumer after those 6 minutes, so an alert due in minute 7 may never fire. The note "SC-006 allows one more minute" should not loosen the entry; use 6 minutes, or state that the hosted run keeps the consumer stopped longer and record that as a departure.
- category: coherence
  severity: warn
  detail: US3 says the engineer sees "metrics, structured logs and traces there, on a committed dashboard", but FR-011 limits the dashboard to "F13's two main signals and its rule". State whether the committed dashboard (retail-full.json in the entry) shows logs and traces or only publish rate and offset age.
- category: coherence
  severity: warn
  detail: Assumptions, "Shared scrubber", says the adapter "already masks its own four secrets". In the code, Settings.redact is applied only to the two error messages in BackfillRunner.java (lines 127 and 147); PosAdapterApplication logs a startup exception message unmasked, and library log lines are not masked. In local mode the adapter holds none of the four secrets. FR-017 is still the right requirement, but planning must not treat existing masking as covering all log records or traces, and US1 scenario 3 can only be shown with a substitute credential in a test.
- category: coverage
  severity: warn
  detail: The entry's security note says the Datadog path does not need "Vector, Pushgateway or the F13 sidecar exporter credentials". The spec keeps the no-local-bridge rule (FR-009) but not the credential limit. FR-010 adds a local lag publisher, so say that the hosted path needs no observer principal (sidecar) credentials.
- category: coverage
  severity: warn
  detail: docs/plan.md names Pushgateway for F13b in the summary table (line 46) and in F13's "Why", while the F13b entry's Scope lists no Pushgateway work. The spec never mentions it. Record that it is dropped (the adapter already lingers for scraping) or bring it in.
- category: gaps
  severity: warn
  detail: US4 runs the "F13 consumer-stop demo with the hosted extension on". alert_demo.py watches only the local Prometheus and mock receiver, so the F13 core must be running in hosted mode. The spec does not say whether 'hosted' starts the F13 core as well. Planning should settle it (FR-002, FR-003 and FR-009 allow either reading).
- category: leakage
  severity: warn
  detail: The body is tech-agnostic, but "Where the plan entry does not match the current code or tools" names tools, settings, classes of technology and file paths (Grafana Alloy, Datadog Agent, DD_API_KEY, src/11_metrics_export.py, retail-core.json). The run notes require recording the mismatches and the section defers choices to planning, so it is accepted. The file number and dashboard file layout are design choices that belong in the plan.
- category: coherence
  severity: warn
  detail: Departure check, no change needed. Justified and recorded: Promtail replaced (Grafana documents it as end of life since 2026-03-02, confirmed); Agent needed for hosted traces and metrics; FR-010 lag samples on the local path (the entry posts lag only from the workspace task); application key besides DD_API_KEY; src/09_* and src/10_* taken (confirmed); F12 is a continuous pipeline in stream/, not a job the daily job runs (confirmed in stream/databricks.yml and databricks.yml); Free Edition outbound limits (confirmed); shutdown through Runtime.halt on every exit (confirmed in ShutdownCoordinator.java); metrics served by a JDK HttpServer, no actuator (confirmed); three views in a separate dashboard file; "one scrape cycle" for logs read as 15 seconds (Prometheus scrapes every 5 s, but logs are not scraped). The entry's "verified in the Datadog UI as part of T001" is covered by NOT RUN (FR-021), as no account is available.

## Checklist
- Coverage of F13b entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
