# Review — tasks — 2026-12-21

verdict: PASS

## Summary
The tasks cover the F7 entry, the spec requirements and the plan, with three warnings: a deliberate departure from the plan on sample email data, platform gates that need people and a real workspace, and under-specified test harness data.

## Findings
- category: coherence
  severity: warn
  detail: T029 says "Do **not** add a new sample file under `data/odoo/res_partner/`", while plan.md (Source Code tree "add synthetic email"; Risks, new file `res_partner_2026-12-21.jsonl`) and quickstart.md Deploy step 3 still require it. T029 is right (the committed file has a non-empty `email` on 150 of 151 records) and it includes correcting both documents, but until it runs, in Phase 6, the artifacts contradict each other.
- category: gaps
  severity: warn
  detail: Phase 1 (T001 to T007) "block[s] all code" and needs a real workspace, a workspace admin and three non-admin users; "An agent without that access MUST stop and report it". There is no `gates.md` yet and Free Edition support is still unconfirmed (docs/plan.md "Free Edition check"), so an agent-only implement stage will stop at T001. The coordinator should arrange the access or have a person run the gates before dispatching implement. T035 has the same dependency.
- category: gaps
  severity: warn
  detail: T012 and T021 test "each filtered object of `contracts/access-matrix.md`" across at least two regions, but T012 only adds fixtures under `tests/fixtures/sql/odoo/`. In `tests/sql_harness.py`, `dim_store` and `gold_daily_sales` are stubs (`STUBS`) holding only store S04 in Centro, and no task says how the harness creates `gold_demand_forecast_history`, `forecast_accuracy` or `gold_b2b_known_units` (or `gold_demand_forecast` with a second region). T008 should name the second-region stub rows and these tables.

## Checklist
- Coverage of F7 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
