# Quickstart: validate the Kafka onboarding lab

Run from the repository root. Needs Docker and Python 3.11+; a JDK for the adapter; F12's prerequisites only for
step 6. For busy ports export `KAFKA_PORT` and `SCHEMA_REGISTRY_PORT` for every step.

## 0. Setup

```bash
pip install -r requirements-kafka-lab.txt
docker compose -f docker-compose.kafka.yml up -d --wait
```

## 1. Automated checks

```bash
pytest tests/kafka_onboarding tests/observability
ruff check .
pytest --cov --cov-fail-under=80
```

Expected: all pass, with no existing test edited.

## 2. Existing stack gets the topic (FR-012)

On a stack started from the base branch, run the new compose file with `up -d --wait`. Expected: `kafka-topics --list`
shows the dead-letter topic and the earlier topics keep their records.

## 3. Drills (SC-002, SC-004, SC-005, SC-008)

On a fresh stack run the four `make f21-…` targets, then all four again. Expected: eight matches. Also check that no
line in `tmp/kafka_lab/*.log` contains a record key or value.

## 4. Guide (SC-001)

Run `scripts/run_adapter_local.sh`, then every command in `docs/kafka/README.md`, from the top. Expected: each shows
what the guide says; the practice group is listed and the F12 stream is not.

## 5. Monitoring (SC-007, FR-020)

```bash
cp observability/local/.env.example observability/local/.env   # two passwords
make f21-monitoring
WAIT=1 make f21-stuck-consumer        # watch lag rise, press Enter, watch it fall
WAIT=1 make f21-broker-restart        # broker up 1, 0, 1
```

Also compare each `retail_kafka_*` value in Prometheus with `kafka-consumer-groups --describe` and
`kafka-topics --describe` on this first real run. Then `make f12-local` and `make f13-alert-demo`: the alert fires,
reaches the receiver and resolves.

## 6. F12 unchanged (SC-006)

On a clean stack: `scripts/run_adapter_local.sh`, `make f12-local`, `make f12-reconcile`, `make f12-it`. Expected: the
same result as on the base branch.

## Not run

Confluent Cloud, a client cluster, a Linux Docker engine. Record them as `NOT RUN` in `gates.md`.
