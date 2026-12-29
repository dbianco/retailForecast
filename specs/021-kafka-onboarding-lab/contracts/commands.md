# Contract: commands

All connect to `127.0.0.1:${KAFKA_PORT:-9092}` and `http://127.0.0.1:${SCHEMA_REGISTRY_PORT:-8081}`. They do not read
`.env`, `KAFKA_BOOTSTRAP_SERVERS` or any key, so they cannot reach a cloud cluster.

Exit codes for all: 0 done, 1 data, delivery or connection failure (or drill output mismatch), 2 configuration or
precondition.

## `python scripts/kafka_group_consumer.py`

| Option | Meaning |
| --- | --- |
| `--group` | default `retail-practice` |
| `--client-id` | default `lab-a` |
| `--from earliest\|latest` | start for a group with no committed offset; default `earliest` |
| `--fail-on-decode` | send an undecodable record to the dead-letter topic and go on |
| `--pause-after N` | after N processed records, pause the partitions and keep polling; 0 pauses at once |
| `--idle-exit S` | exit 0 after S seconds with nothing to read |

Without `--fail-on-decode`, a bad record ends the process with exit 1, naming partition and offset. A `RegistryError`
ends it with exit 1 in both modes; nothing is dead-lettered. SIGINT and SIGTERM leave the group and exit 0.

Log lines (stderr, and `tmp/kafka_lab/consumer-<client-id>.log`): assignment, revocation, pause, dead-letter written,
stop reason, broker errors. Records appear as `topic=… partition=… offset=…` only.

## `python scripts/kafka_dlq_replay.py`

`--all`, or `--partition P --from-offset A --to-offset B` (original coordinates, inclusive). One of the two is required.
`--again` includes records replayed before. Prints `replayed=N skipped=M`.

## Make targets

| Target | Does |
| --- | --- |
| `f21-stuck-consumer`, `f21-poison-message`, `f21-registry-down`, `f21-broker-restart` | run a drill and compare its output; `WAIT=1` waits for Enter before the fix |
| `f21-monitoring` | F13 core stack plus the override |
| `f21-monitoring-down` | the core stack without the override |

The override is for the core stack. `make f13b-up` replaces it (it removes orphan services).
