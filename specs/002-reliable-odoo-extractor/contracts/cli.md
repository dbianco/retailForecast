# Contract: `odoo_extract.py` command line

```
python odoo/odoo_extract.py [--out DIR] [--volume PATH] [--state FILE] [--full]
                            [--max-attempts N] [--max-wait SECONDS]
```

Existing options are unchanged. `--max-attempts` and `--max-wait` are optional positive integers (`>= 1`) overriding the `RetryPolicy` defaults (5 attempts, 30 s).

Environment: `ODOO_URL`, `ODOO_DB`, `ODOO_API_KEY` (variable names unchanged). A missing `ODOO_API_KEY` exits with code 2 and a one-line credentials message on stderr. **Behaviour change**: the current `odoo/odoo_client.py:38` raises `SystemExit("Set ODOO_API_KEY ...")`, which produces exit code 1; T027 updates it to `SystemExit(2)` so a missing key and a credentials rejection share the same exit code.

## Behaviour
- Without `--volume`: files are written locally, **no marker changes**.
- With `--volume`: each model's file is uploaded right after it is written, and its marker is committed only after the upload succeeds.
- Models are processed in the order of `MODELS`; a non-auth failure on one does not stop the rest.
- `--full` is read-only: it ignores existing entries when picking `since` values for this run, but the saved state file still starts from the previously loaded entries and only overwrites markers for models actually committed in this run (see `data-model.md` Watermark state Rules).

## Exit codes
- `0`: every model finished (including "no changes", and the local-only run).
- `1`: at least one model failed after retries, or an upload failed.
- `2`: credentials rejected (auth error), the API key is missing, or `--max-attempts` / `--max-wait` were given a value other than a positive integer (`>= 1`); non-integer, negative and zero values all take argparse's usage-error path.

## Output
- Machine-readable events on **stderr** as JSON lines (see [log-events.md](./log-events.md)). Nothing is printed to stdout.

## Python API (used by tests)
- `OdooClient(url=None, db=None, api_key=None, timeout=120, session=None, policy=None, sleep=time.sleep)`
- `run(client, out, volume, state_path, full=False, uploader=None, now=None) -> int` returns the exit code.
