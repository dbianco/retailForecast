# Review — specify — 2026-12-29

verdict: ISSUES
round: 1

## Summary
The spec covers almost all of the F21 entry, but it drops logs from the L2/L3 troubleshooting topic; the other findings are warnings to settle before or during planning.

## Findings
- category: coverage
  severity: blocking
  detail: F21 "Why" lists agenda topic 4 as "L2/L3 troubleshooting (logs, stuck consumers, dead-letter queues)" and requires each of the six topics to be followable end to end. The spec's introduction shortens it to "(4) L2/L3 troubleshooting", and no story, requirement, success criterion or edge case mentions logs. FR-021 asks for "symptom, checks, fix, when to escalate" but never where the broker, Schema Registry, practice consumer, adapter or stream logs are or what to look for in them, so planning can drop the item and still meet the spec. Add a requirement (guide section and runbook checks) and an acceptance scenario for reading the logs.
- category: gaps
  severity: warn
  detail: FR-013 ("republish dead-letter records to the source topic") does not say which records, all or a selection, or whether already replayed ones are skipped. The dead-letter topic keeps records from earlier runs, so the reported count and drill output can differ on a second run, against SC-002 and the edge case "Rerunning a drill. It produces the same expected output on a second run". The committed offsets of the practice group and the earlier bad records on the source topic have the same effect. Define replay selection and the starting state of a drill.
- category: gaps
  severity: warn
  detail: The edge case "Registry unavailable" says a consumer holding the schema "may keep decoding", while US3 scenario 3 expects "the failure is visible" and "after the Registry is back the unread records are consumed", and FR-015 compares committed output. The drill needs one defined behaviour (for example a consumer started during the outage) to be deterministic.
- category: gaps
  severity: warn
  detail: The edge case "Practice consumer not running. Its lag is absent on the dashboard" does not separate a group that never ran from a stopped group with committed offsets. For the second, lag keeps growing and is what support needs to see; hiding it would weaken US4 scenario 1 and the stuck consumer runbook.
- category: leakage
  severity: warn
  detail: The spec names languages, tools, files and options, e.g. "`scripts/kafka_group_consumer.py`" (FR-006), "`--pause-after`", "`--fail-on-decode`", "`make f21-<name>`", "compose file" (FR-012), "Python 3.11+, Docker, JDK" (Assumptions). Not blocking because the F21 entry fixes most of them and the checklist notes say why.

## Checklist
- Coverage of F21 entry: FAIL
- Coherence with prior artifacts: n/a
- No implementation detail in spec: FAIL
- No open gaps for next stage: PASS
