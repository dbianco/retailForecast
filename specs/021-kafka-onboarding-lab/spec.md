# Feature Specification: Kafka Onboarding Lab (guide, monitoring, drills, dead-letter queue, runbooks)

**Feature Branch**: `feature/F21-kafka-onboarding-lab`

**Created**: 2026-12-29

**Status**: Completed (2026-12-29), workspace gates pending

**Input**: User description: "F21. Kafka onboarding lab: guide, monitoring, troubleshooting drills, dead-letter queue, runbooks (optional)" (full text: `docs/plan.md`, section F21).

## User Scenarios & Testing *(mandatory)*

The user is a new team member who will join Kafka support and is preparing for a client's onboarding session. The session covers six topics: (1) architecture and data flows, (2) core components, (3) monitoring and alerting, (4) L2/L3 troubleshooting (logs, stuck consumers, dead-letter queues), (5) runbooks and escalation, (6) follow-up questions. The walker has a laptop with the local F11 stack and no Confluent account.

A fact that shapes the scope: the F12 stream does not use a consumer group. It keeps its own checkpoint and commits no offsets, so the broker's consumer group tools show nothing for it. A consumer group, a rebalance and a stuck consumer therefore need a small practice consumer that is not part of the data path.

### User Story 1 - Understand the system from one guide (Priority: P1)

The walker reads one guide that shows how data flows through the local stack and maps each Kafka concept to a real name in this repository, with a command that shows it.

**Why this priority**: Every drill and runbook assumes this vocabulary. On its own it already covers agenda topics 1, 2 and 6.

**Independent Test**: With the F11 stack running and some events published, follow the guide from the top and run every command in it.

**Acceptance Scenarios**:

1. **Given** the F11 stack with published events, **When** the walker runs each command in the guide, **Then** each one shows the component the guide says it shows.
2. **Given** the guide, **When** the walker reads the data flow, **Then** it covers the adapter, `retail.sales.line.v1` (6 partitions, keyed by `basket_id`), the Schema Registry, the F12 stream and the F14b `retail.sales.forecast.v1` topic.
3. **Given** the practice consumer and the F12 stream have both read the topic, **When** the walker lists consumer groups, **Then** the practice consumer's group appears, the stream does not, and the guide explains why (group offsets against a checkpoint).
4. **Given** the end of the guide, **When** the walker prepares for the session, **Then** there is a glossary and a list of questions for the client that covers cluster ownership, partition counts, alert thresholds, dead-letter policy and replay rights.

---

### User Story 2 - Keep bad records without losing them (Priority: P1)

The walker sees a record that cannot be decoded block the practice consumer, then sends it to a dead-letter topic with its original bytes and the reason, and replays it.

**Why this priority**: The dead-letter queue is one of the three missing topics and the other parts of the lab (drill, runbook) build on it.

**Independent Test**: Publish one bad record, run the practice consumer with dead-lettering on, inspect the dead-letter topic, run the replay command and check the source topic.

**Acceptance Scenarios**:

1. **Given** a bad record on the source topic and dead-lettering off, **When** the practice consumer reaches it, **Then** it stops with an error that names the partition and offset, commits nothing past it, and stops there again on restart.
2. **Given** the same record and dead-lettering on, **When** the consumer reaches it, **Then** the record is on `retail.sales.line.v1.dlq` with the same key and value bytes, headers give the error and the original topic, partition and offset, and the consumer goes on with the next record.
3. **Given** a record on the dead-letter topic, **When** the walker runs the replay command, **Then** it is published to the source topic again with its original key and value, and the command reports how many records it republished.
4. **Given** the guide, **When** the walker reads the dead-letter section, **Then** it explains how this differs from the F12 `decode_error` rows in bronze, when each is right, and that a real dead-letter topic can hold personal data and needs the same access rules as its source.

---

### User Story 3 - Practise troubleshooting with drills and runbooks (Priority: P2)

The walker starts each failure with one command, compares what they see with the committed expected output, and follows the matching runbook to fix it.

**Why this priority**: Agenda topics 4 and 5. It needs the consumer and dead-letter topic from stories 1 and 2.

**Independent Test**: Run each of the four drills on a fresh F11 stack and compare its output with the committed file; then follow the runbook it belongs to.

**Acceptance Scenarios**:

