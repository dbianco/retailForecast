# Contract: bundle and job

## Variables

`access_mode` (default `enforced`) and `dashboard_readers` (default: the seven groups). A complex variable cannot be set by `--var` or `BUNDLE_VAR_*` (CLI 1.32: "setting variables of complex type via --var flag is not supported"; checked 2026-12-24), so a second target `open` sets both and shares the state path of `dev`. Open deploy, with a profile the user names (never `DEFAULT`):

`databricks bundle deploy --profile <name> -t open`

## Tasks of `retail_daily` (new ones marked)

1. `setup_schema` (unchanged)
2. `access_mode_check` (new; depends on `setup_schema`)
3. `access_is_open` (new, condition task: `${var.access_mode}` equals `open`; depends on `access_mode_check`, so an invalid value stops the run before either branch)
4. `access_functions` (unchanged notebook, outcome `false` of 3) and `access_functions_open` (new, outcome `true`); both depend only on `access_is_open`
5. `seed_data` and `seed_odoo`: depend on both of 4, `run_if: AT_LEAST_ONE_SUCCESS`
6. `refresh_pipeline` to `metric_view` unchanged
7. `access_is_open_apply` (new, condition task, same test; depends on `stock_cover` and `metric_view`)
8. `apply_access` (unchanged notebook, outcome `false` of 7) and `apply_access_open` (new, outcome `true`)
9. `build_feature_table`: depends on both of 8, `run_if: AT_LEAST_ONE_SUCCESS`; `refresh_serving` unchanged

The main bundle names no service principal or group in any new task. The pipeline resource is unchanged.

## What the tests check (CI, no workspace)

Default of `access_mode`; the graph above including `run_if`; notebook paths; no `retail-*` string in the new tasks; `dashboard_readers` default equals the former seven entries; enforced files unchanged by blob hash.

## Not checked in CI

Condition task and `run_if` behaviour, the `users` reader, the grants themselves: gates O1 to O5, NOT RUN.
