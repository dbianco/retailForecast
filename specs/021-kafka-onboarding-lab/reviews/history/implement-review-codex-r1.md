# Implement review — codex — 2026-12-29

verdict: ISSUES
round: 1

## Summary
Reviewed the uncommitted F21 implementation on `feature/F21-kafka-onboarding-lab` (40 implementation and prior review paths); the task set and contracts are mostly implemented, but `--pause-after` does not count successfully dead-lettered records.

## Findings
- category: correctness
  severity: blocking
  detail: `scripts/kafka_group_consumer.py:139-142` increments `processed` only for successfully decoded records. A successfully dead-lettered record is also processed, but the count remains unchanged, so `--pause-after N` can keep consuming and committing past N handled records when bad records are dead-lettered, contrary to T006 and the documented option behavior in `specs/021-kafka-onboarding-lab/contracts/commands.md`.
- category: test-coverage
  severity: warn
  detail: T006 calls for tests that SIGINT and SIGTERM leave the group and exit 0, but `tests/kafka_onboarding/test_kafka_group_consumer.py:144-151` only sets the stop event directly and does not exercise either signal handler in `main`.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: FAIL