1. **Given** a running practice consumer, **When** the walker runs the stuck consumer drill, **Then** lag grows on the affected partitions, the consumer group tool shows it, and the runbook's fix brings lag back to 0. The drill also shows partitions moving between group members (a rebalance).
2. **Given** a healthy stack, **When** the walker runs the poison message drill (a bad Avro payload), **Then** the blocked consumer and then the dead-lettered record are both visible.
3. **Given** a healthy stack, **When** the walker runs the Schema Registry down drill (the Registry is stopped, then a practice consumer is started and records are published), **Then** the consumer's failure to decode is visible in its log, no record is sent to the dead-letter topic, and after the Registry is back the unread records are consumed.
4. **Given** a healthy stack, **When** the walker runs the broker restart drill, **Then** the outage and the recovery are visible and no acknowledged record is lost.
5. **Given** a failing component, **When** the walker follows the logs section of the matching runbook, **Then** they find the log line that names the cause (record coordinates and error, no payload) in the component's log using the stated command.
6. **Given** any runbook, **When** the walker reads it, **Then** it gives symptom, checks, fix, when to escalate, and the command that reproduces the symptom.
7. **Given** the runbook index, **When** the walker needs to escalate, **Then** there is a table of what L1, L2 and L3 do in this repository and an escalation message template.

---

### User Story 4 - Watch it on the dashboard (Priority: P3)

The walker opens the F13 dashboard and sees publish throughput, lag per partition of the practice consumer group and broker health, and finds in the documentation what normal looks like.

**Why this priority**: Agenda topic 3. The F13 stack already gives throughput and one alert, so the lab is usable without the new panels.

**Independent Test**: Start the F13 stack, publish, run the stuck consumer drill and watch the panels; then run the existing alert demo.

**Acceptance Scenarios**:

1. **Given** the F13 stack and a running practice consumer, **When** the stuck consumer drill runs, **Then** the lag of the affected partitions rises on the dashboard and falls after the fix.
2. **Given** the F13 stack, **When** the walker runs the broker restart drill, **Then** the broker health panels show the broker down and up again.
3. **Given** the monitoring documentation, **When** the walker looks up any metric on the dashboard, **Then** its meaning and normal value are listed, and the reason for the 300 s alert threshold is given.
4. **Given** the changed stack, **When** the existing F13 alert demo runs, **Then** the alert fires, reaches the receiver and resolves as before.

### Edge Cases

- **Registry unavailable is not a bad record.** A record that cannot be decoded only because the Registry does not answer is never dead-lettered or skipped. A consumer that is already running and holds the schema keeps decoding records of schemas it knows, and fails only on a record whose schema it does not have; a consumer started during the outage fails at its first record. The drill uses the second case, because it is the one that gives the same output every time, and the runbook describes both.
- **Dead-letter write fails.** The consumer stops and does not commit past the record, so nothing is lost.
- **Empty value or unknown schema id.** Treated as undecodable, with a reason that tells them apart.
- **Replaying a record that is still bad.** It reaches the dead-letter topic again; the runbook says to fix the cause before replaying.
- **Replaying twice.** The source topic gets duplicates, and the F12 ingest stores each replayed record again; the replay documentation says so.
- **Drills leave records behind.** Bad and replayed records stay on the source topic and show in the F12 local data and reconciliation. Each drill states what it leaves and how to return to a clean state.
- **Rerunning a drill.** It produces the same expected output on a second run.
- **Variable output** (times, offsets, member ids, ports) does not make a drill's output comparison fail.
- **Practice consumer not running.** A group that never ran has no lag on the dashboard (absent, never shown as 0). A group that ran and stopped keeps its committed offsets, so its lag keeps growing and stays visible: that is what support must see, and the stuck consumer runbook says how to tell it from a group that never existed.
- **Existing local stack.** Starting the updated F11 compose adds the dead-letter topic without deleting existing topics.
- **Single broker.** Under-replicated partitions and offline partitions cannot be seen failing realistically on one node; the documentation says what a multi-broker cluster would show.

## Requirements *(mandatory)*

### Functional Requirements

**Guide** (`docs/kafka/README.md`)

- **FR-001**: The guide MUST describe the architecture and data flow with the real component and topic names of this repository.
- **FR-002**: The guide MUST explain topics, partitions, producers, consumers and consumer groups, each with a command against the F11 stack that shows it.
- **FR-003**: The guide MUST explain the difference between a consumer group's committed offsets and the F12 stream's checkpoint.
- **FR-004**: The guide MUST map each of the six agenda topics to a section of the guide or a runbook that can be followed end to end.
- **FR-005**: The guide MUST include a glossary and a list of questions for the client about their real environment.

**Practice consumer and dead-letter topic**

- **FR-006**: A practice consumer (`scripts/kafka_group_consumer.py`) MUST read the sales topic as a member of a named consumer group. No existing data path may depend on it.
- **FR-007**: It MUST offer an option that makes it stop making progress after a stated point (`--pause-after`), to simulate a stuck consumer.
- **FR-008**: It MUST offer an option that sends undecodable records to the dead-letter topic (`--fail-on-decode`). Without it, an undecodable record stops the consumer.
- **FR-009**: A dead-letter record MUST keep the original key and value bytes unchanged and carry the error and the original topic, partition and offset in headers.
- **FR-010**: The consumer MUST commit past a record only after it was processed or its dead-letter copy was confirmed.
- **FR-011**: A failure to reach the Registry or the broker MUST NOT send a record to the dead-letter topic.
- **FR-012**: The local Kafka compose file MUST create `retail.sales.line.v1.dlq`, both on a new stack and on an existing one.
- **FR-013**: A replay command MUST republish dead-letter records to the source topic with their original key and value, and report the count. It replays either all dead-letter records not replayed before or a selection the walker names (by partition and offset range); a record replayed before is skipped unless the walker asks to replay it again, and the report gives replayed and skipped counts separately, so a second run is predictable.

