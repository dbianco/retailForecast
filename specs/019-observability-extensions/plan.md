# Implementation Plan: Observability Extensions

**Branch**: `feature/F13b-F14b-optional-extensions` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows the F13 and F17 plans, with no
constitution check.

## Summary

`OBSERVABILITY_EXT` adds one of two override files to the F13 compose project. `local`: Alloy, Loki and Tempo, with a
second Grafana dashboard. `datadog`: a Datadog Agent and a lag publisher, a committed dashboard and monitor, and an
apply script, plus an offline drill of the Agent against a local stand-in. The adapter writes a masked log file and two
of its own spans, which the chosen Java agent exports. A separate workspace job reports job state and lag. Acceptance is
the local path; every Datadog, workspace and cloud step is NOT RUN ([gates.md](./gates.md)). Decisions:
[research.md](./research.md).

## Technical Context

**Language/Version**: Java 21 (adapter), Python 3.11+ (selection, publisher, apply, export), YAML/JSON

**Primary Dependencies**: `opentelemetry-api` (Spring Boot BOM); OpenTelemetry Java agent 2.34.0 and `dd-java-agent`
1.70.0, downloaded only when selected; images Loki 3.7.11, Tempo 3.1.2, Alloy v1.23.0, Datadog Agent 7.87.0. Python
code uses the standard library plus what the lag exporter image already has.

**Storage**: named volumes for Loki, Tempo, Alloy positions and the extension's Grafana; one log file under `tmp/`; no
table

**Testing**: pytest with stand-ins (no network), JUnit with the OpenTelemetry in-memory SDK
(`testImplementation`), the [quickstart](./quickstart.md) by hand

**Target Platform**: developer laptop with Docker Desktop (Linux overrides as in F13, not tested)

**Project Type**: opt-in additions to the local observability stack

**Performance Goals**: a record searchable within 15 s; hosted alert within 6 minutes of the consumer stop

**Constraints**: `none` behaves as before; events, exit codes and the 28 s shutdown limit unchanged; ports on
`127.0.0.1`; no secret in files, telemetry or output; nothing leaves the machine outside `datadog`

**Scale/Scope**: one laptop; at most 500 traced publishes per run

No unknown is left open for planning. What only a run can show is a gate.

## Rules checked (CLAUDE.md)

| Rule | Result |
| --- | --- |
| Code, comments, logs and test names in English | pass |
| Row filters and object-by-object grants for new tables | not applicable: no table or view |
| Shutdown only through `ShutdownCoordinator` | pass: coordinator unchanged, no new hook; `finished` is called before the bounded wait (research R7) |
| F12 lag function reused, not copied | pass |
| Lineage drift test: new files naming a traced object must be classified | task: `metrics_export_lib.py` |
| Logic testable without a workspace or account | pass |
| Free Edition limits | open: gates W1, W2 |

## Project Structure

```text
specs/019-observability-extensions/   spec.md plan.md research.md data-model.md quickstart.md gates.md contracts/

observability/local/
  ext.py                                          new: validate the selection, start and stop
  compose.ext-local.yml  compose.ext-datadog.yml  new (compose.yml unchanged)
  alloy/config.alloy  loki/loki.yaml  tempo/tempo.yaml                      new
  grafana/provisioning-ext/{datasources,dashboards}/  dashboards-ext/retail-signals.json   new
  .env.example  README.md                         changed
observability/datadog/                            new: publisher.py apply.py retail-full.json monitor.json
                                                  agent/logs.yaml  drill/{compose.drill.yml,stand_in.py,samples}
adapters/pos-adapter/                             changed: build.gradle, PublishTracer (new), EventPublisher,
                                                  LogRedaction (new), PosAdapterApplication and RunEnding (new; drain), README
scripts/run_adapter_local.sh                      changed: resolve and check the selection and ports
src/metrics_export_lib.py  src/11_metrics_export.py  src/datadog_site.py    new
databricks.yml                                    changed: job retail_metrics_export, paused
Makefile  .env.example  README.md  CLAUDE.md  docs/plan.md                  changed
tests/observability/                              new tests
```

## Design

1. **Selection** (FR-001 to FR-003): [contracts/selection.md](./contracts/selection.md); research R4.
2. **Signals** (FR-004 to FR-008, FR-016): [contracts/telemetry.md](./contracts/telemetry.md); research R1 to R3, R7,
   R11.
