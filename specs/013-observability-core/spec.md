# Feature Specification: Observability Core (metrics, one dashboard, one alert)

**Feature Branch**: `feature/F13-observability-core`

**Created**: 2026-12-22

**Status**: Completed (2026-12-22), workspace gates pending

**Input**: User description: "F13. Observability core: Prometheus + Grafana + Alertmanager + one alert" (full text: `docs/plan.md`, section F13).

## User Scenarios & Testing *(mandatory)*

The user is an onboarding engineer in the role of on-call engineer, who has the F11 adapter and the F12 local ingest working.

### User Story 1 - See the pipeline move (Priority: P1)

The engineer starts the observability stack with one command, runs a short backfill and sees on one dashboard how fast the adapter publishes and how old the newest ingested record is.

**Why this priority**: It is the day-one goal of the feature and everything else is built on it.

**Independent Test**: With the F11 broker and the F12 local ingest running, start the stack, run a short backfill and open the dashboard.

**Acceptance Scenarios**:

1. **Given** a laptop with the stack started, **When** the engineer opens the dashboard address, **Then** the dashboard is already there, with no manual setup.
2. **Given** the ingest is running, **When** a short backfill runs, **Then** both panels (publish rate, offset age) show live data.
3. **Given** the backfill has finished and the adapter has exited, **When** the engineer looks at the dashboard, **Then** the published history is still visible and offset age keeps being updated.

---

### User Story 2 - Be told when the consumer stops (Priority: P1)

The engineer runs one command that stops the consumer, keeps events arriving, and watches the alert fire and reach the webhook receiver.

**Why this priority**: The alert is the other half of the user story; without it the feature is only a dashboard.

**Independent Test**: Run the alert demo and read the receiver's log.

**Acceptance Scenarios**:

1. **Given** a healthy stack where a fresh F11 publish has just ingested within the last minute (so offset age is well under 300 seconds), **When** the consumer is stopped and events keep being published but not consumed, **Then** offset age grows past 300 seconds and `retail_stream_lag_exceeds_5m` fires within one collection cycle after that.
2. **Given** the alert has fired, **When** the engineer reads the receiver's log, **Then** the incident is there with its name and severity.
3. **Given** the demo has waited 6 minutes, **When** it restarts the consumer, **Then** the unread events are ingested, offset age falls and the alert resolves.
4. **Given** the workspace variant is chosen, **When** the demo runs, **Then** it stops and restarts the workspace stream instead of the local process (NOT RUN until a workspace is available).

---

### User Story 3 - Cross-check the stream against the batch (Priority: P3)

With workspace credentials, the engineer also sees the reconciliation difference between batch and stream on the dashboard or in the metrics.

**Why this priority**: Secondary signal, absent on a purely local setup.

**Independent Test**: Start the stack with and without warehouse credentials.

**Acceptance Scenarios**:

1. **Given** no workspace credentials, **When** the stack starts, **Then** it starts normally, both main panels work and the difference is shown as absent, not as zero.
2. **Given** valid credentials and a replayed day, **When** the difference is collected, **Then** it matches what `v_sales_batch_vs_stream` reports.

---

### Edge Cases

- Nothing is being published and everything has been read: offset age still grows and the alert fires; records waiting (zero) is what tells this apart from a stopped consumer.
- The backfill finishes, so the adapter's metrics endpoint disappears: history stays, and the publish panel shows no data rather than an error.
- No record has ever been ingested: offset age is absent, the alert does not fire and the dashboard says there is no data.
- The broker is unreachable: records waiting is absent (not zero) and offset age is still reported.
- The lag cannot be measured at all (ingest progress unreadable, warehouse stopped or refusing): the value is absent, the collection failure is itself visible, and a stale value is never repeated as current.
- A slow or stopped warehouse must not delay or blank the lag metrics.
- Workspace warehouse queries consume Free Edition quota: they run on a bounded interval, not on every collection.
- The alert demo is interrupted: the engineer can restart the consumer with the documented command.
- The consumer to stop is not running, or was started in the foreground: the demo says so instead of waiting 6 minutes.
- Required ports are busy: they can be changed by configuration.

## Requirements *(mandatory)*

### Functional Requirements

**Stack**

