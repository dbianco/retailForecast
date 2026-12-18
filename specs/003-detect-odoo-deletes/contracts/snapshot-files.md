# Contract: id snapshot files

Producer: `odoo_extract.py --reconcile`. Consumer: `src/pipeline/crm_pipeline.sql`.

- Folder: `odoo/ids_crm_lead/` and `odoo/ids_res_partner/` in the `raw` volume.
- File name: `<model>_ids_<YYYYMMDDTHHMMSSZ>.jsonl`.
- Format: JSON Lines, UTF-8, one object per line.

```json
{"id": 41, "model": "crm.lead", "snapshot_at": "2026-12-18T06:00:00+00:00"}
```

- `snapshot_at` is identical on every line and is taken before the first request of that model.
- An empty CRM kind: a single line with `"id": null`.
- A file is complete or absent. Consumers may treat the file with the latest `snapshot_at` per model as authoritative.
- Files are never edited. Older files are kept as history.
