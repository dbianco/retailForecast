# Review — plan — 2026-12-23

verdict: PASS

## Summary
The plan covers every point of the F15 entry (index, notebook, app, fallback, DuckDB text tests, smoke test with the F7 check) and agrees with the spec; only warn-level ambiguities remain for the tasks stage.

## Findings
- category: coherence
  severity: warn
  detail: The plan's Deviation table moves the fallback vectors to a new table `dim_product_embedding`, while spec FR-013, User Story 3 ("stored on the product dimension") and the F15 entry (`dim_product.embedding`) say a column on the dimension. The plan defers the spec amendment to "task time" (Open items). Tasks should include an explicit task to amend FR-013, User Story 3 and the quickstart wording before implementation.
- category: gaps
  severity: warn
  detail: Project Structure lists `databricks.yml` "job task catalog_index (optional, after demand_forecast not required; see deployment.md)", and deployment.md says the task is left out if it cannot be made non-blocking. A task with no dependents that fails still fails the `retail_daily` run, which conflicts with the Constraint "`retail_daily` unchanged on a workspace without Vector Search". The decision is deferred; tasks should default to leaving the task out and running the notebook by hand.
- category: gaps
  severity: warn
  detail: Who creates `dim_product_catalog` is stated two ways: Project Structure says `07_catalog_documents.sql` creates the table, Design 1 and data-model.md say the notebook builds it with `INSERT OVERWRITE`. How the notebook reads the marked `-- text rule begin/end` block (run the file, or extract the SELECT) is not stated. Tasks should fix one mechanism.
- category: gaps
  severity: warn
  detail: The fallback switch is "mode=index|fallback" (a notebook widget, Summary and Design 3) in the plan but `--mode fallback` in research R4. Pick one form (widget on a notebook) and use it in the quickstart and tasks.
- category: gaps
  severity: warn
  detail: `databricks-vectorsearch` has no pinned version ("pinned at the smoke test") and the managed embedding model name is likewise left to the smoke test (research R3). Acceptable because T001 runs first, but a NOT RUN smoke test leaves the app requirements unpinned; tasks need a stated placeholder or a rule for that case.
- category: coverage
  severity: warn
  detail: The offline `LocalBackend` and the `CATALOG_SEARCH_MODE=offline` default are not in the spec (modes there are primary and fallback). The plan states it is a coordinator decision and never answers a gate, so it does not block; consider noting it in the spec Assumptions so the offline banner has a requirement behind it.

## Checklist
- Coverage of F15 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
