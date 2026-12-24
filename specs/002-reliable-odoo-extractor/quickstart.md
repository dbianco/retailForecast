# Quickstart — validating F2 Reliable Odoo extractor

Phase 1 output for [plan.md](./plan.md). Every scenario runs offline against a simulated Odoo (`responses`) and a fake volume uploader. No Odoo server, Databricks workspace, API key or `odoo/.env` is needed or read.

## Prerequisites

- Python 3.11 (the CI version).
- From the repository root:

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-test.txt               # now includes requests, responses, pytest-cov, coverage
```

## 1. Full test check, as CI runs it

```bash
python -m pytest -q --durations=5 --cov
```

**Expected**: all tests pass (existing forecast and generator tests plus `tests/odoo/`); the coverage table lists only `odoo/odoo_client.py` and `odoo/odoo_extract.py` with a total ≥ 80%; no `FAIL Required test coverage` line. Extractor tests take under 10 seconds in total (check the `--durations` list and `python -m pytest tests/odoo -q`).

## 2. Scenario map

Run one group with `python -m pytest tests/odoo -q -k <keyword>`. Each row is at least one test (FR-018).

| Spec scenario | Simulated setup | Expected outcome | Test file / keyword |
|---|---|---|---|
| US1-1, SC-001: stop before upload | upload fails for `crm.stage` | exit 1; `crm.stage` watermark unchanged; next run's `search_read` domain for `crm.stage` uses the old watermark and the same records are uploaded | `test_odoo_extract.py` / `upload_fails` |
| US1-2, SC-002: no `--volume` | existing state file; and no state file | exit 0; files written; state file bytes identical; no state file created | `no_volume` |
| US1-3: save after each upload | fail on the 3rd model | first two models' watermarks saved, the rest unchanged | `saved_per_model` |
| US1-4, FR-003: no changes / `--full` | model returns 0 rows, with and without `--full` | previous watermark kept | `no_rows_keeps` |
| FR-004: atomic save | `os.replace` raises | original state file intact, run fails | `atomic` |
| FR-005: corrupt state | invalid JSON state | exit 1 without `--full`; with `--full` a `state_unreadable` warning and success | `corrupt_state` |
| Records without `write_date` | rows lack `write_date` | uploaded, watermark unchanged | `no_write_date` |
| US2-1, SC-003: 503, 503, 200 | ordered responses on `search_read` | exit 0; exactly two `odoo_retry` lines, attempts 1 and 2 | `test_odoo_client.py` / `two_503` |
| US2-2: timeout, connection error, 429, 500 | `body=requests.Timeout()` etc. | retried; waits passed to `sleep` grow | `retried_reasons`, `backoff_grows` |
| US2-3: `Retry-After` | 429 with `Retry-After: 7`, an HTTP date, `abc`, `9999` | waits 7 (≥ hint), date honoured, fallback, capped at max | `retry_after` |
| US2-4, SC-004: 401 / 403 | 401 on `fields_get` | one request recorded; `OdooAuthError`; extract exits 1 with "API key was rejected" | `auth_fails_fast` |
| US2-5: 400 / 404, non-JSON 2xx | | not retried; message names model, method, status | `permanent` |
| US2-6, FR-011: exhausted | 503 on every attempt | `OdooRetryExhausted` "after 5 attempts"; watermark unchanged | `exhausted` |
| FR-012: writes | 503 on `create` | one request only | `write_not_retried` |
| FR-008: overrides | `ODOO_RETRY_ATTEMPTS=2`, invalid values | 2 attempts; `OdooConfigError` | `env_override`, `invalid_config` |
| US3, SC-005: log shape | normal run | every stderr line parses as JSON with `ts`, `level`, `event`; one `model_result` per model with the six fields; `run_summary` last, also on failure | `test_odoo_extract.py` / `log_` |
| US4-1: flattening | record with many2one, empty many2one, many2many, one2many, `false` on char and boolean | as in [data-model.md §2](./data-model.md#2-model-extract-file) | `test_normalize.py` |
| US4-2: pagination | 0, 499, 500, 1000, 1001 records with page size 500 | each record once; stops after the short page | `pagination` |
| US4-3: incremental vs full | saved watermark, `--full` | domain has / lacks `["write_date", ">=", w]` | `incremental` |
| US4-5, SC-006: secrets | fake key `sk-test-SECRET-…`; error body echoing `Authorization: bearer <key>` | key absent from every captured stderr line, `str(exc)`, `repr(exc)` in success, retry, fail-fast and exhausted runs | `test_secrets.py` |
| US4-6: isolation | real `odoo/.env` present | not read; any unregistered request fails the test | `tests/odoo/conftest.py` (autouse) |

## 3. Manual smoke check of the CLI (still offline)

```bash
ODOO_API_KEY= python odoo/odoo_extract.py --out ./tmp-extract
echo $?
```

**Expected**: `Set ODOO_API_KEY ...` reported in a `run_summary` line with `result: "failed"` on standard error, exit status 1, nothing on standard output, no state file created, no request sent. Setting the variable to an empty value also masks a key in `odoo/.env`, because the client loads `.env` with `setdefault`. (On Windows, where an environment variable cannot be empty, run this in Git Bash or WSL.)

```bash
python odoo/odoo_extract.py --help
```

**Expected**: the usage text mentions that watermarks move only after a successful upload, never without `--volume`, and that progress is written as JSON lines to standard error (FR-023).

## 4. Lint

```bash
pip install -r requirements-lint.txt
ruff check .
```

**Expected**: no findings in `odoo/` or `tests/odoo/`.

## 5. Against a real Odoo (optional, not part of this feature's validation)

Outside this feature's scope (no live calls). Once merged, an operator can run the documented README steps (`python odoo/odoo_extract.py --volume /Volumes/workspace/retail_demo/raw`) and read the JSON lines on standard error; `ODOO_RETRY_*` variables tune the retry policy per [contracts/cli.md](./contracts/cli.md).
