# Review — specify — 2026-12-29

verdict: PASS
round: 2

## Summary
The spec covers every point of the F21 entry, including the logs item that was missing in round 1; four warnings remain to settle during planning.

## Findings
- category: coverage
  severity: warn
  detail: FR-025 requires automated tests that "every runbook names an existing drill command", and F21 says "every runbook names the drill that reproduces its symptom", but FR-021 says the alert's runbook "names the existing alert demo, because a stuck practice consumer does not raise that alert" (SC-003 counts "one alert, four drills"). As written, the FR-025 test would fail on the alert runbook. Reword FR-025 to "an existing drill or alert demo command".
- category: gaps
  severity: warn
  detail: US3 scenario 3 says "the Registry is stopped, then a practice consumer is started and records are published". The F11 adapter checks the Registry before publishing (RegistryPreflight) and its serializer needs it, and FR-023 forbids changing F11, so it cannot be the publisher at that point. Planning must either publish the records before the stop (an unread backlog) or publish with something that does not need the Registry, and adjust the scenario to match.
- category: gaps
  severity: warn
  detail: The starting state of a drill is still not defined. The poison message drill leaves bad records on the source topic, and by US2 scenario 1 a consumer with dead-lettering off stops at one, so a later drill whose group has not passed that offset would block, against SC-002 ("on a fresh stack and on a second run"). The edge case "Each drill states what it leaves and how to return to a clean state" does not say where a drill's consumer group starts reading (for example, at the end of the topic).
- category: leakage
  severity: warn
  detail: The spec names languages, tools, files and options, e.g. "scripts/kafka_group_consumer.py" (FR-006), "--pause-after" (FR-007), "--fail-on-decode" (FR-008), "make f21-<name>", "compose file" (FR-012), "Python 3.11+" and "JDK" (Assumptions). Not blocking because the F21 entry fixes most of them and checklists/requirements.md says why.

## Checklist
- Coverage of F21 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: FAIL
- No open gaps for next stage: PASS
