# F5 follow-up brief: make the retail bundle self-seed

Input for the F5 doc-coordinator run. Authored after F4 (PR #6, merged
into `dbianco`) when the F4 quickstart dry-run surfaced that
`bundle run retail_daily` cannot complete on a fresh workspace.

## Context

F4 landed the prediction-interval work on `dbianco`. T026 (quickstart
steps 2-5 in a live Databricks workspace) was ticked with a NOT RUN
note and attempted on 2026-12-21 against
`https://dbc-a9b1fc5c-bc8a.cloud.databricks.com`:

- `databricks bundle validate --target dev`: OK.
- `databricks bundle deploy --target dev`: OK — created
  `pipelines.retail_pipeline` and `jobs.retail_daily` under
  `/Workspace/Users/dbiancostoneroosterinc@gmail.com/.bundle/retail-demo/dev/`.
- `databricks bundle run retail_daily --target dev`: FAIL after ~11 min
  of pipeline analysis retries. Task `refresh_pipeline` reports
  `UC_VOLUME_NOT_FOUND: Volume workspace.retail_demo.raw does not
  exist` against all 9 bronze/dim flows in
  `src/pipeline/retail_pipeline.sql` and `src/pipeline/crm_pipeline.sql`.

Root cause: the bundle creates the pipeline and the job but neither the
Unity Catalog schema (`retail_demo`) nor the volume (`raw`) nor the raw
CSV seed that the pipeline SQL reads from
`/Volumes/workspace/retail_demo/raw/`. Those are left as manual setup:

- `src/00_setup.sql` — `CREATE SCHEMA IF NOT EXISTS` + `CREATE VOLUME
  IF NOT EXISTS` (idempotent as written).
- `src/01_generate_data.py` — synthetic CSV generator; writes stores,
  products, promotions and sales under the volume, one file per month.
  Deterministic output per run (same `MONTHS_TO_WRITE`), so re-running
  overwrites the same filenames with the same content.

`README.md` documents the manual steps; the bundle does not.

## Goal

A fresh Databricks workspace can go from `git clone` to a successful
end-to-end `databricks bundle run retail_daily` without a human running
anything else. This is also what unlocks F4 T026 and any future
acceptance run of the quickstart.

## Non-goals

- Changing anything in the pipeline SQL, the forecast notebook, or the
  F3/F4 feature code. The gap is purely in the bundle wiring.
- Replacing the UC `workspace` catalog / `retail_demo` schema / `raw`
  volume names. The pipeline, the dashboard, Genie and the quickstart
  all refer to them.
- Supporting non-Free-Edition workspaces beyond what already works
  (catalog / schema remain `${var.catalog}` / `${var.schema}`).
- Live Odoo ingestion or CRM seeding. F3 already writes the CRM seed
  from the Odoo extractor; bootstrapping a workspace without Odoo is
  fine for this feature's success criteria.

## Candidate shapes and recommended pick

Both shapes keep `00_setup.sql` and `01_generate_data.py` as the
authoritative seed logic and only change `databricks.yml` plus (in
Shape A) the dependency order of the daily job.

**Shape A — self-seed inside `retail_daily` (recommended).**

Add two tasks to `retail_daily` ahead of `refresh_pipeline`:

- `setup_schema`: `notebook_task` on `src/00_setup.sql`, no depends_on.
- `seed_data`: `notebook_task` on `src/01_generate_data.py`,
  `depends_on: [{ task_key: setup_schema }]`.
- `refresh_pipeline`: add `depends_on: [{ task_key: seed_data }]`.

Both tasks are idempotent by design, so running them every day is
cheap and keeps the first run of a fresh workspace honest. Serverless
compute matches the existing `refresh_pipeline` task. The quickstart's
"one bundle run" claim becomes true.

**Shape B — separate `retail_setup` job, PAUSED.**

Add a second job `retail_setup` holding only `setup_schema` +
`seed_data`, `pause_status: PAUSED`, scheduled off. The user runs
`databricks bundle run retail_setup` once per workspace. `retail_daily`
is unchanged.

Lower coupling and keeps the daily job slim, at the cost of a human
step on every fresh workspace and a README note that must stay in
sync with the bundle.

**Pick: Shape A.** Simpler acceptance (one `bundle run`), zero
regressions for established workspaces (idempotent tasks), and it is
the only shape that makes F4 T026 pass without a prerequisite.

## Acceptance criteria

- A fresh workspace with only the catalog `workspace` (Free Edition
  default) can run `databricks bundle deploy --target dev` and then
  `databricks bundle run retail_daily --target dev` to completion
  without any other manual step.
- Second and subsequent runs still complete, with no duplicate rows,
  broken schema, or re-created volume. Verify by counting
  `/Volumes/workspace/retail_demo/raw/sales/` CSV files before and
  after a re-run: unchanged.
- End-to-end runtime of `retail_daily` on Free Edition is recorded in
  `README.md` for the F4 T026 close-out.

## Open questions for the spec-kit flow

- Does `src/01_generate_data.py` need any `base_parameters` in the
  bundle task to pick up the volume path, or does `dbutils.widgets`
  default to `/Volumes/workspace/retail_demo/raw` without override?
- Should the daily schedule stay `PAUSED` after the follow-up, or
  unpause it as part of F5? Default: keep `PAUSED`, out of scope.
- Does Free Edition charge for the seeding tasks on every run in a way
  that would push users toward Shape B? If yes, document it in the
  plan; if no, Shape A as recommended.

## Pointers

- Bundle: `databricks.yml` — resources, tasks, variables.
- Setup: `src/00_setup.sql` — schema + volume DDL.
- Seed: `src/01_generate_data.py` and `src/generate_data_lib.py` —
  synthetic generator; `MONTHS_TO_WRITE` constant drives volume size.
- Pipeline consumers: `src/pipeline/retail_pipeline.sql` and
  `src/pipeline/crm_pipeline.sql` — bronze flows that fail without the
  volume.
- Downstream: `src/04_demand_forecast.py` — reads the gold tables
  produced by the pipeline; unaffected by this feature.
- Prior art: F3 `specs/003-detect-odoo-deletes/` (DuckDB SQL test
  harness introduced in Phase 2 Foundational); F4
  `specs/004-forecast-prediction-intervals/` (this feature's parent).
- Attempt report: F4 PR
  https://github.com/dbianco/retailForecast/pull/6 — "Deferred" and
  "Follow-up" sections.
