---

description: "Task list for F21: Kafka onboarding lab"
---

# Tasks: Kafka Onboarding Lab (F21)

**Input**: Design documents in `specs/021-kafka-onboarding-lab/`: spec.md, plan.md, research.md (R1 to R10),
data-model.md, contracts/ (commands, dead-letter, drills, metrics), quickstart.md, reviews/

**Tests**: Included (spec FR-025). In each phase, write the tests first and see them fail.

**Order**: run tasks in the order listed. US2 comes before US1 although both are P1: the guide runs the practice consumer
and describes the dead-letter topic, so those must exist first (plan.md, "Implementation order").

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/021-kafka-onboarding-lab`, `TESTS` means `tests/kafka_onboarding`, `LOCAL` means `observability/local`.

Rules for every task:

- Code, comments, logs, documents and test names in English. Python keeps Python 3.9 syntax (ruff `target-version`),
  although the lab needs 3.11.
- Automated tests need no broker, registry, Docker or network.
- Lab scripts connect to `127.0.0.1` only and read no `.env`, `KAFKA_BOOTSTRAP_SERVERS` or key (contracts/commands.md).
- No log line prints a record key or value or a credential (FR-028).
- Not edited: `adapters/`, `src/` (F12's `stream_decode_lib` is imported only), `LOCAL/compose.yml`,
  `LOCAL/dashboards/retail-core.json`, `LOCAL/exporters/lag_exporter.py`, `pyproject.toml`, `databricks.yml`, `.github/`,
  any existing test (FR-023, SC-006).
- Test files are named `test_kafka_*.py` (no `__init__.py`, so base names must be unique).
- Nothing runs against Confluent Cloud, a workspace or a client's cluster.

---

## Phase 1: Setup

- [X] T001 [P] Create `requirements-kafka-lab.txt` with `confluent-kafka[avro,schemaregistry]==2.16.2` (same pin as
  `requirements-stream.txt`, no Spark), with a one-line comment saying which commands need it
- [X] T002 [P] Add `--topic retail.sales.line.v1.dlq --partitions 1 --replication-factor 1` with `--create --if-not-exists`
  to the `create-topics` command of `docker-compose.kafka.yml`, leaving the other topics as they are (contracts/dead-letter.md,
  FR-012)

---

## Phase 2: Foundational (blocks all user stories)

- [X] T003 [P] Create fake Kafka clients in `TESTS/kafka_fakes.py`: consumer, producer (with a switch to fail the delivery
  report), message with key, value, headers, partition and offset, and admin client (metadata, committed and end offsets).
  Record calls in order so tests can assert "acknowledged, then committed"
- [X] T004 [P] Write failing tests in `TESTS/test_kafka_lab_lib.py`: settings use only `127.0.0.1` with `KAFKA_PORT` and
  `SCHEMA_REGISTRY_PORT` even when `KAFKA_BOOTSTRAP_SERVERS` and keys are set; invalid port is a configuration error;
  dead-letter headers drop earlier `dlq.*` headers and add the four of contracts/dead-letter.md (`data-model.md`
  Dead-letter record identity); replay selection (all, partition and offset range inclusive, already replayed skipped,
  `again`, duplicate dead-letter entries once per run); output normalization replaces times, offsets, member ids and ports
  with placeholders; a test that `docker-compose.kafka.yml` creates the topic named in the library with 1 partition
- [X] T005 Implement `scripts/kafka_lab_lib.py` (pure, no client import at module level): local settings including
  `broker.address.family=v4` (research R1), topic and group names (`data-model.md` Practice consumer group), the
  `tmp/kafka_lab/` paths, logging setup that writes to stderr and a named file, header building, replay selection and
  output normalization, until T004 passes

**Checkpoint**: the topic exists on a new and on an existing stack; the shared library is tested.

---

## Phase 3: User Story 2 - Keep bad records without losing them (Priority: P1) 🎯 MVP

**Goal**: a bad record blocks the practice consumer, or goes to the dead-letter topic with its bytes and reason, and can
be replayed.

**Independent Test**: publish one bad record, run the consumer with `--fail-on-decode`, inspect the dead-letter topic, run
the replay and check the source topic.

- [X] T006 [P] [US2] Write failing tests in `TESTS/test_kafka_group_consumer.py` with the fakes, covering
  contracts/commands.md and contracts/dead-letter.md: without `--fail-on-decode` a bad record exits 1 naming partition and
  offset and commits nothing past it; with it, the dead-letter copy has byte-identical key and value (null stays null) and
  the commit comes only after the acknowledgement; a failed dead-letter write exits 1 without commit; `RegistryError` exits
  1 and dead-letters nothing in both modes; `empty value` and `unknown schema id` give distinct reasons; a broker error
  while polling and a failed commit are logged and tolerated (see T008); `--pause-after N` and `0` pause and keep polling;
  `--idle-exit` exits 0; SIGINT and SIGTERM leave the group and exit 0; no log line contains a key or value
- [X] T007 [P] [US2] Write failing tests in `TESTS/test_kafka_dlq_replay.py`: `--all` or `--partition` with
  `--from-offset` and `--to-offset` is required (exit 2); each record goes to its original partition with key, value and
  non-`dlq` headers plus `dlq.replay.of`; "replayed before" is read from the source topic; `--again`; prints
  `replayed=N skipped=M`; an unacknowledged write exits 1
- [X] T008 [US2] Implement `scripts/kafka_group_consumer.py` per contracts/commands.md and research R1 and R2 (`range`
  assignor, `client.id`, `session.timeout.ms=10000`, manual synchronous commit after each record, committed offset
  invariant of `data-model.md` Practice consumer group), decoding with `stream_decode_lib.Decoder` imported from `src/`.
  Narrowing of the exit codes: exit 1 if the broker cannot be reached at start; once running, log a broker error, keep
  polling, and retry a failed commit instead of exiting (the `broker-restart` drill needs the consumer to survive the
  outage); drop a pending commit for a revoked partition. Log assignment, revocation, pause, dead-letter written, stop
  reason and broker errors to `tmp/kafka_lab/consumer-<client-id>.log`
- [X] T009 [P] [US2] Implement `scripts/kafka_dlq_replay.py` per contracts/commands.md, contracts/dead-letter.md and
  research R3, writing to the original partition and waiting for each acknowledgement
- [X] T010 [US2] Create `docs/kafka/README.md` with its title and the dead-letter section only: the topic and headers, the
  consumer's two modes, the replay command with both selections, that replaying twice duplicates source records (F12 stores
  each again), fix the cause before replaying, the difference from F12's `decode_error` rows in
  `bronze_sales_stream` and when each is right, that a real dead-letter topic can hold personal data and needs its source's
  access rules, and that a real replay tool keeps its own audit trail (US2 scenario 4, research R3)
- [X] T011 [US2] Against a local stack (`up -d --wait`), check the independent test by hand with a raw bad value published
  by `kafka-console-producer`, including consumer block, dead-letter, byte comparison and replay; fix what the fakes got
  wrong in the scripts and in `TESTS/kafka_fakes.py`

**Checkpoint**: dead-letter and replay work on the real broker.

---

## Phase 4: User Story 1 - Understand the system from one guide (Priority: P1)

**Goal**: one guide maps each Kafka concept to a real name here, with a command that shows it.

**Independent Test**: with the stack running and events published, run every command of the guide from the top.

- [X] T012 [US1] Write failing tests in `TESTS/test_kafka_guide.py` for `docs/kafka/README.md`: it names
  `retail.sales.line.v1`, `basket_id`, `retail.sales.forecast.v1`, the Schema Registry, the F12 stream and checkpoint and
  `retail-practice`; uses `kafka-topics`, `kafka-consumer-groups` and `kafka-console-consumer`; has a glossary, client
  questions covering cluster ownership, partition counts, alert thresholds, dead-letter policy and replay rights, a logs
  section naming all five components, an agenda table with six rows, and a `NOT RUN` statement for Confluent Cloud
- [X] T013 [US1] Complete `docs/kafka/README.md` above the dead-letter section: prerequisites and setup from
  `FEATURE/quickstart.md` step 0; architecture and data flow (FR-001; adapter, 6 partitions, Registry, F12 stream, F14b
  topic); topics, partitions, producers, consumers, consumer groups and rebalance, each with a command run inside the F11
  `kafka` container (FR-002); group offsets against the F12 checkpoint and why the stream is not listed (FR-003, US1
  scenario 3)
- [X] T014 [US1] Add to `docs/kafka/README.md`: the logs table (adapter, practice consumer, broker, Schema Registry, F12
  local stream: where and which command; records identified by topic, partition and offset only, and that this is the rule
  to keep on a real system; FR-027, FR-028); single-broker limits (what under-replicated and offline partitions would show
  on a multi-broker cluster); the F13b extensions in one paragraph; `NOT RUN` for Confluent Cloud and a client cluster and
  that thresholds are this demo's (FR-024); the glossary; the client questions (FR-005); the agenda table mapping the six
  topics to guide sections and runbooks (FR-004, paths of T021 to T023)
- [X] T015 [US1] Run `scripts/run_adapter_local.sh`, then every command of `docs/kafka/README.md` in order on the F11
  stack; correct commands and described output until each shows what the guide says, until T012 passes

**Checkpoint**: the guide is true for the running stack.

---

## Phase 5: User Story 3 - Troubleshooting drills and runbooks (Priority: P2)

**Goal**: four one-command failures with committed expected output, five runbooks and an escalation table.

**Independent Test**: run each drill on a fresh stack and again, then follow its runbook.

- [X] T016 [US3] Write failing tests in `TESTS/test_kafka_drill.py` for `scripts/kafka_drill.py` with the fakes and a fake
  service runner (contracts/drills.md, research R4, R5, R8): exit 2 with the needed command when a service is unhealthy,
  the group has an active member, another producer is publishing (end offsets differ 3 s apart) or the start state fails
  (rule in T017); a stopped service is started again when a step raises; lab consumers are stopped at the end; output
  mismatch exits 1 with the difference; only `127.0.0.1` and `docker-compose.kafka.yml` are used with cloud variables set
  (FR-017)
- [X] T017 [US3] Implement `scripts/kafka_drill.py` (`<name>`, `--wait`): preconditions, producer that serializes with
  `contracts/events/retail.sales.line.v1.avsc` before any service is stopped and sends raw bytes with `basket_id` values
  starting `LAB-` (`data-model.md` Sales line event), consumer subprocesses, `docker compose stop`/`start` of one service
  only, normalized transcript to `tmp/kafka_lab/<name>.actual.txt`, comparison with
  `docs/kafka/drills/<name>.expected.txt` (`data-model.md` Drill), and the leaves-behind and cleanup message (FR-016).
  Start state, narrowing research R4 to each partition: a group with no committed offset at all gets all end offsets
  committed; a committed partition with lag exits 2; in a group that has committed somewhere, an uncommitted partition
  that holds records exits 2 and an empty one gets its end offset committed; nothing unread is skipped
- [X] T018 [US3] Implement the `stuck-consumer` and `poison-message` steps of contracts/drills.md in
  `scripts/kafka_drill.py`, each printing at least one `log <component>: …` line that identifies the failure; with
  `--wait`, pause for Enter before the fix
- [X] T019 [US3] Implement the `registry-down` and `broker-restart` steps of contracts/drills.md in
  `scripts/kafka_drill.py` (`message.timeout.ms=5000`; during the outage none of the 30 is acknowledged and the purged
  records are not resent; the consumer ends with exactly the 60 acknowledged), same log lines and `--wait`
- [X] T020 [US3] Add to `Makefile` the targets `f21-stuck-consumer`, `f21-poison-message`, `f21-registry-down`,
  `f21-broker-restart` (`$(PYTHON) scripts/kafka_drill.py <name>`, `--wait` when `WAIT=1`), with `.PHONY` and comments.
  On a fresh stack run all four and then all four again; review each transcript against contracts/drills.md and the spec
  scenarios, commit it as `docs/kafka/drills/<name>.expected.txt` (log lines taken from the real run, research R8), and
  get eight matches. Check no `tmp/kafka_lab/*.log` line holds a key or value (SC-002, SC-005, SC-008)
- [X] T021 [US3] Write failing tests in `TESTS/test_kafka_runbooks.py`: the five runbooks of plan.md exist; each has the
  sections of `data-model.md` Runbook; `Reproduce` names one `make` target present in the `Makefile` (a drill, or
  `f13-alert-demo` for the alert runbook); each drill has an expected file with a `log ` line and a runbook; the index has
  the L1/L2/L3 table and an escalation template; no expected file holds a `LAB-` basket id
- [X] T022 [P] [US3] Write `docs/kafka/runbooks/stuck-consumer.md`, `poison-message.md`, `registry-down.md` and
  `broker-restart.md`: symptom, checks, logs (component, command, the line to search for), fix, when to escalate,
  reproduce, leaves behind with cleanup (contracts/drills.md). Include: group never existed against stopped with growing
  lag; rebalance line `Preparing to rebalance group retail-practice`; both Registry cases (running consumer with a cached
  schema against one started during the outage); fix before replay; the clean-state commands and that they delete all
  local topics
- [X] T023 [US3] Write `docs/kafka/runbooks/stream-lag-alert.md` for `retail_stream_lag_exceeds_5m` (same sections,
  `Reproduce` is `make f13-alert-demo`, and that a stuck practice consumer does not raise it) and
  `docs/kafka/runbooks/README.md`: index, table of L1, L2 and L3 duties for this repository, escalation message template
  (FR-021, FR-022), until T021 passes
- [X] T024 [US3] Follow the four drill runbooks on the stack with `WAIT=1`; confirm each command, log search and fix
  (lag back to 0 for the stuck consumer) and correct the runbooks

**Checkpoint**: eight drill matches and every drill runbook followed.

---

## Phase 6: User Story 4 - Watch it on the dashboard (Priority: P3)

**Goal**: throughput, group lag per partition and broker health in Grafana, with normal values documented.

**Independent Test**: start the F13 stack with the override, run the stuck consumer drill and watch; run the alert demo.

- [X] T025 [P] [US4] Write failing tests in `TESTS/test_kafka_lab_exporter.py` with the fake admin client for every metric,
  label and "Absent when" rule of contracts/metrics.md (absent, never 0; lag of a stopped group keeps being reported;
  `broker_up` 0 when metadata fails)
- [X] T026 [P] [US4] Write failing tests in `TESTS/test_kafka_monitoring.py`: the override adds one service and the two
  mounts and leaves no published port; `prometheus.yml` has `scrape_config_files`; `prometheus/kafka-lab.yml` has job
  `kafka-lab` on port 9109; `kafka-lab.json` is titled "Kafka lab", uses only contracts/metrics.md metrics, and shows
  publish rate, lag per partition, members, broker up, offline and under-replicated; the metric names of both
  `retail-core.json` and `kafka-lab.json` (with `up`) equal the rows of `docs/kafka/monitoring.md`; the guide and
  `monitoring.md` name the title "Kafka lab"; the `Makefile` has `f21-monitoring` and `f21-monitoring-down`
- [X] T027 [US4] Implement `LOCAL/exporters/kafka_lab_exporter.py` per contracts/metrics.md and research R6 (background
  measure every 5 s, `:9109/metrics`, broker at `host.docker.internal:${KAFKA_DOCKER_PORT:-9094}`), until T025 passes
- [X] T028 [US4] Create `LOCAL/compose.kafka-lab.yml` (service `kafka-lab-exporter`, `build: ./exporters`, script mounted
  read-only, own `command`, `extra_hosts`; mounts `./prometheus/kafka-lab.yml` into `/etc/prometheus/scrape.d/`) and
  `LOCAL/prometheus/kafka-lab.yml`; add `scrape_config_files: ["/etc/prometheus/scrape.d/*.yml"]` to
  `LOCAL/prometheus/prometheus.yml` (research R6)
- [X] T029 [P] [US4] Create `LOCAL/dashboards/kafka-lab.json` (research R7; uid `kafka-lab`, datasource uid `prometheus`,
  `noValue` on each panel; publish rate as in contracts/metrics.md)
- [X] T030 [US4] Add to `Makefile` `f21-monitoring` (`docker compose -f LOCAL/compose.yml -f LOCAL/compose.kafka-lab.yml
  up -d --build`) and `f21-monitoring-down` (`docker compose -f LOCAL/compose.yml up -d --remove-orphans`), with a comment
  that `make f13b-up` replaces the override
- [X] T031 [US4] Write `docs/kafka/monitoring.md`: one table row per metric of both dashboards with meaning and normal
  value, the 300 s reason (research R10), where the "Kafka lab" dashboard is, that no alert is added, what a multi-broker
  cluster would show, and thresholds are this demo's. Add the monitoring section and links to `docs/kafka/README.md`, and
  a short section pointing to the lab in `LOCAL/README.md` without changing its existing table or threshold sentence,
  until T026 passes
- [X] T032 [US4] Run quickstart.md step 5: `promtool check config` with `prom/prometheus:v3.5.0` with and without the
  scrape file; `make f21-monitoring`; watch both `WAIT=1` drills; compare each `retail_kafka_*` value with
  `kafka-consumer-groups --describe` and `kafka-topics --describe` (the fakes do not prove the real field names); then
  `make f12-local` and `make f13-alert-demo` (about 10 minutes): fires, reaches the receiver, resolves; then
  `make f21-monitoring-down` and check the core targets are as before

**Checkpoint**: every new panel shows data during the drills and the F13 alert still works.

---

## Phase 7: Polish and cross-cutting

- [X] T033 [P] Update the F21 entry and table row of `docs/plan.md` where delivery differs (second dashboard, no new alert
  rule, lab exporter); update `docs/workflow.md` only if something it says changed, otherwise leave it (FR-026)
- [X] T034 [P] Add to `CLAUDE.md` a command line and an architecture bullet for F21 (files, make targets, local only,
  `NOT RUN` items), and in `contracts/events/retail.sales.line.v1.md` note the practice consumer and replay as readers and
  writers of the topic that are outside the data path and add no lineage step (its "When to update" rule)
- [X] T035 Add to `TESTS/test_kafka_guide.py` a test that every relative link in `docs/kafka/**/*.md` resolves; then run
  `pytest tests/kafka_onboarding tests/observability tests/lineage`, `ruff check .`, `sqlfluff lint src` and
  `pytest --cov --cov-fail-under=80`; all pass with no existing test edited
- [X] T036 Run quickstart.md steps 2 and 6: the new compose on a stack started from `dbianco` adds the topic and keeps
  records (FR-012); on a clean stack `scripts/run_adapter_local.sh`, `make f12-local`, `make f12-reconcile`, `make f12-it`
  give the same result as on `dbianco` (SC-006)
- [X] T037 Write `FEATURE/gates.md`: each local check with date and `PASS` or `FAIL` as observed; `NOT RUN` for Confluent
  Cloud, a client cluster and a Linux Docker engine, with what each needs (constitution I)

---

## Dependencies and execution order

- Phase 1 → Phase 2 → US2 → US1 → US3 → US4 → Polish.
- US2 needs only Phases 1 and 2. US1 needs US2 (it runs the consumer). US3 needs US2. US4 needs US3 for its live check
  (the drills are its stimulus); T025 to T030 need only Phase 2.
- T014 links runbooks written in T022 and T023; T035 checks the links.
- Tasks sharing `scripts/kafka_drill.py` (T017 to T019), `Makefile` (T020, T030) and `docs/kafka/README.md` (T010, T013,
  T014, T031) run one after another.

## Parallel examples

- Setup and foundational: T001, T002; then T003, T004.
- US2: T006 and T007 together; then T008 and T009.
- US1: none (one file).
- US3: T022 can be written while nothing else edits the runbooks, after T020 has produced the real log lines.
- US4: T025 and T026 together; T029 alongside T027 and T028.
- Polish: T033 and T034.

## Implementation strategy

**MVP**: Phases 1 to 3 (dead-letter and replay, checked on the real broker). Then the guide (US1), which covers agenda
topics 1, 2 and 6; then drills and runbooks (topics 4 and 5); then monitoring (topic 3). Each phase ends at a checkpoint
that can be validated alone. Commits follow `docs/workflow.md`.
