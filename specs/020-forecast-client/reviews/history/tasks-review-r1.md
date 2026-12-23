# Review — tasks — 2026-12-23

verdict: PASS
round: 1

## Summary
The tasks cover the F14b entry, the spec's requirements and the five plan warnings, and both choices beyond the design documents are sound, with a few ordering and walkthrough defects to absorb during implementation.

## Findings
- category: coherence
  severity: warn
  detail: Concurrent close (W4, T023) is accepted and needed. Sequential closes give a worst case of 10 s (one blocked send) + 15 s + 8 s = 33 s, above the 28 s of ShutdownCoordinator; concurrent gives 10 + 15 = 25 s. contracts/configuration.md ("15 s for lines and 8 s for enriched events, inside the coordinator's 28 s") does not forbid it, and T023 states what to build. Two details for T023: its test must await the "both closes started" latch with a time limit, or a sequential implementation hangs the test run instead of failing it; and the 25 s does not count a first enriched send blocked in the registry (T015, 5 s connect and 5 s read on top of max.block.ms), an unlikely case because the line send precedes it.
- category: coverage
  severity: warn
  detail: The demo's single attempt with no retry (W5, T030, T031) is accepted. FR-007 and its retry sit under "Forecast client", the demo is a separate Python form, the 60 s timeout still waits for a cold start, and each temporary failure tells the user to submit again. It does narrow the spec edge case "it is waited for and retried", and only tasks.md says so. T036 or T037 should state in the README that the demo does not retry.
- category: coherence
  severity: warn
  detail: T013 and T014 are adapter tests of classes and runner behaviour that exist only after T018 and T022. Java compiles the whole test source set, so from the moment they are written "T016 passes" (T017) and "T019 passes" (T020) cannot be checked, nor can any other adapter test. Write each just before its implementation (T014 before T022), or add the signatures as stubs first.
- category: gaps
  severity: warn
  detail: FR-016 says the demo runs offline against the stand-in by default, but the settings order (environment, then root .env, T028) means a walker who did F14 has FORECAST_ENDPOINT_URL in .env pointing at the workspace (README "Scoring the forecast from outside Databricks"). quickstart.md B4 runs "streamlit run apps/forecast_demo/app.py" with no override, so it would call the real endpoint and show no stand-in warning. T037 should set FORECAST_ENDPOINT_URL=http://127.0.0.1:8077/invocations on the stand-in walkthrough command, in the README and in quickstart B4.
- category: coverage
  severity: warn
  detail: docs/plan.md "Entitlement smoke test as T001 of every Track B PRD" says each Track B tasks.md MUST start with a Free Edition smoke test. T001 here is a requirements file and tasks.md does not say why. The list has no F14b entry and no workspace is available, so nothing could run; gates W1 to W4 and C1 (T035) stand in for it. Say so in tasks.md or gates.md and record it NOT RUN.

## Checklist
- Coverage of F14b entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
