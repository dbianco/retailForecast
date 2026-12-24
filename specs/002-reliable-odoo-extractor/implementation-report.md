# Implementation report — F2 Reliable Odoo extractor

The initial implementation ran offline on 2026-12-23. Commit dc1debb was later pushed to nsandrin-clean on 2026-12-24 for T057. No deployment ran.

## Status

| Tasks | Status |
|---|---|
| T001–T004 (setup) | Already ticked before this run and kept as they were |
| T005–T056 | Done and verified (see "Verification") |
| T057 (CI test job) | PASS on the first attempt for dc1debb. [Python 3.11 dependency installation and pytest with coverage](https://github.com/dbianco/retailForecast/actions/runs/51586878204/job/159442374882) succeeded. The test step took 11 seconds (60-second limit). |
| T058 (this report) | Done |

## Items the coordinator must decide or know

1. **F1 contract drift.** `specs/001-ci-pipeline/contracts/ci-checks.md` still documents the `test` command as `python -m pytest -q --durations=5`, while `.github/workflows/ci.yml` now runs `python -m pytest -q --durations=5 --cov` (T049). `specs/001-ci-pipeline/` was not edited. The coordinator should decide whether F1's contract gets a note.
2. **Branch.** All work stayed on `nsandrin-clean`, not on a `feature/F<n>-<short-name>` branch as docs/plan.md suggests. The branch decision is the coordinator's.
3. **T002 Python 3.11 result.** The four new pins installed and imported on Python 3.11.18, and the 29 existing tests passed (recorded under T002). This run used the same 3.11.18 interpreter (`../work/f2-dev`): the full suite passed on it. See T057 above for CI evidence. The separate [bundle check](https://github.com/dbianco/retailForecast/actions/runs/51586878204/job/159442374824) failed before validation on the first attempt because at least one Databricks secret was unavailable.
4. **T036 seed-script check.** `odoo/seed_odoo_crm.py` is unchanged. A throwaway offline check (`responses`, fake key, redirected `ENV_FILE`) showed that the script still imports, that `create` answered 503 sends one request and raises `OdooRequestError` (not retried), and that `search_count` answered 503 then 200 is retried once and returns. Because the seed script configures no logging handler, an `odoo_retry` event appears there as Python's plain-text last-resort output (`odoo_retry`), as research R6 expects.

## Verification (initial implementation before review fixes, local, offline, Python 3.11.18)

- `python -m pytest -q --durations=5 --cov`: 186 passed (29 existing + 157 in `tests/odoo/`). The coverage table lists only `odoo/odoo_client.py` and `odoo/odoo_extract.py`, both at 100% (threshold 80%). Whole run about 7 s; the slowest entries are the existing generator tests.
- `python -m pytest tests/odoo -q --durations=10`: 157 passed in about 1.8 s. The slowest test takes 0.04 s (SC-007: under 10 s in total, under 1 s each).
- Every quickstart §2 keyword selects at least one passing test (`upload_fails` … `isolation`).
- Quickstart §3: with `ODOO_API_KEY` empty, the run printed nothing on stdout. It wrote one `run_summary` line with `result: "failed"` and `SystemExit: Set ODOO_API_KEY …` to stderr, exited 1 and created no state file or extract folder. To avoid opening a possible real `odoo/.env`, the check called `odoo_extract.main()` through a one-line wrapper that points `odoo_client.ENV_FILE` at a missing file. `python odoo/odoo_extract.py --help` shows the watermark rule, the atomic write, the JSON-lines output and the `ODOO_RETRY_*` / `ODOO_TIMEOUT_SECONDS` variables.
- Quickstart §4: `ruff check .` (ruff 0.17.8) found nothing.
- The only `# pragma: no cover` is on the `if __name__ == "__main__":` line.

## Findings during implementation

- **Redaction could break JSON (fixed).** The first `bearer <token>` pattern (`bearer\s+\S+`) also consumed the closing quote and brace of a serialised log line. The sink-side mask therefore produced invalid JSON. The pattern now stops at quotes, backslashes, commas and semicolons. `test_secrets_formatter_masks_at_sink` parses the masked line.
- **Test isolation leak (fixed).** The client's dotenv loader writes into `os.environ` directly. `monkeypatch.delenv(..., raising=False)` does not restore a variable that was absent. The autouse `odoo_env` fixture now snapshots and restores the whole environment.
- **Logging and capture.** `configure_logging()` sets `propagate=False` on the `odoo` logger, as research R6 requires. Its handler resolves `sys.stderr` at emit time, so `capsys` sees every line. An autouse fixture restores the `odoo` logger after each test, so `caplog`-based client tests are not affected by earlier extractor tests.
- **Config error naming.** For a constructor argument the message names both names, e.g. `retry_attempts (ODOO_RETRY_ATTEMPTS) must be an integer >= 1, got 2.5`. For an environment value it names only the variable, as contracts/odoo-client.md shows.
- **Permanent transport errors** are reported with reasons `ssl_error`, `invalid_url` or `request_error`. A non-JSON 2xx uses reason `non_json_response`.

## Documentation changes inside this feature folder

- spec.md FR-014 and User Story 3 scenario 1 now list "not attempted (extraction failed before a file existed)" (T009). The matching follow-up line was removed from plan.md.
- contracts/odoo-client.md `call` documents the `retry=True` rule. research.md R3 points to it (T035).

## Files changed

- Runtime: `odoo/odoo_client.py`, `odoo/odoo_extract.py`, `odoo/.env.example`
- Tests (new): `tests/odoo/conftest.py`, `tests/odoo/test_normalize.py`, `tests/odoo/test_odoo_client.py`, `tests/odoo/test_odoo_extract.py`, `tests/odoo/test_secrets.py`, `tests/odoo/test_isolation.py`
- Configuration and CI: `pyproject.toml` and `requirements-test.txt` (T001/T003, before this run), `.github/workflows/ci.yml` (`--cov`), `.gitignore` (adds `.coverage`, `.coverage.*`, `htmlcov/` so local `--cov` runs leave no untracked files)
- Docs: `README.md`. Under `specs/002-reliable-odoo-extractor/`: `spec.md`, `plan.md`, `research.md`, `contracts/odoo-client.md`, `tasks.md`, and this report
- Not touched: `specs/001-ci-pipeline/`, other F1 docs, `odoo/seed_odoo_crm.py`, `odoo/requirements.txt`

## Follow-up after the first implementation review

Claude returned PASS with warnings and Codex returned ISSUES. Original reports are preserved under reviews/round-1/. The client now accepts only string error messages and validates the configured retry base against the resolved cap. The extractor counts partial reads without uploading incomplete results and masks string fields before JSON encoding. Regression cases include debug-only errors, credentials with JSON escapes, invalid default limits and a failed second page.

Local Python 3.11 verification after the fixes: 192 tests passed in 12.98 seconds. Statement coverage was 100% for both Odoo modules. Ruff and SQLFluff passed. This result is independent of the Databricks credential check.

## Second implementation review

Both official reviewers passed fae5d5a. [GitHub Actions](https://github.com/dbianco/retailForecast/actions/runs/51589397628) passed lint and tests. Bundle validation stopped at the credential guard before contacting Databricks.

After review, the formatter was updated to mask nested strings and interrupted uploads now report a failed attempt without advancing the watermark. Regression assertions cover both cases. Local verification of these follow-ups passed 192 tests in 13.78 seconds with 100% statement coverage on both modules. Ruff and SQLFluff passed.
