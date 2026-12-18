# Quickstart: validate F3

## Prerequisites
- `pip install -r requirements-dev.txt`; Odoo running with seeded data (`odoo/README` steps) for the end-to-end check.

## 1. Automated checks (no network)
- `ruff check .`, `sqlfluff lint src`, `pytest`. Expect the new reconcile and SQL tests to pass: ids include archived records, a failing page publishes nothing, an empty kind writes the marker row.

## 2. Reconcile locally
- `python odoo/odoo_extract.py --reconcile --out ./extract`
- Expect `extract/odoo/ids_crm_lead/` and `extract/odoo/ids_res_partner/` with one file each, and exit code 0. Time it: under 30 s for 700 opportunities and 150 companies.

## 3. Deletion flow
- Upload the snapshots with `--volume /Volumes/workspace/retail_demo/raw`, run the pipeline, and note the opportunity count.
- In Odoo, delete one opportunity and archive another. Run `--reconcile` again and refresh the pipeline.
- Expect: the deleted one is gone from `silver_crm_opportunities` and pipeline totals drop by its revenue; the archived one stays; `gold_crm_deleted_records` has one `deleted` row with the detection date.

## 4. Restore and failure
- Stop Odoo mid-run or use a bad key: expect exit 1 and no new snapshot file; reporting data unchanged.
- Re-create a deleted id (or load an older snapshot): expect the row back and status `restored`.

## 5. Daily extract unchanged
- Run the normal incremental extract; output and `extract_state.json` behave as before.
