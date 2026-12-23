# Review — tasks — 2026-12-23

verdict: PASS
round: 1

## Summary
The tasks cover the F13b entry with its recorded departures, follow the plan's design and order, and settle all three plan-review warnings (W1 to W3), leaving two small points.

## Findings
- category: coverage
  severity: warn
  detail: No automated test or gate run covers the `bootRun` wiring of T011 and T023. spec.md Edge Cases ("A required download for instrumentation is missing or does not match its expected checksum: the run stops with a clear message before publishing") and contracts/telemetry.md "Before publishing" are implemented by T023 but never exercised, and T023's "In `none` nothing is downloaded or set" (FR-002) is only partly seen by L7, which checks services and the dashboard. Add a manual check to T026 or T034 (wrong pinned checksum fails with the file and expected value; a `none` run adds no agent, no log file and no `build/agents/` download).
- category: coherence
  severity: warn
  detail: T047 tells the README to say that `datadog` sends "container metrics" off the machine (from plan.md "Risks"), but T031 and contracts/hosted.md "Services" give `datadog-agent` only the two keys and site, the metrics port and the log folder, with no container-runtime socket, so it is not clear the Agent can collect any. Have T035 note what the Agent actually collects (including whether it starts without a configured hostname) and word T047 from that.

## Checklist
- Coverage of F13b entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
