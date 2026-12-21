# SQL test fixtures

Mirror of the raw volume layout (`odoo/<folder>/*.jsonl`) used by `tests/sql_harness.py` to run
`src/pipeline/crm_pipeline.sql` in DuckDB.

Scenario (two weekly snapshots, 2026-12-11 and 2026-12-18):

- opportunity 1: present (two extracted versions); 2: deleted between the snapshots; 3: archived (kept);
  4: created after the latest snapshot (kept); 5: present.
- company 10: present; 11: deleted; 12: archived (kept).

Tests copy this folder and add or remove snapshot files for their own scenario.

F5 additions: opportunity 1 (latest version) carries tags 1 (`S04 Nueva Cordoba`) and 2 (`Cat: Dairy`) and
`x_contract_start` 2026-12-10; the other opportunities have no start date. Tags 3 to 5 (`Cat: Snacks`,
`S05 Other Store`, `Priority customer`) are for tests that build their own opportunities.