- **FR-001**: One command (`docker compose -f observability/local/compose.yml up -d`) MUST start Prometheus, Grafana, Alertmanager, the mock webhook receiver and the lag exporter, and nothing else (the exporter is part of the core; see Assumptions).
- **FR-002**: The stack MUST need only Docker and a `.env` file, and MUST start without workspace credentials.
- **FR-003**: Every published port MUST bind to `127.0.0.1` by default. Grafana is on `http://localhost:3000`.
- **FR-004**: Configuration, alert rule, routing and dashboard MUST be committed files that take effect with no manual step in any user interface.

**Metrics**

- **FR-005**: The adapter MUST expose its metrics, including a count of published events, at `/actuator/prometheus`, collected directly (no push gateway). It MUST keep serving them long enough for a short demo backfill to be collected at least twice.
- **FR-006**: Exposing metrics MUST NOT change what the adapter publishes, its exit codes or its shutdown behaviour, and MUST NOT expose configuration or secrets.
- **FR-007**: The exporter MUST report offset age (`newest_record_age_seconds`) and records waiting from F12's lag function (`src/stream_lag_lib.py`), for the local or the workspace source, and MUST NOT use consumer group offsets.
- **FR-008**: The exporter MUST report the reconciliation health signal from `v_stream_reconciliation_health` (one row per `sale_date` with `bad_row_count`, `total_units_delta`, `total_net_revenue_delta`, `missing_in_stream_count`) when workspace credentials are present, and omit it otherwise. It MUST NOT read `v_sales_batch_vs_stream` directly — that view is per-store and would require regional-group membership the observer identity does not have.
- **FR-009**: An unknown value MUST be absent, never zero or a repeat of an old value.

**Dashboard and alert**

- **FR-010**: One committed dashboard, `observability/local/dashboards/retail-core.json`, MUST show two main panels: adapter publish rate per minute and consumer offset age. Three supporting panels are cross-checks only: records waiting, the reconciliation difference and the collection status.
- **FR-011**: The rule `retail_stream_lag_exceeds_5m` MUST fire when offset age exceeds 300 seconds, with no extra pending period, and be routed by Alertmanager to the mock receiver. When offset age is absent (no record ever ingested, or the ingest progress signal is unreadable per FR-009), the rule MUST NOT fire; a firing instance MUST be resolved automatically when offset age becomes absent (an absent value is treated as "unknown", not "zero"). The reconciliation health signal MUST NOT feed this rule.
- **FR-012**: The mock receiver MUST be committed, require the webhook credentials from `.env`, and log each notification (firing and resolved) without logging the credentials.

**Demo**

- **FR-013**: `make f13-alert-demo` MUST stop the consumer, make sure at least some events are unread on the topic, wait 6 minutes, **then publish a fresh batch of events (so the newest stored broker timestamp becomes "now" the moment the consumer restarts)**, and finally restart the consumer. The post-wait publish is what lets offset age drop below 300 s after the restart so the alert can resolve — without it, the unread events are already ~360 s old at restart and the alert stays firing. Local (default): stop with `pkill -f src/01b_stream_ingest.py` (Ctrl+C for a foreground run), publish fresh events by running a short F11 backfill of one day, restart the consumer. Workspace: stop with `databricks pipelines stop` (`make f12-stop-stream`), trigger a fresh F11 publish, restart with `make f12-start-stream`.
- **FR-014**: The stimulus MUST be the consumer, never the producer.

**Security, verification, documentation**

- **FR-015**: Secrets MUST come from the ignored `.env`; `.env.example` MUST document each one. No secret may appear in committed files, metrics or logs.
- **FR-016**: The exporter's workspace token MUST belong to the dedicated service principal `retail-stream-observer`. Its grants are strictly: `USE CATALOG workspace`, `USE SCHEMA retail_demo`, `USE WAREHOUSE` on the shared warehouse, `SELECT` on `v_stream_reconciliation_health` and on `v_sales_stream_status` only. No write anywhere; no `SELECT` on any store-level table. On `v_sales_batch_vs_stream` the identity's check is "no rows returned" (not "no grant"): because the observer belongs to `account users` like every identity, F12's `account users` grant on the view still lets it issue a SELECT; the view's `WHERE retail_can_see_region(region)` filter returns zero rows for any principal outside the seven retail-* groups. The identity is in no `retail-region-*` group and not in `retail-hq`. See D1.
- **FR-017**: The first task MUST be the smoke test: the adapter's metrics endpoint is collected at least twice within 30 seconds with a non-zero publish count increase, and a test alert is routed to the receiver, which logs it. Result recorded in `gates.md`.
- **FR-018**: `observability/local/README.md` MUST name the collection and evaluation intervals and the threshold; the main README MUST describe how to run the stack and the demo.
- **FR-019**: The exporter and receiver logic MUST be tested in the existing CI checks without a broker or a workspace.

