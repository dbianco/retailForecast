# Research: Customer Health Score Written Back to Odoo

Each entry is a decision for the plan. Statements about how a live Odoo or Databricks behaves come from the existing code and product
knowledge, not from a run; those that matter are gates in the last section.

## D1. Where the score is built

- **Decision**: a materialized view `gold_customer_health` in `src/pipeline/crm_pipeline.sql`, built from `silver_crm_opportunities`
  (`type = 'opportunity'`) inner-joined to `dim_crm_customer`.
- **Rationale**: silver already drops records deleted in Odoo (FR-007) and keeps archived lost deals; `dim_crm_customer` holds only
  companies and already computes `regions` with the FR-008 rule. An opportunity linked to an individual contact joins to nothing.
- **Alternatives**: a notebook table (needs `ALTER TABLE` filters and a job task for no gain); reading `gold_crm_opportunities`
  (it is row-filtered and adds columns the score does not use).

## D2. Reference date and windows

- **Decision**: `as_of_date` is the greatest opened or closed date over all opportunities. A date is inside an N-day window when
  `0 <= DATEDIFF(as_of_date, date) < N`; "won 180 days ago or less" is `days_since_last_won <= 180`. The previous rate window is
  days 180 to 359. Dates are the UTC dates of the Odoo timestamps. All limits live in one `params` CTE of the view (FR-005).
- **Rationale**: depends only on data (FR-006).

## D3. Rule details left open by the spec

- Win rate = won / (won + lost) by closing date; no decided deal in a period gives NULL, trend `unknown`, no point.
- A recent rate of 0% against a previous 0% earns NO point (c): FR-004 requires "both known AND at least one of the two above 0%",
  so a company that has only ever lost is not rewarded for being stable at the bottom. The specify review flagged the earlier
  "equal to or above" phrasing and the coordinator confirmed this tightening on 2026-12-21. The sales team can relax it back by
  dropping the "above 0%" clause.
- A never-won company has NULL `days_since_last_won` and no point for (d).
- Open pipeline = `status = 'pending'` and `active`.

## D4. Money totals across regions

- **Decision**: follow FR-008 as written: one row per company with totals over all its opportunities, visible to a user of any of its
  regions.
- **Consequence**: a region user can see amounts that include other regions' deals, which is wider than F7's per-region tables. It only
  happens for companies with opportunities in more than one region. Recorded as an accepted risk; the alternative is one row per
  company and region, which contradicts FR-001.

## D5. Health tags and the industry column

- **Finding**: `dim_crm_customer.industry` is the first element of `category_id`. A health tag can come first (Odoo orders contact tags
  by name, and `Health: ...` sorts before `Hotel`, `Office`, `Restaurant` and `School`), which would blank or change the industry.
- **Decision**: `dim_crm_industry` excludes the three health names, and `dim_crm_customer` removes the health tag ids with
  `array_except` before taking the first element (FR-013). The order of the other tags is unchanged.
- **Alternative rejected**: filtering only `dim_crm_industry` leaves the industry NULL whenever a health tag is first.

## D6. Where the write-back runs and how it reads the score

- **Decision**: `odoo/odoo_writeback.py` on the machine that runs the extract; no job task in `databricks.yml` (a recorded deviation
  from the F10 entry: Free Edition cannot reach a private Odoo). It reads through the Databricks SDK statement execution API on a SQL
  warehouse (`databricks-sdk`, already in `odoo/requirements.txt`), with the operator's `databricks auth login`.
- **Completeness** (FR-008a, FR-012): first `SELECT is_account_group_member('retail-hq')`; anything but true stops the run. Then the
  table is read; the run stops unless the statement succeeded, the result is not truncated, every chunk was fetched, the row count
  equals the manifest total and is above zero, ids are unique and every level is one of the three.
- **Alternative rejected**: exporting a file to the volume would bypass the row filters and the identity check.

## D7. Writing tags

- **Decision**: one `res.partner` `write` per company that differs, with commands `[3, old_id]` and `[4, new_id]`. Only health tag ids
  appear in the commands, so other tags cannot change (FR-010).
- **Rationale**: per-company failures (FR-014). The commands are idempotent, so the client's retry with backoff is safe (unlike
  `create`), and a later run finishes an interrupted one. 150 calls fit well inside 2 minutes.
- **Deleted in Odoo**: a company in the table that Odoo no longer returns is logged as `skipped` and does not fail the run (the spec
  allows either). Failing would keep every run red until the next weekly reconcile.

## D8. 401 and 403 are different for writes

- **Finding**: `OdooClient._once` raises `OdooAuthError` for both 401 and 403. Odoo answers 403 to an access rule refusing one record,
  so one rejected update would look like bad credentials and stop the run.
- **Decision**: `OdooAuthError` gains `status`. The initial reads treat both as fatal (exit 2). During writes, 401 stops the run and 403
  marks that company failed and continues (spec story 3, scenario 2). The extract keeps its behaviour.

## D9. The dedicated account

- **Decision**: a setup script, run once with the admin key, creates the three tags, a group `Health write-back` and two access rows
  for it (`res.partner`: read, write; `res.partner.category`: read), all as standard records, with no module (FR-017). The operator then
  creates an internal user with that group only and its API key.
- **Rationale**: the standard "Contact Creation" group would also allow creating and deleting contacts and tags.
- **What remains possible** (FR-018, to document): edit any field of any contact, and everything an internal user can read or do by
  default. It cannot create or delete contacts, create tags, touch opportunities or manage users.
- **Alternative**: "Contact Creation" (simpler, much wider).

## D10. Tags missing or duplicated

A missing health tag stops the run before any write and names it; the write-back never creates tags. With several tags of the same
name, the lowest id is the one assigned and the others count as wrong health tags, so they are removed.

## Gates that need a live system (not run during planning)

| Gate | Check | If it fails |
|---|---|---|
| G1 | The setup script's group and access rows give a new internal user write on contacts, and Odoo 19 accepts them over JSON-2 | Fall back to "Contact Creation" and document the wider rights |
| G2 | `write` with `[3, id]` and `[4, id]` on `category_id` works through JSON-2 and bumps `write_date` | Use `[6, 0, ids]` built from the tags just read |
| G3 | The account is refused `crm.lead` writes and user management, with HTTP 403 | Tighten the group; adjust D8 to the status seen |
| G4 | API key lifetime for a non-admin user covers scheduled runs | Set the group's maximum key duration or document renewal |
| G5 | The statement execution read returns every row for a `retail-hq` member on a Free Edition warehouse | Fix the reader before any live write |
| G6 | `array_except` and the new view run in the pipeline, and a region user sees only its companies | Fix the SQL; DuckDB only checks the logic |
