# Research: Dashboard as Code

## R1. How the bundle declares a dashboard
- Decision: `resources.dashboards.retail_dashboard` with `display_name`, `file_path: ./src/dashboards/retail_sales_demand.lvdash.json`, `warehouse_id`, `dataset_catalog`, `dataset_schema`, and `embed_credentials: false`.
- Rationale: this is the native resource; deploy creates and publishes the dashboard and updates it on redeploy (FR-002, FR-007, FR-008, bound by resource key so no duplicates).
- Alternatives: Lakeview REST API from a script (outside the bundle, not validated by CI); Terraform (not used here).
- To confirm at implementation: the exact field names against `databricks bundle validate` on CLI 1.32.0. `databricks bundle schema` printed the resource as a reference without properties, so the check is a real validate run.

## R2. Catalog and schema as variables
- Decision: unqualified table names in dataset queries, with `dataset_catalog: ${var.catalog}` and `dataset_schema: ${var.schema}` on the resource.
- Rationale: the `.lvdash.json` format has no variable substitution of its own. Default dataset catalog and schema are the supported way to keep the file portable, and the exported file stays free of environment text (FR-003, SC-003).
- Alternatives: templating the JSON at deploy time (extra script, the committed file would not be the deployed file); keeping `workspace.retail_demo` literal (breaks Story 1 scenario 3).
- Risk: metric view `sales_metrics` and `MEASURE()` must also resolve through the default. Same mechanism, checked in the manual deploy.

## R3. Warehouse
- Decision: bundle variable `warehouse_id` with `lookup: warehouse: "Serverless Starter Warehouse"`; override with `--var warehouse_id=<id>`.
- Rationale: a dashboard needs a warehouse id, and Free Edition has one small warehouse. A failed lookup stops the deploy with a clear message (edge case in the spec).
- Alternatives: hard-coded id (breaks other workspaces); no variable (deploy fails without hint).
- Open: confirm the default warehouse name on Free Edition during the manual deploy; the variable description tells how to override.

## R4. Source of truth and consistency check
- Decision: the JSON is the source of truth. `tests/test_dashboard_definition.py` parses the query file (split on the `-- Dataset N: name` headers) and compares, per dataset, the name and the whitespace-normalized query with the JSON dataset (`queryLines` joined).
- Rationale: FR-011 and the assumption; the two cannot drift silently. Comparing the text, not only names, also catches a changed query in one place only.
- Alternatives: names only (weaker); generate the SQL file from the JSON (out of scope, retiring the query file is excluded).

## R5. Other CI checks
- Decision: tests also assert valid JSON, 11 datasets, unique names, every widget's dataset name exists, no `workspace.retail_demo` literal, and run each dataset query in DuckDB through the existing harness where the Databricks syntax allows (skip with a named reason otherwise, as the stock cover tests do).
- Rationale: SC-004 cases are invalid file, missing dataset, failed validation. `bundle-validate` already runs `databricks bundle validate` and will include the resource once added; it is skipped for forks, which pytest still covers.

## R6. Diff quality
- Decision: commit the file pretty-printed with 2-space indent, `queryLines` one SQL line per entry, no trailing whitespace; the test asserts the file equals `json.dumps(obj, indent=2)` of itself so re-exports that reorder or minify fail CI.
- Rationale: FR-001 and SC-002 need line-level review.
- Alternatives: split into one file per dataset (the resource takes one file).

## R7. Forecast band
- Decision: the band between `units_low` and `units_high` is configured in the widget spec inside the file, which removes the manual UI step the README mentions.
- Risk: depends on the widget type supporting it; if not, keep the README note for the band only and record it in the plan status.

## R8. Several deployers
- Decision: rely on `mode: development` (prefix and per-user path). For a non-development target, name and parent path stay as set in the resource.
