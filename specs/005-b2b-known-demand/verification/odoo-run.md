# F5 Odoo verification (local Odoo 19 Community): pending operator

Status: **pending operator**. Nothing on this page has been run. Every result field is empty until the operator runs the step on a local Odoo and fills it in. Set `ODOO_URL`, `ODOO_DB` and `ODOO_API_KEY` in the shell only; never paste them here.

## V-O1 spike: GATE G1 (tasks.md T009)

Run on a **fresh** database from `odoo/docker-compose.yml`, from the repository root:

```sh
python odoo/seed_odoo_crm.py --fields-only   # 1st run: creates 3 fields + 1 view, prints their ids
python odoo/seed_odoo_crm.py --fields-only   # 2nd run: must print the same ids and create nothing
```

Check in the Odoo UI (Settings > Technical > Fields, filter `crm.lead`, names `x_b2b_category`, `x_contract_start`, `x_contract_end`; Settings > Technical > Views, `crm.lead.form.b2b.contract`) and open any opportunity: the "B2B contract" group shows category, start and end. The view xpath is `//sheet/group[1]` position `before` (`B2B_VIEW_ARCH` in `odoo/seed_odoo_crm.py`); if Odoo 19 rejects it or the group renders in the wrong place, fix only that constant and re-run. A re-run writes the corrected arch to the installed view (it compares the arch, ignoring whitespace), so the same database can be used; reload the opportunity form and confirm the placement again after the re-run.

| Item | Result |
|---|---|
| Date, Odoo version (`odoo --version` in the container) | pending operator |
| 1st run output (ids) | pending operator |
| 2nd run output (same ids, nothing created) | pending operator |
| Group renders on the opportunity form (screenshot path, optional) | pending operator |
| xpath changed? (new value) | pending operator |
| **G1 result** (PASS / refused) | pending operator |

If field or view creation is refused: stop, escalate to the coordinator with the error text (sanitised), and do not start T030–T033 or T047–T054 (tasks.md "If G1 fails").

## V-O2 (T047): fresh database, full seed, extract, pipeline

pending operator: run the steps in tasks.md T047 and the V-O2 query in quickstart.md §3. Expected `category_mismatch = 0`, `won_bad_start = 0`, `starts_in_horizon >= 1`, `s07_active = 0`. This depends on T030–T033 (G0 + G1), so it cannot run before those tasks are done.

## V-O3 (T048), V-O4 (T049), V-O5 (T053)

pending operator: see tasks.md. For V-O4, record which watermark case applied (research R7 known limit).
