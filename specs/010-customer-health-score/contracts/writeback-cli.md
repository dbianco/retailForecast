# Contract: write-back and setup commands

## `python odoo/odoo_writeback.py`

| Option | Default | Meaning |
|---|---|---|
| `--dry-run` | off | read and plan, send no `write` |
| `--warehouse-id` | `DATABRICKS_WAREHOUSE_ID` | required |
| `--catalog`, `--schema` | `workspace`, `retail_demo` | location of `gold_customer_health`; accepted only if they are plain identifiers |
| `--db` | `ODOO_DB` | target Odoo database (use a duplicate of the source database to test) |

Environment (or `odoo/.env`): `ODOO_URL`, `ODOO_DB`, `ODOO_WRITEBACK_API_KEY`. It never falls back to `ODOO_API_KEY` (FR-018).
A test database must be a **duplicate** of the database the extract reads: the score table holds that database's partner ids.

Order: check credentials variable → check `retail-hq` and read the table (research D6) → look up the three tags → read partners
(scored ids plus any carrying a health tag, archived included) → plan → apply.

Events (JSON lines on stderr, key redacted, via `jsonlog.emit`):

| Event | Fields |
|---|---|
| `run_started` | `mode` (`dry_run` or `live`), `url`, `db` |
| `would_update` / `updated` | `customer_id`, `health_level` (null when removed; not `level`, which is the log severity of every line), `removed_tag_ids`, `added_tag_id` |
| `skipped` | `customer_id`, `reason` |
| `failed` | `customer_id`, `status`, `error` |
| `run_aborted` | `reason` |
| `run_finished` | `updated`, `unchanged`, `skipped`, `failed`, `exit_code`, `duration_s` |

Unchanged companies are only counted. In a dry run `updated` counts the planned changes.

| Exit | Meaning |
|---|---|
| 0 | finished, no failure |
| 1 | a company failed, or a precondition stopped the run (table empty, unreadable or partial, not `retail-hq`, tag missing) |
| 2 | Odoo or Databricks credentials missing or rejected |

## `python odoo/setup_writeback.py`

Uses the admin `ODOO_API_KEY`; takes `--db`. Creates, only when absent, the three tags, the group `Health write-back` and its two
access rows. Safe to repeat. It creates no user and no key. Exit codes: 0, 1, 2 as above.
