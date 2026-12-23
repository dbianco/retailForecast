# Feature Specification: Observability Extensions (optional logs, traces and a hosted monitoring view)

**Feature Branch**: `feature/F13b-F14b-optional-extensions`

**Created**: 2026-12-23

**Status**: Completed (2026-12-23), workspace gates pending

**Input**: User description: "F13b. Observability extensions (optional)" (full text: `docs/plan.md`, section F13b).

## User Scenarios & Testing *(mandatory)*

The user is an engineer in the role of on-call engineer who has finished the observability core (F13). The feature is opt-in: one setting selects no extension (default), the **local** extension or the **hosted** extension. The two extensions do not depend on each other.

### User Story 1 - Read the adapter's logs on a laptop (Priority: P1)

The engineer selects the local extension, runs a short backfill and reads the adapter's log records on the local dashboards, next to the metrics they already know.

**Why this priority**: Logs are the first thing an on-call engineer opens after an alert, and this path needs no account.

**Independent Test**: With the local broker running and no account or workspace configured, turn the local extension on, run a short backfill and search the log view.

**Acceptance Scenarios**:

1. **Given** the local extension is on, **When** a short backfill runs, **Then** its log records, including the end-of-run summary, are visible in the log view within 15 seconds of being written.
2. **Given** the run has finished and the adapter has exited, **When** the engineer looks at the log view, **Then** the whole run is still there, up to its last record.
3. **Given** a run fails with a message that would contain a credential, **When** the engineer reads it in the log view, **Then** the credential is masked.
4. **Given** no extension is selected, **When** the observability stack starts, **Then** it is exactly the F13 core: the same services, the same dashboard and no empty or failing view.

---

### User Story 2 - Follow a publish in a trace (Priority: P2)

With the local extension on, the engineer opens one trace of a backfill, sees the publish to the event stream and how long it took, and sees how publish durations are distributed.

**Why this priority**: It adds the third signal, but logs and the F13 metrics already answer most on-call questions.

**Independent Test**: Run a short backfill, open the trace views and select one trace.

**Acceptance Scenarios**:

1. **Given** the local extension is on, **When** a short backfill runs, **Then** at least one trace shows a publish-to-event-stream operation with its duration in a waterfall view.
2. **Given** several traces exist, **When** the engineer opens the distribution view, **Then** it shows how their durations are spread.
3. **Given** the trace store is not running, **When** a backfill runs, **Then** it publishes the same events and ends with the same exit code.

---

### User Story 3 - See the adapter in the hosted monitoring service (Priority: P2)

An engineer with a paid account of the hosted monitoring service selects the hosted extension and sees the adapter's metrics, structured logs and traces there, on a committed dashboard.

**Why this priority**: It matches how production is monitored, but only engineers with an account can use it.

**Independent Test**: With an account and its credentials, turn the hosted extension on, run a backfill and open the service.

**Acceptance Scenarios**:

1. **Given** the hosted extension is on with a valid credential, **When** a backfill runs, **Then** metrics, logs and traces of that run appear in the service (NOT RUN without an account).
2. **Given** the credential is missing, **When** the engineer turns the hosted extension on, **Then** it fails at once with a message naming the missing setting, and nothing is sent.
3. **Given** the local extension or none is selected, **When** anything in this feature runs, **Then** nothing is sent outside the machine, even if hosted credentials are present.
4. **Given** the committed dashboard and alert definitions, **When** the engineer applies them twice, **Then** the service holds one dashboard and one alert, updated in place (NOT RUN without an account).

---

### User Story 4 - Be told by the hosted service that the consumer stopped (Priority: P3)

The engineer runs the F13 consumer-stop demo with the hosted extension on, and the hosted copy of the stream lag alert fires and later resolves.

**Why this priority**: The local alert already covers the learning goal; this mirrors it.

**Independent Test**: Run the F13 alert demo with the hosted extension on and watch the alert's state in the service.

**Acceptance Scenarios**:

1. **Given** a healthy stream and the hosted extension on, **When** the consumer is stopped for 6 minutes with unread events, **Then** the hosted alert `retail_stream_lag_exceeds_5m` fires (NOT RUN without an account).
2. **Given** the hosted alert has fired, **When** the consumer is restarted and catches up, **Then** it resolves (NOT RUN without an account).
3. **Given** offset age cannot be measured, **When** the hosted alert is evaluated, **Then** it treats the value as unknown, never as zero.

---

### User Story 5 - See the workspace jobs in the hosted service (Priority: P3)

With a workspace and an account, a scheduled export reports job state and streaming lag from the workspace to the hosted service.

**Why this priority**: It needs both a workspace and an account, so it cannot be run today.

**Independent Test**: Run the export once and look for its values in the service; without either, check its behaviour with substitutes in automated tests.

