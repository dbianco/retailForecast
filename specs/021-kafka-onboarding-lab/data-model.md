# Data Model: Kafka Onboarding Lab

No database. The entities are records, group state and files.

## Sales line event (existing, unchanged)

Topic `retail.sales.line.v1`, 6 partitions, key `basket_id`, value in Registry wire format
(`contracts/events/retail.sales.line.v1.avsc`). Lab records use `basket_id` values starting `LAB-`, so they can be told
apart in the F12 local table. A replayed record adds the header `dlq.replay.of`.

## Dead-letter record

Topic `retail.sales.line.v1.dlq`, 1 partition. Key and value are the original bytes. Headers in
[contracts/dead-letter.md](./contracts/dead-letter.md). Identity: original topic, partition and offset.

States: `dead-lettered` → `replayed` (a source record carries `dlq.replay.of` for it). A replayed record that is still
bad becomes a new dead-letter record with its own new coordinates.

## Practice consumer group

`retail-practice`: committed offset and lag per partition, active members.

| State | Members | Lag on the dashboard |
| --- | --- | --- |
| never existed | 0 | absent |
| running | 1 or more | current |
| stuck | 1 or more | grows |
| stopped | 0 | kept and grows |

Invariant: an offset is committed only after its record was processed or its dead-letter copy was acknowledged.

## Drill

Name, make target, steps, expected-output file `docs/kafka/drills/<name>.expected.txt`, runbook. Actual output goes to
`tmp/kafka_lab/<name>.actual.txt`.

## Runbook

Sections `Symptom`, `Checks`, `Logs`, `Fix`, `Escalate`, `Reproduce`, `Leaves behind`. `Reproduce` names one `make`
target that exists in the Makefile.
