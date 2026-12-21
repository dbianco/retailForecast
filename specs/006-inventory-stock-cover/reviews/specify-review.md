# Review — specify — 2026-12-21

verdict: PASS

## Summary
The spec covers every point of the F6 entry and has no open gaps, but it names a few implementation mechanisms (a script file, SQL alert product, view vs table, job task) that a tech-agnostic spec should avoid.

## Findings
- category: leakage
  severity: warn
  detail: Assumptions, first bullet, names the script `01_generate_data.py` ("the brief-mandated entry point is `01_generate_data.py`"). The F6 "Touches" line does list it, but a file name is a plan-stage detail. Reword as "the existing data generator" and move the file name to plan.md.
- category: leakage
  severity: warn
  detail: FR-012 and the Assumptions say "A Databricks SQL alert". The F6 Scope names it, so it is tolerable, but "a scheduled alert that notifies the analyst" would keep the spec tech-agnostic. The platform check (alerts on Free Edition, per docs/plan.md line 22) belongs in the plan.
- category: leakage
  severity: warn
  detail: FR-008 prescribes mechanism: "The pipeline or a scheduled job task after the forecast ... MAY be exposed as a view rather than a materialised table". Also FR-007 ("The pipeline MUST expose a cleaned inventory table") and the `days_used` column name in Edge Cases and Key Entities. State the required row shape and behaviour only; leave the delivery mechanism and column names to the plan and data-model.
- category: leakage
  severity: warn
  detail: checklists/requirements.md ticks "No implementation details" and its Notes cite `generate_data_lib.py`, which the spec does not contain. The checklist is slightly out of step with the spec; correct it once the leakage above is reworded.

## Checklist
- Coverage of F<n> entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
