# SQL test fixtures

Mirror of the raw volume layout (`odoo/<folder>/*.jsonl`) used by `tests/sql_harness.py` to run
`src/pipeline/crm_pipeline.sql` in DuckDB.

Scenario (two weekly snapshots, 2026-12-11 and 2026-12-18):

- opportunity 1: present (two extracted versions); 2: deleted between the snapshots; 3: archived (kept);
  4: created after the latest snapshot (kept); 5: present.
- company 10: present; 11: deleted; 12: archived (kept).

Tests copy this folder and add or remove snapshot files for their own scenario.
