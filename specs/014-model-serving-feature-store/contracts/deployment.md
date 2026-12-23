# Contract: bundle, jobs and one-time setup

## Bundles

**Main `databricks.yml`** gains two tasks of `retail_daily`: `build_feature_table` (`src/08_build_feature_table.py`; after
`apply_access`) and `refresh_serving` (`src/08c_trigger_serving_refresh.py`; after `build_feature_table`). The second looks for
the job tagged `retail_role=serving_refresh` at run time, starts it, waits for it and succeeds only when it succeeded; with no
such job it succeeds without doing anything (research R8). The bundle declares no service principal, no Lakebase reference and
no job id, so a default `bundle deploy` of F14 on a fresh workspace cannot fail on a missing identity or job, and `retail_daily`
finishes without Lakebase. `bundle validate` creates no jobs, so it could not show that `deploy` accepts a placeholder
principal; this layout removes the question instead of testing it.

**`serving/databricks.yml`** (a separate bundle with its own deployment state, as F12 did with `stream/`):

| Item | Content |
| --- | --- |
| variables | `lakebase_project` (`retail-demo`), `publisher_service_principal`, `scoring_service_principal`; no defaults (CI validates with placeholder values "for validation only: never deployed", as F12 does for `stream_service_principal`) |
| job `retail_publish_features` | `08b` with `step=publish`; `run_as` the publisher; `max_concurrent_runs: 1` |
| job `retail_serving_refresh` | tag `retail_role: serving_refresh`; task `publish` = `run_job_task` of `retail_publish_features` (`${resources.jobs.retail_publish_features.id}`: same bundle, so no job id to pass around); task `deploy` = `08b` with `step=deploy`, after `publish`, given `scoring_service_principal` as a parameter; no `run_as`, so it runs as the identity that deployed the bundle; `max_concurrent_runs: 1` |

`retail_serving_refresh` is started by the `refresh_serving` task in every `retail_daily` run, and by hand with
`databricks bundle run retail_serving_refresh` from `serving/` (every `databricks bundle` command there needs the two principal variables: export `BUNDLE_VAR_publisher_service_principal` and `BUNDLE_VAR_scoring_service_principal`, since the CLI keeps no `--var` between commands). A failed publish or deploy fails that run and therefore the
daily run, which makes it visible.

**One identity deploys both bundles**: the identity under which `retail_daily` runs (it created the feature table, the three
logs and the champions, so it owns them and may grant on them, research R9) is the one that deploys `serving/`. It must be a
member of `retail-hq`. `08b deploy` checks that it owns the feature table and stops with a clear message otherwise.

Not in either bundle: the Lakebase project (R3), the endpoint (R7), the feature and online tables (created by code). This
departs from the F14 entry in `docs/plan.md` ("`databricks.yml` (feature table and serving endpoint resources)"): the endpoint
needs a model version that does not exist on a fresh workspace, the feature table is created by `05c` so that `retail_daily`
works without serving, and the principal-bound jobs sit in their own bundle. FR-013 allows it where the bundle cannot declare
a step; the tasks amend that line of `docs/plan.md`.

CI (`.github/workflows/ci.yml`): the existing "Validate bundle" job gets a second step for `serving/` with placeholder `--var`
values (skipped without secrets, as for `stream/`); locally without a profile it is recorded NOT RUN. The identity that deploys
`serving/` needs the right to set `run_as` to the publisher, and the publisher needs read access to the bundle's workspace
files: neither is documented for Free Edition, so gate S6 checks both and `f14_setup.py` adds what S6 shows to be needed.

## `05c_apply_access.sql`

`CREATE TABLE IF NOT EXISTS` for the feature table and the three logs (`feature_build_log`, `feature_publish_log`, `feature_deploy_log`), `SET ROW FILTER` on the feature table, the view
`v_feature_freshness`, then the grants. The F7 access contract and `tests/test_access_control_sql.py` gain these objects,
including a new restriction: filtered, but granted to the seven groups only.

## One-time setup `scripts/f14_setup.py --profile <name>` (admin; refuses a missing profile and `DEFAULT`)

Creates UC schema `feature_store`, the grants of research R9 (including `MODIFY` on `feature_publish_log` for the publisher),
and the publisher's Postgres role. The deploy identity needs no grant from this script: it owns what it uses (research R9). The service principals and `retail-hq` membership are created by the admin. Exit codes 0
ok, 1 failure or precondition, 2 configuration or credentials.

The script is **run twice, in this order**, because the objects it grants on do not exist at the same time:

1. **Before the first `retail_daily`** (`--phase pre`): creates schema `feature_store`, the publisher's Postgres role and the
   UC grants that do not need the feature table (schema create rights).
2. **After the first `retail_daily`** (`--phase post`): the run has created the feature table and
   the three logs through `05c`, so the script now applies the grants on them (R9: `SELECT` on the feature table and
   `feature_build_log`, `MODIFY`/`SELECT` on `feature_publish_log`). Only then is the first publish run
   (`retail_serving_refresh`).

`--phase post` refuses to continue when the feature table does not exist yet. On the first publish the readback (R10) runs
as the publisher role, which has rights on the Postgres schema from phase `pre`; the publish step only revokes `PUBLIC` from the
schema. Whether the publisher role needs further Postgres table grants for the readback is **unverified** (gate S6): no script
applies any, and `gates.md` records this departure from the earlier design.

## `08b` behaviour

- `publish`: publish with `SNAPSHOT`; read back, revoking `PUBLIC` on the Postgres schema every time the readback polls (it cannot be revoked before the first publish: the schema does not exist yet) and once more at the end whether or not the readback succeeded, then checking what is left; append `feature_publish_log` only if counts and dates match.
- `deploy` (runs as the identity that deploys both bundles and runs `retail_daily`, a member of `retail-hq`; it first checks that it owns the feature table, research R5/R9): research R7, whose comparison includes the `code_hash` and a job parameter `force` (default `false`; `true` redeploys even when nothing differs, for a change to the pyfunc in `08b` that the hash cannot see); builds the label frame
  and logs `demand_forecast_serving`; endpoint workload size Small, scale to zero; sets endpoint permissions and the scoring
  principal's `SELECT` on the feature table (a grant by the table's owner, which the deploy identity is); **on every run that ends with the endpoint verified current, appends one row to
  `feature_deploy_log`** (data-model.md): `action = 'updated'` after an update, `action = 'unchanged'` when the served version
  already matched (static data or a kept champion). A failed update or verification appends nothing, so the freshness view
  shows the endpoint as not current. Verification ends with one real lookup through the endpoint (`probe_lookup`, a few
  retries for a cold start): an endpoint can be Ready while its lookups fail after the online table was recreated (research R9).

## Removal

Delete the endpoint, the served model, the online table (`w.feature_store.delete_online_table`), the publisher role and
schema `feature_store`. Never delete the project.
