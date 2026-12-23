# Review — plan — 2026-12-23

verdict: ISSUES
round: 1

## Summary
The plan covers both F13b sub-paths and checks out against most of the current code, but its drain design can change an exit code it claims is unchanged, and the accepted requirement to test the Datadog Agent path offline with a stand-in is not planned.

## Findings
- category: coherence
  severity: blocking
  detail: research.md R7 (plan.md Design 2) says `main` waits TELEMETRY_DRAIN_SECONDS (3, up to 5) after the job and before `ShutdownCoordinator.finished`, and that "if the run used the limit, the coordinator halts as before, so the limit and exit code do not change". This is false. ShutdownCoordinator.onShutdown takes the run's exit code only if `finished` is called within 28 s of the signal, otherwise it halts with 1. A run that stops cleanly 26 s after SIGTERM exits 0 today; with a 3 s drain it exits 1. This contradicts FR-016, SC-004 and the plan's own constraint "exit codes and the 28 s shutdown limit unchanged". Change the design (for example, no drain or only the remaining time once a stop was requested, or hand the coordinator the exit code before draining while still delaying the halt within the limit) and add a test for a late-finishing stopped run.
- category: coverage
  severity: blocking
  detail: The accepted coordinator decision says the hosted path's Datadog Agent and publisher "are tested offline with a stand-in". plan.md Design 6 plans stand-ins for the publisher, export and apply only. The Agent gets at most the "compose definitions" check, and agent/logs.yaml and agent/openmetrics.yaml are exercised by nothing. Plan an offline test of the Agent path and say what it can show without sending anything to Datadog (for example the Agent pointed at a local stand-in intake, or, at minimum, tests of both check configs and of the service definition against the adapter's log path, port and metric names).
- category: gaps
  severity: warn
  detail: gates.md D2 ("dd-java-agent exports the two spans with integrations off") is marked "NOT RUN (no account)", and research.md R2 rests on it. It needs no account and sends nothing to Datadog, since the tracer can write to a local stand-in on 8126 (or to its log writer). It is also the main technical doubt, because DD_INTEGRATIONS_ENABLED=false may switch off the OpenTelemetry API bridge too. Move it to the local gates and into the T001 smoke slice beside L2, with a fallback.
- category: gaps
  severity: warn
  detail: The hosted services' inputs are incomplete. contracts/hosted.md gives dd-publisher only "DD_API_KEY, DD_SITE, broker port, stream folder", but collect_lag also reads KAFKA_TOPIC_SALES (compose.yml passes it to lag-exporter, with STREAM_DIR_HOST), so a renamed topic would be measured wrongly. The Agent's OpenMetrics check needs ADAPTER_METRICS_PORT, and a static agent/openmetrics.yaml does not say how it gets it (compose.yml had to generate Prometheus's target for this reason). Also say that run_adapter_local.sh or bootRun reads TEMPO_OTLP_PORT and DD_APM_PORT from observability/local/.env, not only the selection, or a changed port moves the service but not the adapter.
- category: coherence
  severity: warn
  detail: research.md R9 checks DD_SITE against the documented sites "so a typo cannot send keys elsewhere", but only for apply. contracts/hosted.md passes DD_SITE to the Agent and the publisher unchecked while saying "Images and sites are fixed", and the export takes a `dd_site` parameter. Validate the site in ext.py, the publisher and the export as well.
- category: gaps
  severity: warn
  detail: research.md R4 gives the local override "its own provisioning folder, dashboard folder and data volume", with only the Prometheus data source repeated. It does not say that the F13 dashboard retail-core.json is still loaded in local mode. compose.yml sets it as the Grafana home dashboard and provisioning/dashboards/retail.yml loads /etc/grafana/dashboards. US1 needs the logs "next to the metrics they already know". State the mounts and add a test.
- category: coverage
  severity: warn
  detail: The F13b entry says Loki and Tempo are "added to observability/local/compose.yml" and the panels go in observability/local/dashboards/. The plan uses compose.ext-local.yml with compose.yml unchanged, and dashboards-ext/. Both look justified (research R4), but neither is in the table "Where the plan entry does not hold".
- category: gaps
  severity: warn
  detail: A one-day run is short for the hosted rate. make f13-backfill lingers 15 s, which equals the OpenMetrics check's default interval, and the first counter sample is only a baseline, so the publish rate panel may stay empty (US3 scenario 1). R5 leaves this to D1. Set the check's collection interval (5 s, as Prometheus uses) and decide now how the first sample is handled. Note that a run without the make target has no linger.
- category: coherence
  severity: warn
  detail: plan.md changes what spec.md still says (SC-006 "7 minutes", FR-011 "F13's two main signals", the sentence that no direct log submission is documented) and leaves the edits to a task. Until that task runs, spec and plan disagree, so tasks.md must include it early and test against 6 minutes. SC-001 (logs and a trace within 15 minutes of starting the documentation) also has no gate or quickstart step.

## Checklist
- Coverage of F13b entry: FAIL
- Coherence with prior artifacts: FAIL
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
