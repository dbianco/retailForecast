# Review — tasks — 2026-12-22

verdict: PASS

## Summary
The tasks cover the F13 entry, the spec and the plan, and settle the four plan review warnings; three small points are left for implementation.

## Findings
- category: coherence
  severity: warn
  detail: T017 says `workspace` backfill "fails if any of the six cloud variables is empty in the shell and `OBS/.env`", but does not say to pass the `OBS/.env` values to the adapter. The plan ("Demo", `make f13-backfill`) says the rule "passes them through unchanged", and `contracts/configuration.md` says the adapter reads the "environment or root `.env`". Values held only in `OBS/.env` would pass the check and never reach the adapter, which would then use the root `.env` or the local defaults. The publishes of T029 have the same need. T017 and T029 should export them into the adapter process (workspace path ships NOT RUN, so no local check would catch it).
- category: gaps
  severity: warn
  detail: T001 (a) requires "two scrapes within 30 s show an increase of `retail_adapter_events_published_total`", but neither T001 nor its item (6) `scripts/run_adapter_local.sh` sets a rate or a linger. The defaults are unlimited rate and linger 0 (research R2), and `make f13-backfill`, which sets 100 events/s and 15 s, only arrives in T017. The smoke run needs `ADAPTER_RATE_EVENTS_PER_SEC` and `ADAPTER_METRICS_LINGER_SECONDS` set in the shell and recorded in `gates.md`.
- category: coherence
  severity: warn
  detail: FR-013 and the plan say the demo publishes "one day". T017 sets `ADAPTER_FROM_DATE` and `ADAPTER_TO_DATE` to 2026-11-30 for `f13-backfill` only; T024 publishes "through `scripts/run_adapter_local.sh`" with no dates, and the adapter default is seven days (2026-11-24 to 2026-11-30, `AdapterProperties.java`). T022 and T024 should set the one-day range for each demo publish.

## Checklist
- Coverage of F13 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