**Acceptance Scenarios**:

1. **Given** the export is configured, **When** it runs, **Then** at least one value per run appears under the retail jobs namespace (NOT RUN without a workspace and an account).
2. **Given** the export is not configured, **When** the daily demo job runs, **Then** it succeeds as before and nothing is sent.

---

### Edge Cases

- A backfill is short and the adapter ends at once: logs and traces still in memory are delivered, or the loss is reported; the exit code and shutdown time limit do not change.
- A store or service that receives telemetry is down, slow or refuses the credential: publishing is unaffected and the problem is visible in one message, not one per record.
- A large backfill produces very many publish operations: the number of traces sent is bounded, so neither the laptop nor the paid account is flooded.
- The extension setting has an unknown value: it is refused with the three valid values.
- The setting is changed from one extension to another, or back to none: the earlier extension's services stop and nothing of it keeps sending.
- The adapter is started without going through the documented command: it runs without telemetry rather than failing.
- A required download for instrumentation is missing or does not match its expected checksum: the run stops with a clear message before publishing.
- A port of the new local services is busy: it can be changed by configuration.
- The workspace cannot reach the hosted service: the export fails on its own and no other job task depends on it.
- The publisher of hosted lag stops: the hosted alert does not keep showing an old value as current.

## Requirements *(mandatory)*

### Functional Requirements

**Selection**

- **FR-001**: One setting MUST select `none` (default), `local` or `hosted`. Any other value MUST be refused.
- **FR-002**: With `none`, the F13 core and the adapter MUST behave as they did before this feature, with no extra service, download or external call.
- **FR-003**: Neither extension may require the other. Running both at once is out of scope.

**Local extension**

- **FR-004**: It MUST add log storage, trace storage and the collection they need to the local stack, with the same documented start command plus the selection, and MUST need no account or workspace.
- **FR-005**: The adapter's structured log records MUST be searchable on the local dashboards within 15 seconds, including those of a run that has already ended.
- **FR-006**: A publish to the event stream MUST appear as a timed operation inside a trace.
- **FR-007**: The local dashboards MUST provide three committed views: a log stream, a trace waterfall and a trace duration distribution, with no manual setup.
- **FR-008**: New published ports MUST bind to the local machine only by default.

**Hosted extension**

- **FR-009**: It MUST deliver the adapter's metrics, structured logs and traces to the hosted monitoring service over encrypted connections, without passing through the F13 local metrics stack.
- **FR-010**: It MUST provide stream offset age and records waiting to the service on the local path, using F12's lag function, so that the consumer-stop demo can drive the hosted alert without a workspace.
- **FR-011**: A committed dashboard MUST show the publish rate and the published and failed totals, stream offset age with a mark at 300 seconds, records waiting, the adapter's log stream and its traces. One committed alert, `retail_stream_lag_exceeds_5m`, MUST mirror F13's rule (offset age above 300 seconds; an unknown value neither fires nor keeps it firing).
- **FR-012**: One documented command MUST create or update those two definitions, changing no other object in the account, and MUST report failure with a non-zero exit code.
- **FR-013**: The committed alert MUST NOT notify anyone until the engineer adds a recipient.

**Workspace export**

- **FR-014**: A committed export step MUST send job state and streaming lag to the hosted service, at least one value per run, under the retail jobs namespace.
- **FR-015**: An export that is unconfigured, blocked or failing MUST NOT fail or delay the daily demo job or the stream.

**Adapter behaviour**

- **FR-016**: Turning instrumentation on MUST NOT change which events are published, their contents, the adapter's exit codes or its shutdown time limit.

**Security, verification, documentation**

- **FR-017**: Logs and traces MUST be scrubbed of credentials before they leave the process that produced them, on both extensions, following the same masking rule as the Odoo extract and the adapter today.
- **FR-018**: Credentials MUST come from ignored local settings or the workspace's secret store; the example settings file MUST document each one. None may appear in committed files, command output, logs, metrics or traces.
- **FR-019**: Automated tests MUST run without an account, a workspace, a broker or any external call, and MUST cover selection, masking and what the export and apply steps send.
- **FR-020**: The documentation MUST describe both extensions, how to turn them on and off, and which steps need an account or a workspace.
- **FR-021**: Every step that was not run MUST be recorded as NOT RUN in the feature's gates file. Nothing may claim it works.

Acceptance of this feature rests on the local extension.

### Key Entities

