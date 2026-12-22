# Quickstart: validate the customer health score

Commands and events: [contracts/writeback-cli.md](./contracts/writeback-cli.md). Columns: [data-model.md](./data-model.md).

## Offline (CI)

```bash
pip install -r requirements-dev.txt
ruff check . && sqlfluff lint src && pytest --cov --cov-fail-under=80
```

Expected: score figures match hand-computed fixtures; industry unchanged with a health tag first; a second write-back against the fake
Odoo sends no `write`; dry run sends none.

## Live (operator; gates in research.md)

Record every result in [gates.md](./gates.md). `<test>` is the duplicate database, for example `retail_crm_test`.

1. Deploy and refresh, **before any write to Odoo**: the pipeline with the industry change must be live before a health tag reaches
   any database. On the demo workspace: `databricks bundle deploy && databricks bundle run retail_daily`. On a workspace fed by a
   real Odoo, refresh the pipeline only (the job's `seed_odoo` task copies sample files), THEN run `src/05c_apply_access.sql` so the
   new `gold_customer_health` grant is applied (the pipeline alone does not re-run it). Check a few rows of
   `gold_customer_health` by hand (G6).
2. Duplicate the Odoo database and its filestore (README, "Customer health score in Odoo"), then
   `python odoo/setup_writeback.py --db <test>`.
3. In `<test>`, create an internal user with only `Health write-back`, create its API key, and set `ODOO_WRITEBACK_API_KEY`
   (G1, G4).
4. `python odoo/odoo_writeback.py --db <test> --warehouse-id <id> --dry-run`: changes listed, Odoo untouched.
5. Same without `--dry-run`: the updated companies equal the dry-run list; every scored company has one health tag (G2, G5).
   `duration_s` in `run_finished` is under 120 (SC-006).
6. Run again: `updated = 0`.
7. Add a second health tag to one company by hand and run again: exactly the right one remains.
8. With the write-back key, try to edit an opportunity and a user: both refused (G3).
9. Only after G1 to G6 pass, on the real database: run `python odoo/setup_writeback.py`, create the write-back user and its API key
   there (the setup creates neither), set `ODOO_WRITEBACK_API_KEY`, then dry-run and run.
10. After that first write, run the extract and refresh the pipeline: industries are unchanged.
