# Contract: drills

Preconditions for all: broker and Registry healthy, `retail-practice` has no active member and no lag, no other producer is
publishing (the source topic's end offsets are the same 3 s apart). Otherwise exit 2 with what to stop, start or consume.
A group that never committed gets the end offsets committed first (research R4). Each drill ends with the services as it
found them, lab consumers stopped.

| Drill | Steps | Proves | Leaves behind |
| --- | --- | --- | --- |
| `stuck-consumer` | start `lab-a`, add `lab-b` (rebalance 3+3), stop `lab-b`; restart `lab-a` with `--pause-after 0`; publish 5 per partition; show lag; restart healthy; lag 0 | rebalance, lag, fix | 30 valid records |
| `poison-message` | on partition 2 publish 3 good, 1 truncated, 2 good; consume without dead-lettering twice; consume with it; replay that offset; compare bytes; consume again | block, dead-letter, byte equality, replay of a still-bad record | 5 good and 2 bad records on the source, 2 on the dead-letter topic |
| `registry-down` | serialize; stop the Registry; start a consumer; publish 6; consumer exits with `RegistryError`; dead-letter count unchanged; start the Registry; consume all 6 | outage is not a bad record | 6 valid records |
| `broker-restart` | start a consumer; publish 30; stop the broker; attempt 30 (none acknowledged); start; publish 30; consumer has exactly the 60 acknowledged | outage visible, no acknowledged record lost | 60 valid records |

## Output

One line per observation, for example `lag partition=2 value=3`, `dead-letter reason="corrupt payload"`, and at least
one `log <component>: …` line that identifies the failure, with times, offsets, ids and ports replaced by placeholders.
On mismatch the drill prints the difference and exits 1.

Clean state: `docker compose -f docker-compose.kafka.yml down -v`, `up -d --wait`, then `make f12-reset` if F12 has run.
This deletes all local topics.
