# Quickstart: validating F14

## Local (no workspace)

```bash
pip install -r requirements-dev.txt
ruff check . && sqlfluff lint src && pytest --cov --cov-fail-under=80
```

Expected: the built window has 56 dates and the columns of [data-model](./data-model.md); scoring a future row equals the
daily forecast computed the same way; each error of [scoring-api](./contracts/scoring-api.md) is raised with no number; the
freshness view shows lag 0, then `unpublished_builds = 1` for a build without a publish.

## Workspace (NOT RUN until a profile exists)

`P=<profile the user names; never DEFAULT>`

1. **Smoke test first**: run `scripts/f14_smoke_test.py` as a serverless notebook, as a member of `retail-hq`. It uses
   scratch objects only and checks gates S1 to S9 of [research](./research.md#r11-free-edition-risks-and-stop-rules): a
   two-row table keyed `(k, d)` with a row filter published into `retail-demo` (S1), a lookup after 10 idle minutes (S2), a
   row deleted and republished (S3), a scratch endpoint invoked once per row, once for a missing `d` and once as the scoring
   principal (S4, S5), the publisher connecting to the project and the deployer setting `run_as` (S6), a publish interrupted
   halfway and the online copy read afterwards (S7), a scratch model logged through the label-frame training set (S8), and a scratch job found by tag, started and awaited by a task of another job (S9).
   It deletes its objects, not the project. Record each gate in `gates.md`.
2. One-time setup, phase 1: `python scripts/f14_setup.py --profile $P --phase pre --publisher-principal <app-id> --scoring-principal <app-id>` ([deployment](./contracts/deployment.md)).
3. From the repository root: `databricks bundle deploy --profile $P`, then a first `databricks bundle run retail_daily
   --profile $P`, so that `05c` creates the feature table and the three logs. This bundle names no service principal.
4. One-time setup, phase 2: `python scripts/f14_setup.py --profile $P --phase post --publisher-principal <app-id> --scoring-principal <app-id>` (grants on the objects that now exist).
5. From `serving/`, **deployed by the same identity as step 3** (research R9): export `BUNDLE_VAR_publisher_service_principal=<app-id>`
   and `BUNDLE_VAR_scoring_service_principal=<app-id>`, then `databricks bundle deploy --profile $P`. The variables have no
   defaults and the CLI does not keep `--var` values between commands, so keep them exported for every later command in
   `serving/` (`run`, `destroy`): a missing one stops the command instead of publishing as a placeholder. From now on every
   `retail_daily` run ends by starting the serving refresh through its `refresh_serving` task and waiting for it; the first
   one can also be started by hand with `databricks bundle run retail_serving_refresh --profile $P`. Between the publish and
   the endpoint deploy, and permanently if the deploy fails, the endpoint answers with the previous window (research R6, R7):
   the freshness view shows it.
6. Call the endpoint with the README `curl` recipe for a future date; compare with `gold_demand_forecast`. Repeat for 20
   sampled keys (SC-003), a date outside the window, an unknown store, and without a token.
7. Time a warm call (under 2 s) and a call after scale-to-zero (under 10 s).
8. `SELECT * FROM workspace.retail_demo.v_feature_freshness`: `is_current` true. Run only `build_feature_table`:
   `unpublished_builds` 1.
