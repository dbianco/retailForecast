# Review — specify — 2026-12-23

verdict: PASS

## Summary
The spec covers the F17 scope, its departures from the entry that can be checked against the code hold, and only warn-level points remain for planning.

## Findings
- category: coherence
  severity: warn
  detail: Assumptions say other users may see hidden objects "because the upstream tables are not granted to readers in either access mode". This is false for two of the four upstream tables in "Expected traces" (b): `dim_product` is granted to the seven groups (`src/05c_apply_access.sql` line 261 onwards) and to `account users` in open mode (`05c_apply_access_open.sql` line 240), and `dim_store` is a reader-facing table too. Only `bronze_sales` and `silver_sales` stay ungranted. FR-015 asks for the mode differences to be stated, so this sentence should not be copied into the walkthrough or recipe.
- category: coherence
  severity: warn
  detail: FR-003 limits the queries to "source name, target name, source kind, writer or reader kind, writer or reader identifier ... and event time", while Edge Cases say "Steps that have a file location instead of a table name ... must not be silently lost" and Key Entities define a source as "a source object (or file location)". Without the source path field (listed in research.md, not allowed by FR-003 or the F17 entry) a file step has no name to show behind `bronze_sales`, `dim_store` and `dim_product`. Planning must say whether such a step is shown by its source kind only, or FR-003 is widened.
- category: coherence
  severity: warn
  detail: research.md says base tables reached through a view appear with `direct_access = false`, "so a closure can contain shortcut edges". FR-004 asks for "its smallest distance from the starting object" and FR-003 does not allow that field, so distances through views (for example `bronze_sales_stream` to `v_sales_batch_vs_stream`, two steps in the code) may read as one step. FR-016 made-up records should include a shortcut edge, and the text beside (a) and (c) should say what the distance means.
- category: coverage
  severity: warn
  detail: The F17 user story is "I pick the `gold_daily_sales` table and trace it both ways: forward to every dashboard widget, Genie space object, metric view and ML artefact that reads it". The spec traces it backward in query (b), but forward only in the smoke test (one downstream object) and inside query (c) from `dim_product`. Neither FR-002 nor FR-010 gives the walker a forward reading from `gold_daily_sales`, and "Findings against the F17 entry" does not record this. The text beside (c) could point out the `gold_daily_sales` consumers (`gold_store_b2b_monthly`, `sales_metrics`, dashboard).
- category: coverage
  severity: warn
  detail: F17 Scope says the manual Kafka edge is "documented in `contracts/events/` plus linked from the recipe". FR-011, FR-012 and User Story 4 require the link from the README only; no requirement makes the recipe (FR-010) link to the contract document.
- category: coverage
  severity: warn
  detail: The smoke test entry in docs/plan.md passes on "rows with direction and edge type", and when the system schema is unavailable "pass is the Catalog Explorer UI screenshot showing the same two edges". User Story 1 does not require direction or edge type to be recorded, and scenario 3 and SC-001 record a failure and switch to the recipe without saying whether a screenshot of the two edges counts as a pass.
- category: coverage
  severity: warn
  detail: "Expected traces" (c) other objects lists `dim_product_catalog` and `dim_product_embedding` but not the search index `dim_product_catalog_index` that `07_catalog_vector_index.py` builds from the former in `mode=index`. It belongs in either the possible or the expected-absent list (FR-013).
- category: gaps
  severity: warn
  detail: The open question (whether to show which Genie space read a table, "default: no") is non-blocking. With the default, a Genie read cannot be identified as Genie because research.md says it is only marked in a field FR-003 excludes, so the README must not suggest the walker can tell. F17 names "Genie space object" in the user story.

## Checklist
- Coverage of F17 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
