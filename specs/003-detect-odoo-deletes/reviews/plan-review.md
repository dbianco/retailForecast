# Review — plan — 2026-12-18

verdict: PASS

## Summary
The plan covers every point of the F3 entry and settles the spec's open questions (completeness, empty versus failed, restore, records newer than the snapshot), with only warn-level naming and spec-alignment issues.

## Findings
- category: coherence
  severity: warn
  detail: Plan Design Decision 6 and research R5 set `first_detected_at` to the capture time of the first snapshot lacking the record. The spec Assumptions say the detection date is "the date of the pipeline refresh that first sees the record missing". The plan marks this "needs approval" (Technical Context, R5) but the spec is not yet amended. Tasks must not start on this point until the spec assumption is updated or the decision is approved.
- category: coverage
  severity: warn
  detail: The F3 entry names the tables `bronze_odoo_ids` and `deleted_crm_records`. The plan uses `bronze_odoo_id_snapshots` and `gold_crm_deleted_records`. The spec checklist deferred naming to the plan, but the rename from the F3 brief is not called out. Confirm the names or note the deviation in plan.md.
- category: coverage
  severity: warn
  detail: F3 says to set `active_test` to false in the context. Design Decision 2 and R1 use the domain `active in [True, False]` instead. The outcome is the same (archived records included), but the plan does not say it is a deliberate substitute. R1 also leaves open whether `search` accepts `limit`/`offset`/`order`, with a fallback to `search_read`. That fallback conflicts with Decision 2 ("No `search_read`"), so state which wins.
- category: coherence
  severity: warn
  detail: The F3 "Touches" line lists only `odoo/odoo_extract.py`, `src/pipeline/crm_pipeline.sql` and the README. The plan adds `odoo/odoo_client.py`, a DuckDB test harness (Design Decision 8, `tests/sql_harness.py`, `tests/fixtures/sql/`, `requirements-test.txt`), and edits to CONTRIBUTING.md and CLAUDE.md. This is reasonable, and the plan's "Dependency" paragraph says F2 was merged into `dbianco`, whereas CLAUDE.md names `main` as the main branch. The harness is sizeable for an M feature and should be sequenced first in tasks, as Decision 8 says.
- category: gaps
  severity: warn
  detail: Design Decision 8 relies on a harness that rewrites Databricks syntax (`QUALIFY`, `try_element_at`, `STREAM read_files`, `_metadata.file_path`) into DuckDB. DuckDB supports `QUALIFY` natively, so that rewrite may be unnecessary. Silver/dim definitions in `crm_pipeline.sql` also use `try_element_at` (line 86). The plan does not say how new anti-join SQL will be kept testable if the existing statements fail to adapt. Tasks should include a spike that proves the harness loads the current file.

## Checklist
- Coverage of F3 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
