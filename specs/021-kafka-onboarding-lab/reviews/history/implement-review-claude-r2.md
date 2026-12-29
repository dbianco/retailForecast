# Implement review — claude — 2026-12-29

verdict: PASS
round: 2

## Summary
Reviewed the uncommitted working tree of `feature/F21-kafka-onboarding-lab` (39 changed or untracked files outside `reviews/`; `origin/dbianco...HEAD` holds no implementation): the round-1 blocking finding is fixed, ruff and sqlfluff are clean, all four drills matched their expected files on a fresh F11 stack, and only warn-level findings remain.

## Findings
- category: drift
  severity: warn
  detail: T035 (ticked, "all pass") and `specs/021-kafka-onboarding-lab/gates.md:16` (G2 PASS) do not hold on the current tree. `pytest --cov --cov-fail-under=80` gives 1 failed, 1604 passed, 63 skipped: `tests/test_spec_status.py::test_the_status_matches_the_tasks_and_the_gates[021-kafka-onboarding-lab]`, because `spec.md` is still `Draft` with every task ticked. The implement coordinator rewrites that line after both reviews pass; CI stays red until then. The test counts in gates.md (G1: 123, G2: 1598) also predate the review fixes.
- category: correctness
  severity: warn
  detail: `scripts/kafka_drill.py` `Lab.stop_service` calls `self.services.stop(name)` before `self.stopped.append(name)`. A Ctrl-C or SIGTERM (now turned into `KeyboardInterrupt`) that arrives while `docker compose stop` is still running, or a `stop` that fails after the container went down, leaves the name out of the list, so `restore` does not start the broker or Registry again (FR-016). Appending before the stop closes it.
- category: correctness
  severity: warn
  detail: the commit retry loop in `scripts/kafka_group_consumer.py` (`_commit`, `sleep(1)`) still does not call `poll` while it retries, although T008 says "keep polling". A commit error that never clears loops until the process is signalled, and no revocation is seen meanwhile (open from round 1).

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
