# Quickstart: validating F8 (dashboard as code)

**Plan**: [plan.md](./plan.md) | **Checklist**: [contracts/operator-checklist.md](./contracts/operator-checklist.md)

This guide says how to prove F8 works once it is implemented. It does not implement anything. Nothing below has been run yet, and every outcome is pending until someone runs it and records it in the checklist results table.

## 1. Offline checks (no workspace, no secrets)

Prerequisites: Python 3.11, `pip install -r requirements-test.txt`, and the implemented definition file.

Until the landing change, the test module is staged as `operator/test_dashboard_definition.py` (it moves to `tests/` together with the exported file and the `databricks.yml` entry; see [operator/README.md](./operator/README.md)). Its C-D rules can be tried on an export before landing with `python specs/007-dashboard-as-code/operator/dashboard_tool.py check <exported file> --sql <SQL file>` (add `--bundle <file>` for C-B2–C-B4 once `apply-bundle` has produced a merged `databricks.yml`), and proved on synthetic fixtures with `python -m pytest -q specs/007-dashboard-as-code/operator/selftest`.

```sh
python -m pytest -q tests/test_dashboard_definition.py   # C-D1..C-D8, C-B1..C-B4 text checks
python -m pytest -q                                      # whole suite still green
sqlfluff lint src                                        # 03_dashboard_queries.sql still lints after the comment change
```

Expected:

- The tests pass.
- Deliberately breaking each of the following makes the matching test fail. Revert after each try:
  - rename a dataset (C-D2);
  - change a query only in the JSON (C-D3);
  - add `workspace.retail_demo.` to a query (C-D4);
  - add `"catalog": "x"` to a dataset (C-D5);
  - add an `https://` string (C-D7);
  - reindent the file, or save it with CRLF line endings (C-D8);
  - change `default: retail_demo` (C-B4).

## 2. Bundle validation (needs a workspace login or CI secrets)

```sh
databricks bundle validate --target dev
```

Expected: passes. The dashboard resource, the three variables and the warehouse lookup all resolve. This is the first proof that CLI 1.32.0 accepts `dataset_catalog`/`dataset_schema` (research R2). If the warehouse lookup fails, the workspace has no "Serverless Starter Warehouse". Pass `--var warehouse_id=<id>` and record that in the checklist.

## 3. Workspace end to end

Follow the checklist stages in order (the ordered run sheet with the landing steps is [operator/README.md](./operator/README.md)):

1. **G1** (decision gate: the coordinator records option A or B for the F4–F6 dashboard changes; nothing in B or E starts before it)
2. **B** (UI build)
3. **E** (export, then local landing preparation, offline acceptance E4, repeat export E5 and review E6)
4. **D** (clean-workspace deploy, including the D5 location probe and the D7 forecast-missing check)
5. **U** (update, including the U5 remote-edit guard)
6. **V** (verification)

The key commands are:

```sh
databricks bundle generate dashboard --existing-path "<draft path>" --dashboard-dir src/dashboards --resource-dir <scratch>
python specs/007-dashboard-as-code/operator/dashboard_tool.py normalise src/dashboards/retail_sales_and_demand.lvdash.json <tmp> --strip-location-keys
# writes LF on every platform; C-D8 compares bytes, so a CRLF file (json.tool on Windows) fails
databricks bundle deploy --target dev
databricks bundle deploy --target dev --var schema=f8_probe_missing     # location probe, then redeploy with defaults
databricks bundle run retail_pipeline
databricks bundle run retail_daily
databricks bundle generate dashboard --resource retail_sales_and_demand --force   # pull workspace edits back
```

Expected outcomes are in the checklist. The main ones:

- exactly 1 dashboard with 10 datasets;
- all widgets render after the pipeline, metric view and forecast have run;
- a one-query change shows up after redeploy, with no second dashboard;
- a deploy over a workspace-edited dashboard is refused without `--force`.

## 4. CI

Open a trusted pull request that contains the dashboard and check that `bundle-validate` passes (V4). Then check that a broken `file_path` fails it (V5). If `DATABRICKS_HOST`/`DATABRICKS_TOKEN` are not set, the job fails with the existing credentials message. Record that as **pending**, not passed.

## Dependencies that may keep steps pending

- No workspace: B, E1–E3, E5, D, U and V1–V3 stay pending.
- No forecast run: the Forecast page (datasets 5–6) stays pending.
- No CRM files: the B2B page (datasets 7, 9, 10) stays pending. Dataset 8's zero B2B line does not count as evidence.
- No metric view: datasets 2–3 stay pending.
- No CI secrets, or no matching warehouse in the CI workspace: V4–V5 stay pending.
