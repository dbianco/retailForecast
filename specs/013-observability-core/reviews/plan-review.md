# Review — plan — 2026-12-22

verdict: PASS

## Summary
The plan covers the F13 entry and the spec, with its deviations recorded; the warnings are points to settle in tasks.

## Findings
- category: coherence
  severity: warn
  detail: Under "Demo", the local `make f13-backfill` runs the adapter with `ADAPTER_ENV_FILE=/dev/null`, "so the Spring profile skips the root `.env` entirely". That also drops `ADAPTER_METRICS_PORT`, `ADAPTER_METRICS_ADDRESS`, `ADAPTER_SEED`, `ADAPTER_DATA_DIR` and `KAFKA_TOPIC_SALES` if they are set there, while `contracts/configuration.md` says adapter settings come from the "environment or root `.env`" and research R10 says they "stay in the root `.env`". A Linux user who follows R4, or anyone who moves the metrics port, would get no scrape from the demo; another seed on the same topic shows as reconciliation differences. tasks.md should have the wrapper keep the non-cloud settings, or document that these must be exported in the shell.
- category: coherence
  severity: warn
  detail: `docs/plan.md` (Track B) says `tasks.md` MUST start with the smoke test "as its first task, run before any code". The plan's T001 is "A thin slice, kept as the start of the implementation" that writes the adapter endpoint, the Kafka listener, `scripts/run_adapter_local.sh`, a README and a committed test. The endpoint has to exist to be scraped, so this is reasonable, but it is not listed as a deviation and the Constitution Check marks the gate "pass".
- category: gaps
  severity: warn
  detail: The workspace branch of `alert_demo.py` must "wait until `v_sales_stream_status` shows the newest broker timestamp is current", but the plan does not say how the host script reads the view or with which identity. Elsewhere the script sees the workspace only through Prometheus, so tasks.md could use the exporter's offset-age series. This path ships NOT RUN.
- category: gaps
  severity: warn
  detail: The plan states that `EXECUTE IMMEDIATE` accepts a string built with `||`, as `01d` needs. Nothing has run it in a workspace (the SQL only parses: the listed statements pass `sqlfluff lint` with the repo config), and research.md does not list it as not verified. tasks.md should carry it as an unverified item in `gates.md`.

## Checklist
- Coverage of F13 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