Acceptance rests on the local path. Nothing may claim that the workspace path works until it has been run.

### Key Entities

- **Lag measurement**: source, time, newest record time, offset age, records waiting (F12 `contracts/lag.md`).
- **Publish count**: events the adapter has had accepted by the broker.
- **Reconciliation difference**: how far stream and batch disagree for the days that have stream events.
- **Alert notification**: alert name, state (firing or resolved), severity, value and time, as received by the receiver.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A new engineer with F11 and F12 working sees both panels populated within 15 minutes following the documentation.
- **SC-002**: With the consumer stopped and unread events waiting, the notification reaches the receiver between 5 and 6 minutes after the last ingested record.
- **SC-003**: The alert demo completes with one command and ends with the consumer running again and the alert resolved.
- **SC-004**: The stack starts with no workspace account.
- **SC-005**: No credential appears in the repository, any metric or any log line.

## Assumptions

- **Exporter in the stack.** The brief lists four services under `compose.yml` but also requires the exporter and says "the whole F13 stack comes up" with Docker and `.env`; the exporter is therefore a fifth service.
- **Where the rule lives.** The brief says "alert rule in Alertmanager". Alertmanager only routes notifications; the rule is evaluated by Prometheus and delivered to Alertmanager.
- **"Only Docker"** covers the observability stack. Producing live data still needs the F11 and F12 prerequisites (JDK, Python).
- **Adapter today.** It runs a backfill and exits, and has no web server. Serving metrics therefore means adding one, and pacing the demo backfill (`ADAPTER_RATE_EVENTS_PER_SEC`) or keeping the process up for a short configurable time after the run; planning chooses.
- **Idle alerts are expected.** Following the brief, the rule looks at offset age only, so it also fires whenever nothing has been published for 5 minutes.
- **Unread events in the demo.** A finished backfill that was fully ingested leaves nothing unread, so the demo publishes a few events after stopping the consumer.
- **Workspace lag** also needs the cloud Kafka credentials in `.env` for records waiting; without them only offset age is reported.
- **Out of scope (F13b):** Loki, Tempo, Pushgateway, Datadog. Also PagerDuty, high availability and long retention.
- **Dependencies:** F11 (adapter, local broker), F12 (local ingest, lag function, reconciliation view). F12's workspace path has not been run.

## Decisions and planning constraints

### D1. What the exporter's token may read (D2)

Decided by the F13 worker + coordinator on 2026-12-22, confirmed by the user. The initial option (member of every `retail-region-*` group) is rejected because it would read every store-level row of every filtered table, defeating F7.

- A dedicated service principal **`retail-stream-observer`** is created; it is in no `retail-region-*` group and not in `retail-hq`. Every Databricks identity is implicitly in `account users` (there is no way to opt out), so the check for "no store-level visibility" is "no rows returned" from `v_sales_batch_vs_stream`, not "no grant" on it — the F12-shipped `account users` grant stays, and the view's row filter is what rejects the observer. Explicit grants given by F13 on top of this baseline are strictly: `USE CATALOG workspace`, `USE SCHEMA retail_demo`, `USE WAREHOUSE` on the shared warehouse, and `SELECT` on two specific views only.
- `v_sales_batch_vs_stream` (F12) is unchanged in rows, columns, filter and grant. It is per-day/store/product and keeps its `WHERE retail_can_see_region(region)` guard. The observer identity does NOT read it directly — if it tried, zero rows come back (correct fail-safe).
- A new chain-wide aggregate view `workspace.retail_demo.v_stream_reconciliation_health` is added as part of F13: one row per `sale_date`, columns like `(bad_row_count, total_batch_units, total_stream_units, total_units_delta, total_net_revenue_delta, missing_in_stream_count)`. No store, product or region columns. No row filter. This is the aggregate signal the exporter consumes for FR-008.
- `v_sales_stream_status` (F12 lag function source) stays scoped to its topic/partition rows; the observer identity gets `SELECT` on it (no store rows exist in that view).
- Both `v_stream_reconciliation_health` and `v_sales_stream_status` are classified **chain-wide (FR-013)** per F7's access-matrix, same category as `gold_promo_lift`. `v_sales_batch_vs_stream` stays in the filtered-objects category.
- Rejected: original option A/D (member of every region group); reconciliation-view-only (no workspace alert path); `retail-hq` membership (reads every store-level table).
