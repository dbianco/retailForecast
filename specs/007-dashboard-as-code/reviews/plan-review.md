# Review — plan — 2026-12-21

verdict: PASS

## Summary
The plan covers every scope item and acceptance criterion of F8 and agrees with spec.md, with warn-level items: an assumed `mode: development` target that the bundle does not have, unconfirmed resource field names, warehouse name and band support, and a CI lookup that can fail on a missing warehouse.

## Findings
- category: coherence
  severity: warn
  detail: Design decision 5 and research R8 say "Dev target uses `mode: development`, which prefixes the dashboard name and path per user". `databricks.yml` has no `targets:` block, so no such target exists, and the plan lists no task to add one. The spec edge case "Several people deploy to the same workspace with different catalogs: each deployment keeps its own dashboard" is therefore not met by the plan as written. Either add a `targets` block to the "Source Code" list or state that the edge case is out of scope.
- category: gaps
  severity: warn
  detail: research.md R1 and contracts/bundle-resource.md leave the field names (`dataset_catalog`, `dataset_schema`, `embed_credentials`, `warehouse_id`, `file_path`) "to confirm at implementation" against CLI 1.32.0, and R1 notes the schema output has no properties. Tasks should start with a `databricks bundle validate` spike, so that every later task does not depend on a guessed resource shape.
- category: gaps
  severity: warn
  detail: R3 uses `lookup: warehouse: "Serverless Starter Warehouse"` and marks the Free Edition name as "Open". Lookups resolve during `bundle validate`, so if the name is wrong the CI `bundle-validate` job fails for every PR, not only at deploy. Confirm the name, or give the variable a safe default and make the lookup an override.
- category: gaps
  severity: warn
  detail: R7 (forecast band in the widget spec) says "if the widget type does not support it, keep the README note". The spec assumption says the hand step "goes away", and the README (line 136) says to configure the band by hand. The outcome is undecided, so tasks cannot be written as a fixed item. Make it a conditional task, or add a spike.
- category: gaps
  severity: warn
  detail: Design decision 6 gives two ways to seed the file: export from a workspace, or write it by hand when no workspace is available. The plan does not say which one applies. The "Scale/Scope" figures (3 pages, about 20 widgets) are also unverified against the README dashboard table. The tasks stage should choose one and list the widgets.
- category: coverage
  severity: warn
  detail: F8 acceptance criterion says "all ten datasets"; plan and spec use eleven, which is the correct deviation already recorded in spec.md Assumptions. The F8 scope item "Add it as a dashboard resource in `databricks.yml`, with catalog and schema as variables" is met through `dataset_catalog` / `dataset_schema` fed by the existing variables, not by variables inside the queries. This differs from FR-003 ("every dataset query MUST use them"), but the effect is the same.
- category: coherence
  severity: warn
  detail: The F8 acceptance "CI from F1 validates the bundle including the dashboard" relies on the `bundle-validate` job, which is skipped when secrets are unavailable (forks, Dependabot, no token). The plan notes this in R5 and adds pytest as a fallback, which is acceptable. Tasks should keep the pytest checks required, as `bundle-validate` alone does not guarantee SC-004.

## Checklist
- Coverage of F8 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
