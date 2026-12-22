# Review — plan — 2026-12-21

verdict: PASS

## Summary
The plan covers the F10 scope and acceptance criteria and follows the spec, with one recorded deviation (no `databricks.yml` job task, D6) and no blocking problem; the warnings below should be handled in tasks.

## Findings
- category: coherence
  severity: warn
  detail: contracts/writeback-cli.md says to "read partners (scored ids plus any carrying a health tag, archived included)", with no company restriction, so an individual contact tagged by hand would have the tag removed. spec.md FR-012 limits removal to "Companies that carry a health tag but have no score". Restrict the tag-carrying read to `is_company = true`, or state that health tags are also removed from individuals.
- category: coherence
  severity: warn
  detail: plan.md "Project Structure" lists only "translate array_except" for `tests/sql_harness.py`, but research.md D2 defines windows as `DATEDIFF(as_of_date, date)`. The harness rewrites only `DATEDIFF(CAST(x AS DATE), CAST(y AS DATE))`, and DuckDB rejects the two-argument form (checked: BinderException). Write the view in the form the harness already handles, or add the translation to the task.
- category: coverage
  severity: warn
  detail: docs/plan.md "How to run each feature" item 7 requires updating "`genie/genie_space_setup.md` when tables change". The feature adds `gold_customer_health`, and plan.md "Source Code" does not list that file.
- category: gaps
  severity: warn
  detail: quickstart.md "Live" steps cannot be followed as written. Step 9 runs the extract and pipeline "after the first live write there" against the source database, but the first write on the real database is only step 10. Step 10 also omits creating the write-back user and API key in the real database, which `setup_writeback.py` does not create (contract: "It creates no user and no key").
- category: gaps
  severity: warn
  detail: F10 requires testing "against a separate Odoo database first". quickstart.md step 2 says "Duplicate the Odoo database" without saying how, and `odoo/docker-compose.yml` runs with `--no-database-list`, so the usual database manager page is not available. Document the duplication commands (database and filestore) in the README task, as FR-020 asks.

## Checklist
- Coverage of F10 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
