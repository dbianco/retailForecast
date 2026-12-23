# Research: Open access mode

Nothing here was run in a workspace. Where a claim depends on Databricks behaviour it says so and points to a gate in [gates.md](./gates.md).

## R1. How does one task pick between two behaviours without editing the enforced notebook?

**Decision (D1)**: two notebook sets, chosen by a job condition task on `${var.access_mode}`.
**Rationale**: the enforced notebooks must stay byte for byte as they are, and the DuckDB harness reads their `CREATE OR REPLACE FUNCTION` text directly.
**Alternatives**: (a) a widget plus `EXECUTE IMMEDIATE` around each statement: rewrites every function and grant, so enforced bytes change; (b) SQL scripting `IF` blocks: same problem, and scripting inside a job notebook with widgets is unproven on Free Edition;
(c) `notebook_path` built from the variable: the YAML text of the enforced tasks changes, and two paths per variable value need renames; (d) a flag table read by the function bodies: changes the enforced bodies.
**Unverified**: condition task and `run_if: AT_LEAST_ONE_SUCCESS` over an excluded branch on serverless Free Edition (gate O2).

## R2. How is the open `05c` kept from drifting?

**Decision (D2)**: `05c_apply_access_open.sql` is a copy with two swapped sections (group completeness checks removed, grant list replaced). `tests/test_open_access_sql.py` splits both files at their `-- COMMAND ----------` cells and asserts that every cell outside the two swapped ones is identical.
**Rationale**: a new table or filter added to `05c` fails the test until the open file gets it too; nobody forgets silently.
**Alternatives**: generate the open file from the enforced one at deploy time (a build step the repo does not have); one file with a flag (R1).

## R3. Enforced mode stays unchanged: how is that proven?

**Decision (D3)**: `tests/test_enforced_unchanged.py` holds the expected git blob hash of the four files that must not change, and of the filter and mask clauses extracted from the pipeline SQL, plus the default of `access_mode`. The expected hashes are taken from `origin/dbianco` (commit `1b90a1e`), not from `main`: F7 to F15 are merged on `dbianco` only, and `main` has neither `05_access_control.sql` nor `05c_apply_access.sql`. They are the working-tree hashes of 2026-12-24: bdd526507b148f1680438ad7e48f723012ecc5e4 (05_access_control.sql), cb8f5c75af33fa47483ab1ea4f9f17b0e55cd972 (05c_apply_access.sql), a4ce7023f880b163f32208e09c904674090d1a58 (retail_pipeline.sql), 4ddaae6a7c2c1007b636841b392d17b16ae524ae (crm_pipeline.sql).
**Rationale**: a pure diff check in review is not repeatable; a hash fails in CI on any edit, including whitespace.
**Alternative**: compare with `git show origin/main:<file>`: needs history in CI (`fetch-depth`), more fragile than constants. A deliberate future change of an enforced file updates the constant in the same commit.

## R4. Which completeness checks of `05c` depend on groups?

**Decision (D4)**: of the first three assertions, two exist only to catch a refresh run by an identity outside `retail-hq` that built partial tables: the stores of `gold_store_b2b_monthly` and the rows with a store but no region. In `open` mode the filters return true for every identity, so those partial builds cannot occur; both are group-dependent by purpose and skipped, as FR-008 allows. The third, the retail revenue of `gold_store_b2b_monthly` against `gold_daily_sales`, is a data check that stays meaningful whatever the filters do, so it is **kept** with a message that names no group (FR-008 forbids skipping a check that does not depend on groups). The two F15 coverage checks do not depend on groups and stay: four checks run in `open` mode, two are dropped.
**Alternative**: drop all three: simpler, but it silently removes a data check that has nothing to do with groups. Rejected. Keeping all five: the two group-bound messages would send a reader to a group that cannot exist. Rejected for clarity.

## R5. Settled open questions

**F14 `check_deploy_identity` in open mode (D5a)**: unchanged and still applied. It compares the current user with the owner of `pos_forecast_features`, not group membership, so it needs no group and stays a useful guard against a deploy by the wrong identity. `check_visible_rows` also passes unchanged (open filters show every row, so seen equals built).
Left alone and recorded as out of scope: the `retail-hq` invoke grant of the endpoint (`serving_lib.access_plan`), the publisher's group assertion in `f14_smoke_test.py`, and `f14_setup.py`. They live in `serving/`, which the default Free Edition run does not deploy (`refresh_serving` then does nothing), and they need principals the workspace may not have. **Defined behaviour in open mode (FR-012)**: `refresh_serving` finds no serving job and does nothing, so the daily run finishes and the endpoint is simply not deployed; anyone who deploys `serving/` by hand in open mode must still have the `retail-hq` group and the principals, because F7b does not change those files. **Not verified in open mode**; listed as a limit in [gates.md](./gates.md).

**F9 `retail-hq` rule in open mode (D5b)**: the review app has no group rule (it reads with the signed-in user's token, so every user sees every store and can propose a change for any region; this is part of the README warning). The only `retail-hq` rule is the sync guard `GUARD_SQL` in `approval_sync_lib.py`, which protects against a filtered, partial read. In open mode that cannot happen and the group does not exist, so `06_sync_approvals.py` gets a widget `access_mode` (default `enforced`) and skips the guard only when it is `open`. Default behaviour and the SQL string are unchanged and tested.

**F10 write-back (D5c)**: `odoo_writeback.py` aborts when the identity is not in `retail-hq`. Same reasoning: a flag `--access-mode` (default `enforced`) skips that check only. No new default.

**G7 (D8)**: whether Free Edition accepts `WITH ROW FILTER` and `MASK` on pipeline materialized views at all is unknown. If refused, the gate fails and is written down with the error; the pipeline SQL is not edited to avoid it (FR-006, FR-014).

## R6. Dashboard readers

**Decision (D6)**: `retail_dashboard.permissions` names seven groups; a deploy on a workspace without them fails before any task runs. They move to a complex variable `dashboard_readers` with the same seven entries as the default. The `open` choice uses the workspace group `users`.
**Rationale**: a bundle list cannot be conditional on another variable, so the reader list is its own variable; the README gives the open deploy command with both values.
**Unverified**: that the CLI accepts `group_name: users` and a complex variable here (checked locally only with `bundle validate` and a named profile; NOT RUN).

## R7. Switching back (D7)

Redeploy with `access_mode=enforced` on a workspace that has the groups. The enforced `access_functions` replaces the three bodies; the enforced `apply_access` adds the seven group grants. No table is recreated and no data is loaded, so row counts do not change (SC-006). Grants to `account users` made in open mode stay; filtered tables then show those users no rows (the F7 behaviour for a user in no group) but chain-wide objects remain readable by them until revoked by hand. The README says so (unverified: gate O6).

## R8. What is the identity of a "non-owner" reader on Free Edition?

**Decision**: any second workspace user the owner invites, reading through the `account users` grant. SC-003 is the query count above 0. No user is named here. NOT RUN.
