# Quickstart: validate F16

## A. Offline (no workspace)

1. `pip install -r requirements-dev.txt`
2. `ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`.

Expected: description cleaning cases; other sample values unchanged; labels and digest states per
[contracts/views.md](./contracts/views.md); a second fill makes 0 stand-in calls; one new text makes 1; a changed prompt
removes and recomputes everything; a request with no pin fails; a one-region reader sees no other region, also after an
opportunity moves (enforced functions); with the open functions a user in no group sees every region and the fill runs;
the two grant notebooks grant the same objects; the dashboard file matches the query file.

3. Demo: `python scripts/f16_local_demo.py`. It runs the fill twice on fixtures with a stand-in for the model and prints
   the call counts (above 0, then 0) and the rows the two widgets would show. The answers are canned, **not AI output**.

## B. Workspace (NOT RUN; see [gates.md](./gates.md))

With the profile the user names (never `DEFAULT`). The commands are for open access mode, the only one a Free Edition
workspace without account groups can run; **it has no regional access control**. On a workspace with the groups, drop
`-t open`.

1. Run `scripts/f16_smoke_test.py` as a notebook; record G1 to G3.
2. `databricks bundle deploy --profile <name> -t open`, then `databricks bundle run retail_daily --profile <name> -t open`.
3. Only on a workspace that had already run the pipeline: after that run,
   `databricks bundle run retail_pipeline --full-refresh table:bronze_odoo_crm_lead --profile <name> -t open` (research R9;
   syntax from the CLI 1.32 help, not run), run `retail_daily` again, and check that `silver_crm_opportunities` has non-NULL `description_text`
   values (G8).
4. Read `crm_ai_run_log`: the run that labels must have `sentiment_calls` above 0. Run the job again in the same week and
   check `sentiment_calls = 0` and `digest_calls = 0` (G5).
5. Open the dashboard, page B2B; refresh three times and compare (G7).
6. Open mode: as a user who owns no table, read both views and the run log, and check that the cache tables are refused
   (G11).
7. Enforced mode only (needs the account groups; otherwise G6 and G12 stay NOT RUN). Have the job identity in `retail-hq`,
   one user in a single region group and nothing else. If the deployment ran in open mode before, first revoke the
   `account users` grants as the README "Switching modes" says. Deploy and run without `-t open` (step 2).
   - G12: `crm_ai_grants` ran and `crm_ai_grants_open` was excluded; `SHOW GRANTS ON TABLE
     workspace.retail_demo.crm_ai_run_log` lists the seven groups and not `account users`; the region user reads it. That
     user then runs `src/09b_crm_ai_fill.py`: it must stop at the guard, with no new run log row. A refusal for another
     reason (for example no `EXECUTE` on the function) is recorded as such, not as a pass.
   - G6: the region user reads both views and sees only that region, in the list and in the digest, and is refused both
     cache tables.
