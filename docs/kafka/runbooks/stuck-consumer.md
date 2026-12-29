# Runbook: stuck consumer

A consumer group has lag that keeps growing. Commands run from the repository root; `kcmd` is the alias of the
[guide](../README.md#setup) (`docker compose -f docker-compose.kafka.yml exec -T kafka`).

## Symptom

`retail_kafka_group_lag` of `retail-practice` rises on the **Kafka lab** dashboard, or `kafka-consumer-groups --describe`
shows `LAG` growing and `CURRENT-OFFSET` not moving. Three states look different:

| State | Members | What you see |
| --- | --- | --- |
| Never existed | none | the group is not in `--list`; the dashboard shows no lag (absent, never 0) |
| Stopped | none | the group is listed, `--describe` says "no active members", lag keeps growing and stays on the dashboard |
| Stuck | one or more | members and `CONSUMER-ID` present, lag grows |

## Checks

1. Is the group known? `kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --list`
2. Lag and members per partition: `kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --describe --group retail-practice`.
   Lag growing with a `CONSUMER-ID` is a stuck member. A `-` in `CONSUMER-ID` is a stopped group.
3. Is the broker healthy and is the topic still receiving data? `kcmd kafka-get-offsets --bootstrap-server kafka:29092 --topic retail.sales.line.v1` twice, a minute apart.
4. Did the group rebalance recently (see Logs)? Repeated rebalances mean members are being evicted.

## Logs

| Component | Command | Line that names the cause |
| --- | --- | --- |
| Practice consumer | `tail -n 30 tmp/kafka_lab/consumer-lab-a.log` | `paused 6 partitions after 0 records, still polling`: the member is alive and reads nothing. A last line `stopping:` means it stopped. |
| Broker | `docker compose -f docker-compose.kafka.yml logs --since 10m kafka \| grep "Preparing to rebalance group retail-practice"` | `Preparing to rebalance group retail-practice in state PreparingRebalance with old generation N`, with the reason (a member added or removed) |

Logs name records by topic, partition and offset only. Do not look for or paste record values.

## Fix

Restart the consumer so it polls again, and check that lag goes down:

```bash
# stop the stuck process (Ctrl-C or kill it), then:
python scripts/kafka_group_consumer.py --client-id lab-a
kcmd kafka-consumer-groups --bootstrap-server kafka:29092 --describe --group retail-practice   # LAG falls to 0
```

On a real system restart the application instance and find out why it stopped polling (a blocked thread, a slow
downstream call) before it happens again. Do not reset the group's offsets to clear lag: that skips records and needs the
client's approval.

## Escalate

To L2 when lag does not fall within a few minutes of the restart. To L3 when rebalances repeat without anyone starting or
stopping a member, when the broker logs errors for the group coordinator, or when more than one group is affected.

## Reproduce

```bash
make f21-stuck-consumer          # add WAIT=1 to pause before the fix and watch the dashboard
```

It shows the rebalance (three partitions each for `lab-a` and `lab-b`), pauses `lab-a`, publishes 5 records per partition,
shows lag 5 on each and then restarts a healthy consumer.

## Leaves behind

30 valid records on `retail.sales.line.v1` (they show in F12's local table and reconciliation). Clean state, which deletes
**all** local topics: `docker compose -f docker-compose.kafka.yml down -v`, then `docker compose -f docker-compose.kafka.yml up -d --wait`, then `make f12-reset` if F12 has run.
