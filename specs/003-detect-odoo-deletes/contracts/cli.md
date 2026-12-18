# Contract: `--reconcile` mode of `odoo_extract.py`

```
python odoo/odoo_extract.py --reconcile [--out DIR] [--volume PATH]
```

- `--reconcile` selects id-snapshot mode. It cannot be combined with `--full` or `--state` (exit 2 with a one-line message).
- `--out` and `--volume` behave as in the incremental mode.
- Environment: `ODOO_URL`, `ODOO_DB`, `ODOO_API_KEY`, unchanged.
- Models: `crm.lead` and `res.partner`, in that order.
- Without `--volume` the files are written locally only.
- Never reads or writes the watermark state file.

## Exit codes
- `0`: both snapshots were written (and uploaded when `--volume` is given).
- `1`: at least one model failed after retries or its upload failed; no file is published for that model. The other model still runs.
- `2`: usage error or missing credentials, as in F2.

## Log events (JSON lines, same format as F2)
- `reconcile_model_ok`: model, id count, file path.
- `reconcile_model_failed`: model, error class, redacted message.
- `reconcile_done`: models succeeded and failed.

The incremental invocation without `--reconcile` is unchanged.
