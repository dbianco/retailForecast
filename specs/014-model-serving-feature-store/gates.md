# F14 gates

## Unverified items

Anything listed here was **not run**. A ticked task that names one of these does not mean it passed. No workspace was
touched: no profile (other than `DEFAULT`, which is never used), Lakebase project, service principal or `retail-*` group
was named for this work (coordinator, 2026-12-22).

- U1 (T002): smoke test `scripts/f14_smoke_test.py`, gates S1 to S9: **NOT RUN**. The script itself has never run, and
  the client version to pin is therefore unknown (`databricks-feature-engineering>=0.13.0` stays).
- U2 (T026, SC-002, SC-003): endpoint deploy and a call with three identifiers; 20 sampled keys against
  `gold_demand_forecast`: **NOT RUN**.
- U3 (T026, SC-004): out-of-window, unknown store and unauthenticated calls in a workspace: **NOT RUN**.
- U4 (T026, SC-005): warm latency under 2 s and cold under 10 s: **NOT RUN**.
- U5 (T026, FR-012, FR-016, FR-017): publishing, the permissions of both principals, the row filter on the feature table
  and F9's objects left untouched: **NOT RUN**.
- U6 (T031, SC-006): `v_feature_freshness` in a workspace, after a run and after one failed publish: **NOT RUN** (only in
  DuckDB).
- U7 (T021): `scripts/f14_setup.py` against a workspace: **NOT RUN** (only with fakes).
- U8 (T023): `databricks bundle validate` of `serving/` and of the changed `databricks.yml`: **NOT RUN**, only the
  `DEFAULT` profile exists locally. CI's `bundle-validate` covers both on the pull request when its token is set.
- U9 (T017 to T020): the notebooks `08`, `08b`, `08c` and the changed `05c`, including `PRIMARY KEY` on
  `pos_forecast_features`, `INSERT OVERWRITE` on a row-filtered table and `has_schema_privilege('public', ...)`: **NOT
  RUN**.

## Smoke test (T001, T002)

| Gate | Checks | Result |
| --- | --- | --- |
| S1 | a row-filtered table publishes all its rows | NOT RUN |
| S2 | the scale-to-zero project accepts the publish; a lookup works after 10 idle minutes | NOT RUN |
| S3 | a republish removes a deleted row | NOT RUN |
| S4 | each key returns its row; cold call under 10 s; the scoring principal is answered | NOT RUN |
| S5 | a key with no row gives an error and no number | NOT RUN |
| S6 | publisher connects and publishes; `run_as`; `PUBLIC` has no access to `feature_store` | NOT RUN |
| S7 | an interrupted publish leaves the previous online rows readable | NOT RUN |
| S8 | the scratch model logs through the label-frame training set and its endpoint answers | NOT RUN |
| S9 | a tagged job is found, awaited and its failure propagates; no job succeeds | NOT RUN |

`NOT RUN` does not stop local work (FR-001). A `FAIL` later stops the F14 workspace steps until the user chooses a scope
(research R11; only S3, S5, S7 and S9 have their own milder rule there).

## Checked against package sources, not a workspace

Read on 2026-12-22 from `databricks-feature-engineering` 0.21.0, `databricks-feature-lookup` 1.20.0 and `databricks-sdk`
0.180.0, plus a documentation search (default branch `production`, endpoint `primary`):

- `publish_table` takes `online_table_name` and `publish_mode="SNAPSHOT"` and returns a pipeline id, so it is
  asynchronous: the publish step polls the online copy (up to 900 s, inside the 1200 s of the publish task, which also covers `%pip install`, the restart and the publish itself) before it records anything.
- The serving lookup passes the request fields and the looked-up columns to the model.
- One documentation page says `publish_table` supports only Lakebase Provisioned instances, others describe Autoscaling
  projects. Gate S2 settles it.

## Departures from the design

- **Model signature** (research R5, spec FR-009): the client builds the signature from the training set, and a
  `signature=` argument would overwrite the inner model's. `08b` passes `output_schema` only. Expected result: the three
  request fields required, the looked-up columns listed as optional inputs, three outputs. Gate S8.
- **Postgres rights of the publisher** (contracts/deployment.md says the publish step applies them): the publish step
  cannot grant itself rights on a table it may not own. It only revokes `PUBLIC` and fails if `PUBLIC` still has access.
  If the readback is refused, the grant has to be added to `f14_setup.py` after gate S6.
- **Lakebase project permission** for the publisher: none granted, waiting for gate S6 (T021 says to add what T002 shows).
- **`trigger_serving_refresh`** takes the tag value as an argument, so that the smoke test's scratch job (`f14_smoke`) is
  never picked up by a daily run.
- **Smoke test, other identities**: it acts as the publisher and the scoring principal through scratch jobs with `run_as`
  that run the same notebook; both need read access to it.

## Local evidence (T034)

Run on 2026-12-22 with the repository's `.venv` (Python 3.11) after `uv pip install -r requirements-dev.txt`:

- `ruff check .`: all checks passed.
- `sqlfluff lint src`: passed.
- `pytest --cov --cov-fail-under=80`: 884 passed, 61 skipped; coverage 93.07% (before F14: 770 passed, 61 skipped). The
  coverage sources are `odoo/` and `apps/forecast_review/`, so the figure does not measure F14's code.
- The F14 tests (`tests/test_serving_*.py`, `test_f14_setup.py`, `test_feature_freshness_sql.py`,
  `test_access_control_sql.py`) also passed under Python 3.9 (189 tests).
- `git diff` is empty for `data/`, `src/pipeline/`, `src/forecast_lib.py` and `src/04_demand_forecast.py`.
- A search for Databricks tokens and filled `FORECAST_ENDPOINT_TOKEN` values found none, and no untracked `.env` exists.

Notebook wiring: the order of the checks inside `08b` `publish` and `deploy` (ownership first, no `feature_deploy_log` row after a
failed update or verification, the publish log only after the readback and the `PUBLIC` check) is covered by reading the code
only; the pure helpers they call (`access_plan`, `check_visible_rows`, `check_deploy_identity`, `deploy_action`,
`wait_while_updating`, `verify_served`, `check_readback`) are unit-tested. A notebook cannot be imported without `dbutils` and
`spark`.

Endpoint identity (research R9): the documentation says Model Serving grants the endpoint's own service principal `SELECT` on the
online table when the endpoint is built, and that a recreated online table loses that grant while the endpoint stays Ready.
Both statements are **NOT RUN** here (no workspace); gate S4 invokes a scratch endpoint after a publish, and `deploy` ends
with a real lookup so that the second case is loud instead of silent.
