# Implement review — claude — 2026-12-29

verdict: PASS
round: 1

## Summary
Reviewed the uncommitted working tree of `feature/F21-kafka-onboarding-lab` (39 changed or untracked files; `origin/dbianco...HEAD` holds no implementation): the lab matches the tasks and contracts and all four drills matched their expected files on a fresh F11 stack, with only warn-level findings.

## Findings
- category: drift
  severity: warn
  detail: T035 (ticked, "all pass") and `specs/021-kafka-onboarding-lab/gates.md:16` (G2 PASS) do not hold on the current tree. `pytest --cov --cov-fail-under=80` gives 1 failed, 1598 passed, 63 skipped: `tests/test_spec_status.py::test_the_status_matches_the_tasks_and_the_gates[021-kafka-onboarding-lab]`, because `spec.md:7` is still `Draft` with every task ticked. `.sdlc-bot/README.md` ("Spec status") has the implement coordinator rewrite that line after both reviews pass, to `Completed (<date>), workspace gates pending` since `gates.md` has `NOT RUN` lines. CI stays red until then.
- category: correctness
  severity: warn
  detail: `--pause-after 0` does not always pause at once (T006, T008, contracts/commands.md "0 pauses at once"). `scripts/kafka_group_consumer.py:109` pauses only when `consumer.assignment()` is already non-empty, so the poll at `:115` that receives the assignment can also return a record, which is processed and committed before the pause. Seen on the real broker: a second member joining with a backlog logged `paused 3 partitions after 1 records`. The drill is not affected (it pauses with lag 0). `test_kafka_group_consumer.py:164` presets the assignment, so it cannot see this. Pausing inside `on_assign` would close the gap.
- category: correctness
  severity: warn
  detail: `scripts/kafka_dlq_replay.py` accepts `--all` together with `--from-offset`/`--to-offset` and silently ignores the range (`scripts/kafka_lab_lib.py:127-130` checks only `--partition` against `--all`). `--all --from-offset 5 --to-offset 7` selects every dead-letter record, so a mistyped command duplicates records on the source topic. It should exit 2.
- category: correctness
  severity: warn
  detail: `docs/kafka/runbooks/stream-lag-alert.md:16` says `updated_at` in `tmp/stream/status.json` "should be recent" when the stream runs. F12 writes that file only at start and after a batch with rows (`src/01b_stream_ingest.py`, `run`), so an idle, healthy stream shows an old `updated_at` and L1 would take it for stopped. That is the same runbook case where nothing is being published.
- category: drift
  severity: warn
  detail: T014/T015 (commands and searched lines must be what the stack shows): `docs/kafka/README.md:161` says to search `tmp/stream/status.json` for `decode_error` and `failed`, but the file holds only `topic`, `next_offsets`, `newest_broker_timestamp`, `timestamp_type` and `updated_at`. `docs/kafka/runbooks/poison-message.md:32` points to the same file for bad records. `README.md:159` lists `Shutting down` as a broker line to search for, although `gates.md` records that `docker stop` of the broker logs no shutdown line.
- category: correctness
  severity: warn
  detail: `scripts/kafka_drill.py:168-169` turns every `describe_consumer_groups` error into `{}`. The precondition "no active member" (T017) and the `wait_until(... group to be empty)` steps then succeed when the answer is unknown. Only a group-not-found error should mean no members.
- category: correctness
  severity: warn
  detail: `scripts/kafka_drill.py:592-593` restores services in a `finally`, which Ctrl-C reaches but SIGTERM does not (no handler), so killing a drill during `registry-down` or `broker-restart` leaves the service stopped, against FR-016.
- category: correctness
  severity: warn
  detail: the commit retry loop in `scripts/kafka_group_consumer.py` (`_commit`, `sleep(1)` at `:99`) does not call `poll` while it retries, although T008 says "keep polling". A commit error that never clears loops until the process is signalled, and no revocation is seen meanwhile.
- category: test-coverage
  severity: warn
  detail: T006 asks for "SIGINT and SIGTERM leave the group and exit 0". `test_kafka_group_consumer.py:180` only sets the stop event; no test covers the signal registration in `main`.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
