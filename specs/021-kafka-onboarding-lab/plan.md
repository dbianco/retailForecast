# Implementation Plan: Kafka Onboarding Lab

**Branch**: `feature/F21-kafka-onboarding-lab` | **Date**: 2026-12-29 | **Spec**: [spec.md](./spec.md)

## Summary

A local lab on the F11 and F13 stacks: a guide, a practice consumer with a dead-letter topic, a replay command, four
drills with committed expected output, extra monitoring and five runbooks. Everything new is added beside the existing
code. F11 changes only by one topic in its compose file, F12 is not touched, and the F13 monitoring additions come from
a compose override and a second dashboard, so existing F13 tests pass unchanged ([research.md](./research.md) R6, R7).

## Technical Context

**Language/Version**: Python 3.11+ (lab scripts and exporter; lint target stays py39). No Java change.

**Primary Dependencies**: `confluent-kafka[avro,schemaregistry]==2.16.2` (already pinned), `prometheus-client==0.27.0`,
`stream_decode_lib.Decoder` from F12 (imported, not changed), Docker images already used by F11 and F13.

**Storage**: Kafka topics only. New topic `retail.sales.line.v1.dlq` (1 partition). Logs and actual drill output under
`tmp/kafka_lab/` (gitignored).

**Testing**: pytest with fake Kafka clients in `tests/kafka_onboarding/`; `promtool check config`; the drills themselves
against the live stack ([quickstart.md](./quickstart.md)).

**Target Platform**: macOS with Docker Desktop. Linux engines not tested (as F13).

**Project Type**: command-line scripts, configuration and documentation.

**Performance Goals**: none. A drill ends within about two minutes, waiting time excluded.

**Constraints**: lab scripts connect to `127.0.0.1` only; no record key or value and no credential in any log;
drill output deterministic; no existing data path depends on the new code.

**Scale/Scope**: 4 drills, 5 runbooks, 1 guide, tens of records per drill.

## Constitution Check

| Principle | Result |
| --- | --- |
| I. Say what was verified | PASS. Confluent Cloud, client cluster and Linux are `NOT RUN` in `gates.md`; documents say the thresholds are this demo's. |
| II. No resource chosen for someone else | PASS. No profile, workspace or account; scripts ignore `.env` and `KAFKA_BOOTSTRAP_SERVERS`. |
| III. Tests keep code and text honest | PASS. Runbook commands, metric table, expected files and the topic are tied to code by tests; Kafka client answers are checked on the real broker in the quickstart. |
| IV. Runs on Free Edition or says why not | PASS. Purely local; no workspace part. |
| V. Reviewed, history kept | PASS. Normal SDLC on a branch from `dbianco`. |
| Constraints (English, money, dirty data) | PASS. |

Re-check after design: unchanged, all PASS. No violation to justify.

## Project Structure

### Documentation (this feature)

```text
specs/021-kafka-onboarding-lab/
├── plan.md, research.md, data-model.md, quickstart.md
├── contracts/  (commands.md, dead-letter.md, metrics.md, drills.md)
└── tasks.md    (/speckit-tasks)
```

### Source Code (repository root)

```text
scripts/
├── kafka_lab_lib.py            # local settings, dead-letter headers, replay selection, output normalization
├── kafka_group_consumer.py     # practice consumer
├── kafka_dlq_replay.py         # replay command
└── kafka_drill.py              # the four drills
requirements-kafka-lab.txt      # what the three commands need (no Spark)
docker-compose.kafka.yml        # create-topics also creates the dead-letter topic
Makefile                        # f21-* targets
observability/local/
├── compose.kafka-lab.yml       # override: lab exporter and its scrape job
├── exporters/kafka_lab_exporter.py
├── prometheus/kafka-lab.yml    # scrape job, mounted only by the override
├── prometheus/prometheus.yml   # one added key: scrape_config_files
├── dashboards/kafka-lab.json
└── README.md                   # one section pointing to the lab
docs/kafka/
├── README.md, monitoring.md
├── drills/<name>.expected.txt
└── runbooks/README.md, stream-lag-alert.md, stuck-consumer.md, poison-message.md,
             registry-down.md, broker-restart.md
docs/plan.md, docs/workflow.md, CLAUDE.md
tests/kafka_onboarding/test_kafka_*.py
```

**Structure Decision**: scripts follow the existing `scripts/` and F13 exporter layout; both folders are already on the
pytest path, so `pyproject.toml` does not change.

## Implementation order

1. Topic, `kafka_lab_lib.py`, practice consumer, replay (stories 2 and the base of 1).
2. Drills and expected output, then runbooks (story 3).
3. Guide (story 1; written after the commands exist so each one is run).
4. Exporter, override, dashboard, monitoring document (story 4).
5. Run the quickstart on a fresh stack, write `gates.md`.

## Complexity Tracking

None.

## Readings of the spec to confirm at review

- FR-018 "the F13 dashboard": the panels go on a second dashboard of the F13 Grafana, because an F13 test fixes the panel
  list of `retail-core.json` and SC-006 requires F13 tests to pass unchanged. The F21 entry's wording "add to the F13
  dashboard" is met in that sense only.
- Publish rate: the new dashboard derives it from broker end offsets (a new metric in `contracts/metrics.md`), so it moves
  during the drills; the adapter's counter stays on `retail-core.json`. The guide and `monitoring.md` say where the second
  dashboard is.
- FR-025 "names an existing drill command": the alert runbook names `make f13-alert-demo` (FR-021), so the test accepts
  a drill or the alert demo.
