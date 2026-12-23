# Review — plan — 2026-12-23

verdict: PASS
round: 2

## Summary
Both round 1 blocking findings are fixed (the exit code is handed to the coordinator before the drain, and the Agent path has an offline drill and tests) and the round 1 warnings are addressed, leaving three small points for tasks.md.

## Findings
- category: gaps
  severity: warn
  detail: quickstart.md "Hosted path offline" step 1 (gate L8) gives "With the F11 stack up" as the only prerequisite, but it runs `make f13-backfill`, which first runs `alert_demo.py check-source` and fails unless the F13 Prometheus and lag exporter are up and have a sample (observability/local/README.md starts them before the backfill). Either add the F13 core to the prerequisites or run L8 through `scripts/run_adapter_local.sh` with the backfill settings.
- category: coherence
  severity: warn
  detail: L8 "needs no account" (research.md R2), but contracts/selection.md says `datadog` without `DD_API_KEY` exits 2 and starts nothing, and the plan's structure has scripts/run_adapter_local.sh "resolve and check the selection and ports". tasks.md should say that the wrapper checks only the setting's value and ports, not the key or site, so that the L8 command works with no account.
- category: gaps
  severity: warn
  detail: research.md R13 has the drill's stand-in take the name `host.docker.internal` on the internal network. If compose.ext-datadog.yml gives its services `extra_hosts: host.docker.internal:host-gateway`, as compose.yml does for the "Linux overrides as in F13", that entry wins over the network alias and the drill's scrape never reaches the stand-in. compose.drill.yml must reset it (compose merges overrides). The drill also reuses the service name `datadog-agent` and stops it at the end, so it would replace a running hosted Agent unless it uses its own project name.

## Checklist
- Coverage of F13b entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