3. **Hosted** (FR-009 to FR-013): [contracts/hosted.md](./contracts/hosted.md); research R5, R8, R9.
4. **Export** (FR-014, FR-015): [contracts/hosted.md](./contracts/hosted.md); research R10.
5. **Security** (FR-017, FR-018): research R6, R9.
6. **Tests** (FR-019): selection (values, unknown value, missing key, nothing hosted outside `datadog`); compose
   definitions (loopback ports, base file unchanged, no observer or Confluent variable in the hosted override; the
   local override still loads `retail-core.json`); Agent definitions (log path against the adapter's log file, scrape
   port, path, interval and counter names against `MetricsServer`); a stopped run that finishes late keeps its exit
   code; wrapper reads the ports; `DD_SITE` refused by each of its four users;
   redaction with substitute secrets in a library
   record and a stack trace; spans (two per traced publish, the bound, no
   free-text attribute, same records and counts with and without tracing, no headers); publisher and export with a fake
   sender (unknown value not sent, error text without keys); apply with a fake API (create, update, two matches, HTTP
   error, bad site); dashboard files parse.
7. **Agent path offline** (FR-019): [contracts/hosted.md](./contracts/hosted.md), "Offline drill"; research R13. The
   real Agent image with the committed configuration, on a Docker network with no route out.

## Where the plan entry does not hold

| Entry | Now | Reason |
| --- | --- | --- |
| Promtail sidecar | Alloy tailing the log file | end of life (R1) |
| Agents instrument the adapter | agents export the adapter's own spans | FR-016, FR-017 (R2) |
| `dd-java-agent.jar` alone ships everything | **departure 1**, accepted by the run's owner: a Datadog Agent too | documented trace route; counters; masking (R5) |
| Lag posted only by the workspace task | **departure 2**, accepted by the run's owner: a laptop publisher too | the local demo must drive the monitor (R8) |
| Loki and Tempo added to `compose.yml` | override `compose.ext-local.yml`; `compose.yml` unchanged | `none` stays as before; services chosen by the setting (R4) |
| Panels in `observability/local/dashboards/` | second file in `dashboards-ext/` | no failing view in `none` (R4) |
| Only `DD_API_KEY` | also `DD_APP_KEY`, `DD_SITE` for apply | Datadog API (R9) |
| `make datadog-apply` with plain `curl` | a Python script | idempotence, tests (R9) |
| `src/09_metrics_export.py` as a task after the F12 job | `src/11_…`, its own paused job | number taken; F12 is not such a job; FR-015 (R10) |
| "Shared scrubber with F2's logger" | same rule, separate code | Java and Python (R6) |
| Pushgateway (summary table, F13 "Why") | dropped | not in the F13b scope (R12) |

## Spec review warnings (specify-review.md)

| Warning | Settled as | Recorded in |
| --- | --- | --- |
| 1. Direct log submission is documented | weighed and rejected | R5 |
| 2. SC-006 says 7 minutes | 6 minutes; demo unchanged | R9; SC-006 and its note amended |
| 3. What the hosted dashboard shows | rate, offset age, records waiting, logs, traces | R9; FR-011 amended |
| 4. Masking does not cover all records or traces | encoder-level masking; spans carry no free text | R2, R6 |
| 5. Observer credentials | none on the hosted path | R8 |
| 6. Pushgateway | dropped | R12 |
| 7. Does hosted start the F13 core | yes | R4 |
| 8. Tool names in the spec | accepted | none |
| 9. Departure check | no change | none |

The spec is amended: SC-006, FR-011, the sentence on direct log submission and a list of the two accepted departures.

## Task order and risks

1. T001 smoke slice: redaction hook on a library record (L1), one span through the OpenTelemetry agent into Tempo (L2),
   and the two spans through `dd-java-agent` with its integrations off, written to its log (L8, no account). If one
   fails, apply the fallback in research before going on.
2. Selection and compose overrides; log path (US1); tracer, sampling bound, drain (US2); dashboard.
3. Publisher, Agent config and drill (L9), dashboard, monitor, apply (US3, US4), all offline; export (US5).
4. Documentation, `docs/plan.md` F13b amendment, lineage classification, timed walk-through (L10), gates.

Risks:

- Datadog behaviour (bridge, monitor option, counter collection, the Agent settings of the drill) is not yet run.
- The heatmap over Tempo 3 may not render in Grafana 12.1.1 (fallback in R3).
- Spans still queued when a stop is requested may be lost; the adapter warns. At a forced halt there is no message (R7).
- The hosted path sends the laptop's container metrics and the adapter's log lines, including local paths, to Datadog.
- A paid account is needed for the hosted path and it may cost money while the Agent runs; `make f13b-down` stops it.
