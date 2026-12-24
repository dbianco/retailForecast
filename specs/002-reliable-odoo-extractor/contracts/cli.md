# Contract — `odoo/odoo_extract.py` command line, environment and test check

Phase 1 output for [plan.md](../plan.md). What a scheduler, a developer or CI can rely on.

## Command

```text
python odoo/odoo_extract.py [--out DIR] [--volume PATH] [--state FILE] [--full]
```

| Option | Default | Meaning | Changed by F2 |
|---|---|---|---|
| `--out` | `./extract` | Local output folder | No |
| `--volume` | none | Unity Catalog volume to upload to, e.g. `/Volumes/workspace/retail_demo/raw` | Watermarks are saved only when this is given, one model at a time after its upload |
| `--state` | `odoo/extract_state.json` | Watermark state file | Never created or written without `--volume`; written atomically |
| `--full` | off | Ignore watermarks in requests, extract everything | Previous watermarks of models with no rows are kept; an unreadable state file is tolerated |

No option is added, removed or renamed (FR-022). The usage text (module docstring and `--help` descriptions) states the watermark rule and that progress is written as JSON lines to standard error (FR-023).

## Output streams

| Stream | Content |
|---|---|
| standard output | nothing |
| standard error | one JSON object per line, see [log-events.md](./log-events.md); argparse usage errors stay plain text |
| files | as in [data-model.md §2](../data-model.md#2-model-extract-file) (unchanged) |

## Exit status

| Code | When |
|---|---|
| 0 | every model processed; uploads (if `--volume`) succeeded |
| 1 | any failure that stopped the run: missing or rejected API key, invalid retry setting, Odoo error, exhausted retries, upload failure, unreadable state without `--full`, failed state save. A `run_summary` with `result: "failed"` is the last log line. |
| 2 | invalid command-line arguments (argparse, unchanged) |
| 130 / signal | interrupted (`KeyboardInterrupt` re-raised after the summary line) |

## Environment variables

| Variable | Default | Status |
|---|---|---|
| `ODOO_URL` | `http://localhost:8069` | existing |
| `ODOO_DB` | `retail_crm` | existing |
| `ODOO_API_KEY` | none (required) | existing |
| `ODOO_RETRY_ATTEMPTS` | `5` | new, integer ≥ 1, attempts in total |
| `ODOO_RETRY_BASE_SECONDS` | `1` | new, number ≥ 0 |
| `ODOO_RETRY_MAX_SECONDS` | `30` | new, number ≥ base |
| `ODOO_TIMEOUT_SECONDS` | `120` | new, number > 0 (was a hard-coded 120) |

All are read from the process environment first, then from `odoo/.env` (existing `setdefault` behaviour). `odoo/.env.example` gains the four new variables, commented out with their defaults. Databricks authentication for `--volume` is unchanged (`databricks auth login` or the SDK's usual environment variables).

## Python entry point (for tests)

`odoo_extract.main(argv: list[str] | None = None) -> int` parses `argv` (or `sys.argv[1:]`), runs the extract and returns the exit code. The script's `__main__` block is `sys.exit(main())`. Tests replace `odoo_extract.make_uploader` and pass a client factory or monkeypatch `odoo_extract.OdooClient`; see [odoo-client.md](./odoo-client.md).

## Test check (CI job `test`)

| Item | Value |
|---|---|
| Command | `python -m pytest -q --durations=5 --cov` (was `python -m pytest -q --durations=5`) |
| New pinned test dependencies (`requirements-test.txt`) | `requests==2.34.2`, `responses==0.26.3`, `pytest-cov==7.1.0`, `coverage==7.18.0` |
| `pyproject.toml` `[tool.pytest.ini_options]` | `pythonpath = ["src", "odoo"]` |
| `pyproject.toml` `[tool.coverage.run]` | `include = ["odoo/odoo_client.py", "odoo/odoo_extract.py"]`; comment: seed script excluded, one-time loader outside F2 |
| `pyproject.toml` `[tool.coverage.report]` | `fail_under = 80`, `show_missing = true` |
| Failure output | pytest's failing tests, or `FAIL Required test coverage of 80% not reached. Total coverage: NN.NN%` |
| Time budget | extractor tests add < 10 s (SC-007); the existing 1-minute step timeout stays |
| Network | none; unregistered HTTP requests fail the test (`responses`) |

The job name `test` and its required-check status are unchanged. `specs/001-ci-pipeline/contracts/ci-checks.md` still documents the old command; it is left untouched by this feature (see plan.md, "Follow-ups").
