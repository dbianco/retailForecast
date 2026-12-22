# Review — specify — 2026-12-22

verdict: PASS

## Summary
The spec covers the F13 entry, with its deviations recorded as assumptions or as decision D1; the warnings are points to settle during planning.

## Findings
- category: leakage
  severity: warn
  detail: The spec names tools, files and commands, e.g. "`docker compose -f observability/local/compose.yml up -d`", Prometheus, Grafana, Alertmanager, "`/actuator/prometheus`", "`src/stream_lag_lib.py`", "`pkill -f src/01b_stream_ingest.py`", "`databricks pipelines stop`" (FR-001 to FR-019) and view names and grants (D1). Not blocking because the F13 entry fixes most of them as scope, and the checklist records the accepted deviation.
- category: coverage
  severity: warn
  detail: F13 says the reconciliation delta comes "from `v_sales_batch_vs_stream`" with a token "scoped to the reconciliation view only". FR-008, FR-016 and D1 replace this with a new view `v_stream_reconciliation_health` and add `SELECT` on `v_sales_stream_status`. D1 records it as confirmed by the user, but no requirement amends `docs/plan.md`. Plan should include that amendment.
- category: coherence
  severity: warn
  detail: FR-016 says the observer has "no `SELECT` on ... `v_sales_batch_vs_stream`" and D1 says it is in no "`account users`-wide group". Every workspace identity is in `account users`, and F12 (`src/01c_stream_reconciliation.sql`) and F7 (`src/05c_apply_access.sql`) grant `SELECT` on that view and the other filtered objects to `account users`. The observer will hold `SELECT` on them and get zero rows from row-filtered ones. Plan must word the requirement and its check as "no rows", not "no grant".
- category: coherence
  severity: warn
  detail: D1 classifies both views as "chain-wide (FR-013)", "same category as `gold_promo_lift`". In F7 that category is granted to all seven retail groups, while F12 grants `v_sales_stream_status` to `retail-hq` only and FR-016 and D1 speak only of the observer's grants. Plan must say who else is granted each view. "FR-013" here means F7's requirement, not this spec's FR-013 (the demo); say so. The lag function's docstring also says the reader of the status view "must be in `retail-hq`".
- category: gaps
  severity: warn
  detail: The health view is not fully defined. D1 says "columns like (...)" and lists two columns FR-008 omits; `bad_row_count`, `missing_in_stream_count` and whether the per-day deltas are signed (opposite differences can cancel) are not defined, nor how the dashboard reduces one row per `sale_date` to the "reconciliation difference". US3 scenario 2 needs this to be testable. Plan must fix it, and keep the comparison consistent with the marked `SELECT` in `src/01c_stream_reconciliation.sql`.
- category: gaps
  severity: warn
  detail: In the workspace path the status view is read through the warehouse, and the edge case says warehouse queries "run on a bounded interval, not on every collection", while FR-009 forbids "a repeat of an old value" and FR-011 alerts at 300 seconds. Plan must set the interval and say what the exporter reports between queries (for example age recomputed from the last read timestamp, with an expiry), and what that does to records waiting.
- category: gaps
  severity: warn
  detail: FR-011 resolves a firing alert when offset age becomes absent, so a warehouse or exporter failure during a real stop reports the incident as resolved. The edge case says the collection failure is "visible", but not where. Plan should name the panel or metric that shows it.
- category: gaps
  severity: warn
  detail: `checklists/requirements.md` says "FR-016 follows decision D1, which still needs confirmation before the grant is applied", while D1 says "confirmed by the user". One of the two is out of date.

## Checklist
- Coverage of F13 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: FAIL
- No open gaps for next stage: PASS
