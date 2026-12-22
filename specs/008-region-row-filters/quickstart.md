# Validation guide

## Prerequisites
- A workspace admin creates the seven groups and three non-admin users: Centro only, `retail-hq` only, no group. Give them workspace access and use of the SQL warehouse.
- The identity that deploys and runs the job is in `retail-hq`.
- Gates G1 to G7 in [research.md](./research.md) have passed.

## Local checks
`ruff check .`, `sqlfluff lint src`, `pytest --cov --cov-fail-under=80`

## Deploy
1. Before the change, record HQ row counts and totals of the objects in [contracts/access-matrix.md](./contracts/access-matrix.md).
2. `databricks bundle deploy`, then `databricks bundle run retail_daily`. Run it a second time; both succeed.
3. The committed sample file already carries `email`, so the sample seed needs no extra step. On a workspace already deployed with a real Odoo extract from before F7, email is NULL until it is extracted again: run `python odoo/odoo_extract.py --full --volume /Volumes/workspace/retail_demo/raw` once so existing partners get an email in the next pipeline run.

## Acceptance (sign in as each user; admin results do not count)
| Check | Centro | HQ | No group |
|---|---|---|---|
| Three main tables | Centro rows only | same as recorded | 0 rows |
| `sales_metrics` totals | equal HQ filtered to Centro | as recorded | empty |
| Another region's store by name | empty | rows | empty |
| `dim_crm_customer` | Centro customers, email `***` | all, full email | 0 rows |
| `SELECT` on `silver_sales`, `gold_crm_deleted_records`, raw volume | denied | denied unless otherwise granted | denied |
| Dashboard, every page and filter list | Centro only | all | not shared, no access |
| Genie sample questions, plus one naming a Palermo store | Centro only | all | not shared, no access |
| `SELECT` on chain-wide objects (FR-013) | rows | rows | denied |

Open the dashboard as HQ and then as Centro: the second user sees no HQ figures. Record the results with the three users (SC-006).
