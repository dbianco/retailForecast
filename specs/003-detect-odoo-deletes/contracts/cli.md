# Contract — `odoo/odoo_extract.py` command line (F3 additions)

Phase 1 output for [plan.md](../plan.md). This contract extends `specs/002-reliable-odoo-extractor/contracts/cli.md`. Everything not listed here is unchanged, including incremental and full runs, their options, their files and their log fields (FR-010).

## Commands

```text
python odoo/odoo_extract.py [--out DIR] [--volume PATH] [--state FILE] [--full]               # F2, unchanged
python odoo/odoo_extract.py --reconcile [--out DIR] [--volume PATH]                           # F3: id snapshots
python odoo/odoo_extract.py --approve-snapshot SNAPSHOT_ID --volume PATH [--reason TEXT]      # F3: approve a held-back snapshot
```

| Option | Default | Meaning |
|---|---|---|
| `--reconcile` | off | Read the ids of `crm.lead` and `res.partner` (companies), archived included, and write one id snapshot per model under `<out>/odoo_reconcile/snapshots/`. With `--volume`, upload each snapshot right after it is written. Never reads or writes `--state` (FR-001 to FR-009). |
| `--approve-snapshot` | none | Write `approve_<SNAPSHOT_ID>.jsonl` under `<out>/odoo_reconcile/approvals/` and upload it to `<volume>/odoo_reconcile/approvals/`. Makes no Odoo call and needs no `ODOO_API_KEY` (research R8). |
| `--reason` | none | Free text stored in the approval. Only valid with `--approve-snapshot`. |
| `--out`, `--volume` | as F2 | Same meaning, shared by all modes. |

### Argument rules (exit 2, argparse error, before any Odoo call or upload)

- `--reconcile` cannot be combined with `--full` or with `--approve-snapshot`.
- `--approve-snapshot` requires `--volume`. An approval that is never uploaded has no effect.
- `SNAPSHOT_ID` must match `^(crm_lead|res_partner)_ids_\d{8}T\d{6}Z$`.
- `--reason` without `--approve-snapshot` is an error.
- In reconcile and approve modes, `--state` is accepted but ignored: it is never opened (SC-007).

## Output streams

| Stream | Content |
|---|---|
| standard output | nothing |
| standard error | JSON lines, see [log-events.md](./log-events.md) |
| files | [snapshot-files.md](./snapshot-files.md) |

## Exit status (reconcile and approve)

| Code | When |
|---|---|
| 0 | Reconcile: every model's snapshot was published (and uploaded, if `--volume` was given). Approve: the approval file was uploaded. |
| 1 | Reconcile: a model failed, from a count mismatch, duplicate ids, an Odoo error, exhausted retries, an already existing final-named snapshot file (never overwritten) or an upload failure. The run stops at that model; earlier models stay published. Approve: the upload failed. Missing or invalid Odoo configuration in reconcile mode also exits 1. A `run_summary` with `result: "failed"` is the last log line. |
| 2 | Invalid arguments (above). |
| 130 / signal | Interrupted. The summary line is written, then `KeyboardInterrupt` is re-raised, as in F2. |

## Module constants (test seams)

| Name | Value | Purpose |
|---|---|---|
| `RECONCILE_MODELS` | `("crm.lead", "res.partner")` | Reconciled models, in order. The domains come from `MODELS` (FR-003). |
| `ID_PAGE` | `5000` | Page size of `search`. Tests lower it to exercise paging and partial reads. |
| `SNAPSHOT_ID_RE` | the pattern above | Validates approvals. |

`main(argv) -> int` stays the single entry point. Tests use the F2 seams unchanged: monkeypatch `odoo_extract.make_uploader` and use the `responses`-backed fake Odoo.

## Test check

| Item | Value |
|---|---|
| New test dependency | `duckdb` (pinned, latest with Python 3.11 wheels; 2.0.1 as of 2026-12-24) in `requirements-test.txt` |
| Command | unchanged: `python -m pytest -q --durations=5 --cov` |
| Coverage | unchanged scope (`odoo/odoo_client.py`, `odoo/odoo_extract.py`), `fail_under = 80`. The new extractor code is covered by `tests/odoo/test_reconcile.py`. |
| Time budget | the whole suite stays inside the existing 1-minute step timeout. New extractor and pipeline tests together add < 10 s. |
| Network | none |