- **Extension selection**: none, local or hosted.
- **Log record**: time, level, message and context of one adapter log line, with credentials masked.
- **Trace**: the timed operations of a piece of adapter work, including publishes.
- **Lag sample**: offset age and records waiting at a time (F12's lag object).
- **Job sample**: a job's or stream's state at a time, sent by the workspace export.
- **Hosted definition**: the committed dashboard or alert that the apply step creates or updates.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An engineer who has finished F13 sees the logs and a publish trace of a backfill within 15 minutes of starting to follow the documentation, with no account.
- **SC-002**: A log record is searchable within 15 seconds of being written.
- **SC-003**: With no extension selected, the F13 alert demo and the existing automated checks give the same results as before.
- **SC-004**: A backfill with an extension on publishes the same number of events with the same exit code as without it.
- **SC-005**: No credential appears in the repository, any telemetry or any command output.
- **SC-006**: With an account, the hosted alert fires within 6 minutes of the consumer being stopped with unread events (NOT RUN without an account).

## Assumptions

### Scope defaults

- **Metrics on the local extension** stay as F13 has them; only logs and traces are added.
- **"Within one collection cycle"** for logs is read as 15 seconds, since logs are not collected on the metrics cycle.
- **Alert timing.** F13's demo stops the consumer for 6 minutes and then restarts it, so SC-006 uses the same 6 minutes; an alert due later might never fire.
- **Out of scope:** hosted notification routing and paging, long retention, instrumentation of the local stream ingest or of the Odoo scripts, and running both extensions together.
- **Dependencies:** F11 (adapter), F12 (local ingest and lag function), F13 (local stack and alert). F12's workspace path has not been run.

### Where the plan entry does not match the current code or tools

Checked on 2026-12-23. Tool names appear only here; planning research confirms each choice.

- **Log shipper.** The entry names Promtail. Promtail reached end of life on 2026-03-02 ([Grafana](https://grafana.com/docs/loki/latest/send-data/promtail/)); Grafana Alloy is its successor. Loki, Tempo and the OpenTelemetry Java agent remain the intended choices.
- **One agent is not enough for the hosted path.** The entry expects Datadog's Java agent library alone (`dd-java-agent.jar`) to ship metrics, logs and traces. Its documented setup for traces and runtime metrics needs a running Datadog Agent ([Java tracer](https://docs.datadoghq.com/tracing/trace_collection/library_config/java/)), and it does not collect the adapter's two publish counters. Direct log submission without an Agent is documented (`DD_AGENTLESS_LOG_SUBMISSION_ENABLED`); it was weighed and rejected (departure 1 below).
- **Alert data on the local path.** Only the workspace export posts lag in the entry, so a local consumer stop would give the hosted alert nothing to evaluate. FR-010 closes this; it reuses F12's lag function and is not a bridge from the local metrics stack.
- **Second credential.** Creating dashboards and monitors through Datadog's interface is expected to need an application key and the account's site besides `DD_API_KEY` ([keys](https://docs.datadoghq.com/account_management/api-app-keys/)).
- **File number.** `src/09_*` and `src/10_*` are taken; the export is expected to be `src/11_metrics_export.py`.
- **"After the F12 job".** F12 is a continuous pipeline in its own bundle (`stream/`), not a job that ends, and the main bundle's daily job does not run it. Planning decides where the export lives and what schedules it; FR-015 applies either way. A workspace run cannot read a laptop's `.env`, so its key comes from the secret store.
- **Free Edition network.** Outbound access is limited to trusted domains whose list is not published ([limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)), so the export may be unable to reach Datadog there. NOT RUN.
- **Shared scrubber.** The Odoo logger's masking is Python and covers one key; the adapter is Java and already masks its own four secrets. They can share a rule, not code. Instrumentation also captures data that neither masks today, such as request details.
- **Adapter logs and lifetime.** The adapter already writes structured logs to its console, not to a file, runs on the host and exits after its backfill. Its shutdown handling ends the process directly, which may cut off an instrumentation agent's final delivery.
- **Metrics endpoint.** The adapter serves two counters from a small built-in server; it has no web framework endpoint for richer metrics.
- **Dashboard panels.** The three new views must not appear broken when the local extension is off, so they are assumed to be in their own dashboard file rather than in `retail-core.json`. Planning confirms how a duration distribution is obtained from the trace store.
- **Selection name.** The entry names the setting `OBSERVABILITY_EXT` with values `none`, `local` and `datadog`; `datadog` is this document's `hosted`.

### Accepted departures from the plan entry

Both accepted by the owner of this run on 2026-12-23.

1. **A Datadog Agent on the laptop for the hosted path.** The entry expects `dd-java-agent.jar` alone. Reasons: the documented route for traces goes through an Agent; the library does not collect the adapter's publish counters; direct log submission would take records before they are masked (FR-017), would put the API key inside the adapter, would not remove the need for the Agent and could lose its last batch when the process is ended.
2. **A small publisher of stream lag from the laptop.** The entry posts lag only from the workspace task. Reason: without it the local consumer-stop demo gives the hosted alert nothing to evaluate. It reuses F12's lag function and does not read the local metrics stack.
