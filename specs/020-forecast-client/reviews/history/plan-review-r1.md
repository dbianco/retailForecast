# Review — plan — 2026-12-23

verdict: PASS
round: 1

## Summary
The plan and its design artifacts cover every point of the F14b entry, settle the five specify warnings and rest on claims about the current code that hold where checked, with a few small defects for the tasks stage to absorb.

## Findings
- category: coherence
  severity: warn
  detail: research.md R7 says the Java client tests read tests/fixtures/forecast_endpoint_contract.json and that "The adapter's Gradle test declares it as an input". The client tests are in the new module :pos-adapter:forecast-client (plan.md, Project Structure; R12), which has its own test task. The input (and workingDir = rootDir) must be declared there, or a fixture change can leave the client tests up to date and not rerun locally.
- category: coverage
  severity: warn
  detail: plan.md "Project Structure" lists the adapter changes under src/main/java only. Settings reach AdapterProperties through the mapping in adapters/pos-adapter/src/main/resources/application.yml, so ADAPTER_ENRICH_FORECAST, KAFKA_TOPIC_FORECAST, FORECAST_ENDPOINT_URL and FORECAST_ENDPOINT_TOKEN (contracts/configuration.md) need entries there. Without them the switch is never read. tasks.md must include that file.
- category: coherence
  severity: warn
  detail: plan.md "Technical Context" says "Python 3.9+ (stand-in, demo)" and pins streamlit 1.69.0. The installed streamlit 1.69.0 metadata says "Requires-Python >=3.11", and the README sets up python3.11. State 3.11 for the demo. quickstart.md section B also has no install step for the stand-in's and demo's packages (only section A installs requirements-dev.txt), which SC-003 depends on.
- category: gaps
  severity: warn
  detail: contracts/configuration.md puts the drain ("15 s for lines and 8 s for enriched events") inside the coordinator's 28 s. It does not count a send that is blocked when the stop arrives (max.block.ms is 10 s for each producer), so with a broken broker the worst case is above 28 s and the 30 s limit. Also, the draining loop in BackfillRunner waits for the line publisher only; say whether it waits for the enriched producer too, or a slow broker leaves enriched events only the 8 s of close and the run exits 1.
- category: gaps
  severity: warn
  detail: contracts/demo-screen.md makes "One attempt, 60 s timeout" and lists no case for 429, 5xx, a timeout on a reachable endpoint, or another 400 or 404. spec.md says a cold start "is waited for and retried, not counted as a failure at once"; FR-007 places the retry in the client, so say that the demo deliberately does not retry, and what it shows for those replies.

## Checklist
- Coverage of F14b entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
