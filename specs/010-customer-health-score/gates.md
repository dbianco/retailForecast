# Live gates: customer health score (T027)

Status on 2026-12-22: **none run.** No Odoo instance, Databricks workspace or user-chosen profile was available to the
implementing agent. Nothing was deployed, and no database was written to. Steps: [quickstart.md](./quickstart.md) "Live".

| Gate | Check | Result |
|---|---|---|
| G1 | The setup script's group and access rows let a new internal user write contacts over JSON-2 | not run |
| G2 | `write` with `[3, id]` and `[4, id]` on `category_id` works and bumps `write_date` | not run |
| G3 | The account is refused `crm.lead` writes and user management, with HTTP 403 | not run |
| G4 | A non-administrator API key lasts long enough for scheduled runs | not run |
| G5 | The statement execution read returns every row for a `retail-hq` member | not run (reader tested against a fake; SDK names checked against databricks-sdk 0.102.0) |
| G6 | `array_except` and `gold_customer_health` run in the pipeline, and a region user sees only its companies | not run (logic checked in DuckDB) |

Also not run: the database duplication commands of the README, and the run-time target of SC-006 (under 2 minutes for 150
companies).

No write to the real database before G1 to G6 pass on a duplicate.

## G5 blocked on Free Edition — 2026-12-22

The Free Edition workspace used for F1-F6/F8 fails F7's G1 (see `specs/008-region-row-filters/gates.md`, "G1 attempted on Free Edition"), so `retail_can_see_any_region` does not resolve to the intended behaviour and the row filter on `gold_customer_health` cannot be verified. The F10 bundle redeploy does not run on this workspace; the table and its grant stay unapplied until the deploy moves to a Standard/Premium/Enterprise workspace. F10 code is correct against the DuckDB harness and the fake Odoo, but the pipeline-side gates (G5, G6) are deferred to the same event as F7's G1-G7.
