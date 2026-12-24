# F16 gates

No workspace was touched: no profile was named, and `DEFAULT` is never used. Every gate below is **NOT RUN**.

The only workspace available is Free Edition with no account groups, so G1 to G5, G7, G8, G10 and G11 can run there only in
open access mode, which has **no regional access control**. Record the mode with each result. G6 and G12 need a workspace
with account groups (procedure: [quickstart](./quickstart.md) B step 7). F16 also depends on the F7b gates ([016](../016-open-access-mode/gates.md)), all NOT RUN, G7 of F7 (row
filters on pipeline tables) included.

| Gate | Check | Result |
| --- | --- | --- |
| G1 | the pinned model answers one classification and one three-row summary on Free Edition; calls and quota messages recorded | NOT RUN |
| G2 | `modelParameters` and `failOnError` work on serverless; struct fields are `response` and `errorMessage` | FAIL, corrected (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): `modelParameters` and `failOnError` work, but the struct fields are `result` and `errorMessage`, not `response`; the first run failed every call. Fixed in `crm_ai_lib.unpack_answers` |
| G3 | the job identity may query the `system.ai` model service | PASS (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): the job identity ran `ai_query` with the model `system.ai.meta-llama-3-3-70b-instruct` (the endpoint `databricks-meta-llama-3-3-70b-instruct` also answers) |
| G4 | setup SQL, row filters and `DELETE` / `UPDATE` / `INSERT` on filtered caches run | PARTIAL (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): setup SQL, views and `INSERT` into both caches ran; `DELETE` and `UPDATE` on a filtered cache were not exercised |
| G5 | a full job run stores results; a second run in the same week makes 0 calls (SC-002) | PARTIAL (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): a run stored 599 sentiment labels (30 calls, 0 failed) and 6 digests; a second run made 0 digest calls (reused 6). A second run of the sentiment fill was not repeated |
| G6 | enforced mode: a one-region user sees only that region through the views and cannot read the caches (SC-005) | NOT RUN |
| G7 | both widgets render and stay identical over three refreshes (SC-001) | NOT RUN |
| G8 | on an existing deployment, description **values** reach `silver_crm_opportunities.description_text` after the full refresh of `bronze_odoo_crm_lead` (research R9): the non-NULL count is above 0, not only that the column exists | PASS (2026-12-24, open mode (no regional access control), Free Edition, profile DEFAULT): after a full refresh of `bronze_odoo_crm_lead` (the volume file was already correct), `silver_crm_opportunities.description_text` has 599 non-NULL values of 703 |
| G9 | a live Odoo returns `description` and the extract carries it (not a workspace gate) | NOT RUN |
| G10 | open mode: `retail_daily` finishes; `crm_ai_setup` runs although one apply branch is excluded, and only `crm_ai_grants_open` of the grant pair runs (SC-007) | NOT RUN |
| G11 | open mode: the fill passes its guard with no group; a user who owns no table reads both views and `crm_ai_run_log` and is refused both caches | NOT RUN |
| G12 | enforced mode: `crm_ai_grants` runs, the seven groups read `crm_ai_run_log`, and the fill stops for an identity outside `retail-hq` | NOT RUN |

`databricks bundle validate --profile <name>`: NOT RUN. `databricks bundle validate --profile <name> -t open`: NOT RUN. Both need
an authenticated profile.

## Workspace tasks (2026-12-23)

The run was told never to use a Databricks profile, so none was asked for.

| Task | Gates | Result |
| --- | --- | --- |
| T002 | G1, G2, G3 | NOT RUN (`scripts/f16_smoke_test.py` written, never run; no calls made, no quota message) |
| T034 | G2 to G5, G8, G10 | NOT RUN |
| T035 | G6, G7, G11, G12 | NOT RUN |
| T036 | G9 | NOT RUN |

`ai_query`, DDL and view syntax follows the documentation read in [research](./research.md) on 2026-12-23. It was checked
with sqlfluff and, translated, in DuckDB, never on Databricks. `listagg ... WITHIN GROUP` needs Runtime 16.4 or above (G4).

## Local checks

Run on 2026-12-23 with Python 3.11 and `requirements-dev.txt`.

| Check | Result |
| --- | --- |
| `pytest --no-cov -q` | 1220 passed, 63 skipped |
| `pytest --cov --cov-fail-under=80` | passed, total coverage 93.34% |
| `ruff check .` | passed |
| `sqlfluff lint src` | passed |
| `git diff` of the two `05_access_control*.sql`, the two `05c` notebooks, the retail pipeline | unchanged |
| `git status data/` | only the `description` key of the `data/odoo/crm_lead` file |
| Secrets in the diff | none found by a pattern search of the added lines |

Skipped tests need services this run did not have (Postgres, streaming, dashboard queries DuckDB cannot parse).

## Unverified platform assumptions found while implementing

- `09b_crm_ai_fill.py` reads `09_crm_ai_setup.sql` from its working directory, as F15 reads `07_catalog_documents.sql`. The
  bundle imports a file with a notebook header as a notebook; whether it is then readable under that name is untested (G4).
- The fill passes model output to SQL through named parameter markers of `spark.sql`, a NULL region included (G4).