**Drills** (`make f21-<name>`)

- **FR-014**: There MUST be one drill each for: stuck consumer, poison message, Schema Registry down, broker restart.
- **FR-015**: Each drill MUST have its expected output committed and MUST be able to show whether the actual output matches it.
- **FR-016**: Each drill MUST leave the services running as it found them and state what data it leaves behind and how to remove it.
- **FR-017**: Drills MUST act only on the local stack, even when cloud settings are present in the environment or `.env`.
- **FR-027**: The guide and every runbook MUST say where the logs of each component are (adapter, practice consumer, broker, Schema Registry, F12 local stream) and give the command that reads them on the local stack. Each drill's expected output MUST include the log line that identifies the failure, so the walker learns what to search for.
- **FR-028**: Logs the lab produces or points to MUST identify a record by topic, partition and offset, and MUST NOT print its key or value bytes or any credential. The runbooks say this is the rule to keep on a real system.

**Monitoring**

- **FR-018**: The F13 dashboard MUST show publish throughput (the existing panel may serve), lag per partition of the practice consumer group, and broker health: up, partitions offline, under-replicated partitions.
- **FR-019**: A table MUST list every metric on the dashboard with what normal looks like, and explain the 300 s threshold.
- **FR-020**: The existing F13 alert and its stimulus MUST keep working.

**Runbooks** (`docs/kafka/runbooks/`)

- **FR-021**: There MUST be a runbook for the F13 alert and one for each drill, each with symptom, checks, fix, when to escalate and the command that reproduces the symptom. The alert's runbook names the existing alert demo, because a stuck practice consumer does not raise that alert.
- **FR-022**: There MUST be a table of L1, L2 and L3 duties for this repository and an escalation message template.

**Boundaries**

- **FR-023**: F11, F12 and F13 MUST NOT change behaviour. The F12 runner and reconciliation are not edited.
- **FR-024**: Nothing is run against Confluent Cloud or a client's cluster. The documents MUST say so (NOT RUN) and that the thresholds are this demo's.
- **FR-025**: The parts that can be checked without a running stack MUST have automated tests (`tests/kafka_onboarding/`), including that every runbook names an existing drill command and that the metric table matches the dashboard.
- **FR-026**: `docs/plan.md` and `docs/workflow.md` MUST be updated where the feature changes what they say.

### Key Entities

- **Sales line event**: the record on the source topic, keyed by basket, encoded with a schema held by the Registry.
- **Practice consumer group**: the named group whose committed offsets and lag per partition the walker observes.
- **Dead-letter record**: the original key and value plus the error and the original topic, partition and offset.
- **Drill**: a named failure with its trigger command, expected output and runbook.
- **Runbook**: symptom, checks, fix, escalation rule and the drill that reproduces the symptom.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All 6 agenda topics have a section or runbook that a walker completes end to end using only the repository and a laptop, with no cloud account.
- **SC-002**: All 4 drills match their committed expected output on a fresh stack and on a second run.
- **SC-003**: 100% of runbooks (one alert, four drills) name a command that reproduces their symptom.
- **SC-004**: For every bad record in the poison message drill, the dead-letter copy has byte-identical key and value, and after replay the same bytes are on the source topic.
- **SC-005**: No record is lost in any drill: every acknowledged record is consumed or is on the dead-letter topic.
- **SC-006**: The existing F11, F12 and F13 tests and the F12 reconciliation pass unchanged on a clean stack.
- **SC-007**: Each new dashboard panel shows data during the drills, and the existing alert still fires and resolves.
- **SC-008**: For each of the five runbooks, the walker finds the log line that identifies the failure using the stated command, and no log line printed by the lab contains a record's key or value.

## Assumptions

- **No new alert.** The plan lists dashboard panels and one runbook per existing alert; it asks for no new alert rule. Group lag and broker health are watched on the dashboard only.
- The practice consumer stops on a bad record when dead-lettering is off, so that the walker can see a partition blocked by a poison message.
- The dead-letter topic covers only decode failures; other processing errors are out of scope.
- The walker has Docker, Python 3.11+ and, for publishing, the JDK that F11 already needs. F12 and F13 prerequisites are needed only for the sections that use them.
- How broker and group metrics are collected is decided at planning; it must not change what F13 collects today.
- The F11 local stack stays a single broker.
- F13b extensions and the `retail.sales.forecast.v1` consumer side are described at most, not extended.
- Documents are in English, like the rest of the repository's guides.
