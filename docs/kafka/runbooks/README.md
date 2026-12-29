# Runbooks

Five runbooks for the Kafka onboarding lab. Each has symptom, checks, logs, fix, when to escalate, the command that
reproduces the symptom and what it leaves behind.

| Runbook | Reproduce |
| --- | --- |
| [Alert `retail_stream_lag_exceeds_5m`](stream-lag-alert.md) | `make f13-alert-demo` |
| [Stuck consumer](stuck-consumer.md) | `make f21-stuck-consumer` |
| [Poison message](poison-message.md) | `make f21-poison-message` |
| [Schema Registry down](registry-down.md) | `make f21-registry-down` |
| [Broker restart](broker-restart.md) | `make f21-broker-restart` |

## Who does what

The levels below are the duties for **this repository**. A client's support model may differ: ask (guide, questions 1 and 10).

| Level | Does | Escalates when |
| --- | --- | --- |
| L1 | Watches the dashboards and alerts, runs the **Checks** of a runbook, restarts a stopped consumer or service that a runbook names, writes the ticket | the **Fix** does not work, or the runbook says to escalate |
| L2 | Reads the logs, finds the failing component and record coordinates, applies the **Fix** including dead-letter and replay (with the agreed replay rights), restarts brokers and the Registry | the cause is in the producer, the schema, the broker's data or a design limit, or the same fault repeats |
| L3 | Changes producers, schemas, topic settings and the cluster, decides on offset resets, finds root causes and updates these runbooks | a vendor or platform team must act |

## Rules for every ticket

Identify a record by **topic, partition and offset**, never the key or value: they can hold personal data or credentials.
Do not paste payloads, tokens or `.env` content. The lab's own logs follow this rule and it is the rule to keep on a real
system.

## Escalation message

```text
Escalation message
To: <L2 or L3 on-call>            From: <name, level>
Component: <broker | Schema Registry | consumer group <name> | producer <name> | F12 stream>
Since: <time, timezone>           Impact: <what stopped, which topics, which consumers>
Symptom: <the alert or the observed lag/error, with the metric or command output>
Records: topic=<t> partition=<p> offset=<o>   (coordinates only, never key or value)
Checked: <runbook name and the checks done, with results>
Tried: <fix applied and its result>
Needs: <decision or action wanted, and by when>
```
