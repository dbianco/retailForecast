# Review — tasks — 2026-12-29

verdict: PASS
round: 1

## Summary
The tasks cover the F21 entry, follow the spec and design artifacts and close the three plan-stage warnings, with three warnings on checks that the task list leaves incomplete.

## Findings
- category: coverage
  severity: warn
  detail: SC-008 says that "for each of the five runbooks, the walker finds the log line that identifies the failure using the stated command", but T024 follows only "the four drill runbooks". T023 writes `stream-lag-alert.md` and T032 runs `make f13-alert-demo` without following that runbook's checks, log command or fix, so the fifth runbook is never tried on the stack (also SC-001, FR-004). Extend T032 to follow it while the alert is firing.
- category: coverage
  severity: warn
  detail: US1 scenario 3 starts from "the practice consumer and the F12 stream have both read the topic" and expects only the practice group to be listed. T015 runs `scripts/run_adapter_local.sh` and then the guide's commands, without requiring that the practice consumer and `make f12-local` have both read the topic before the groups are listed, so the claim that the stream is not listed can be "confirmed" with the stream never started. Say so in T015.
- category: coverage
  severity: warn
  detail: FR-027 says "The guide and every runbook MUST say where the logs of each component are (adapter, practice consumer, broker, Schema Registry, F12 local stream)". T014 puts the full table in the guide, while T022 and T023 ask each runbook for "logs (component, command, the line to search for)", which reads as the failing component only, and T021 tests only that the section exists. Have each runbook's Logs section link the guide's logs table, and let T021 check the link.

## Checklist
- Coverage of F21 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
