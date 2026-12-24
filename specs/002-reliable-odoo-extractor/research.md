# Research — F2 Reliable Odoo extractor

Phase 0 output for [plan.md](./plan.md). Each entry records a decision, why it was made and what else was considered. No live Odoo or Databricks system was contacted. Package versions were read from the public PyPI index on 2026-12-23.

## R1. Retry mechanism: hand-written loop in `OdooClient.call`, not `urllib3.Retry` or `tenacity`

- **Decision**: Implement the retry loop inside `odoo/odoo_client.py` (about 60 lines): classify each outcome, compute the wait, call an injectable `sleep`, log a `odoo_retry` event, try again.
- **Rationale**:
  - FR-015 needs one structured log line per retry carrying model, operation, attempt, reason and wait. `urllib3.Retry` (mounted through an `HTTPAdapter`) retries invisibly inside the transport and knows nothing about the Odoo model or method.
  - FR-012 needs retries only for read methods. Every JSON-2 call is a `POST`, so a transport-level rule based on the HTTP verb cannot tell reads from writes.
  - FR-021 forbids new runtime dependencies in `odoo/requirements.txt`, which rules out `tenacity` or `backoff`.
  - An injectable `sleep` and random source make every scenario testable without real waits (FR-019, SC-007).
- **Alternatives considered**: `urllib3.util.Retry` with `allowed_methods={"POST"}` (no per-retry log, no read/write split, `Retry-After` handling not configurable per call); `tenacity` (new runtime dependency); retrying in `odoo_extract.py` around each call (the seed script would get no fail-fast or redaction, and the logic would be duplicated).

## R2. What counts as temporary, permanent and fail-fast

- **Decision**:

  | Outcome | Class | Retried |
  |---|---|---|
  | `requests.Timeout` (connect or read) | temporary, reason `timeout` | yes |
  | `requests.ConnectionError` except `SSLError`; `requests.exceptions.ChunkedEncodingError` | temporary, reason `connection_error` | yes |
  | HTTP 429 | temporary, reason `http_429` | yes, honours `Retry-After` |
  | HTTP 500–599 | temporary, reason `http_<status>` | yes |
  | HTTP 401, 403 | auth failure | no, `OdooAuthError` |
  | Other HTTP 4xx | permanent | no, `OdooRequestError` |
  | 2xx with a body that is not JSON | permanent | no, `OdooRequestError` |
  | `requests.exceptions.SSLError`, `InvalidURL`, other `RequestException` | permanent | no, `OdooRequestError` |

- **Rationale**: Matches FR-007, FR-009, FR-010 and the spec assumption that connection errors are temporary. TLS and malformed-URL errors are configuration problems that a retry cannot fix, so they fail at once like a bad key.
- **Alternatives considered**: Retrying 408 as well (Odoo does not send it; left out to keep the rule identical to the spec); retrying any `RequestException` (would retry configuration errors for minutes).

## R3. Read versus write methods

- **Decision**: A fixed set `READ_METHODS = {"search_read", "read", "search", "search_count", "fields_get"}`. `call()` retries only when the method is in this set; callers may pass `retry=False` to opt out, and `retry=True` on a write method raises `ValueError` before any request (see the `retry=True` rule in [contracts/odoo-client.md](./contracts/odoo-client.md) `call`).
- **Rationale**: FR-012 and the "write operations" edge case. The set covers everything the extractor and the seed script read with (`search_read`, `fields_get`, `search_count`); `create` falls outside it, so a timed-out seed batch is never sent twice.
- **Alternatives considered**: A `retry` flag that defaults to `True` everywhere (a forgotten flag on a write would duplicate records); a deny-list of write methods (a new write method would be retried by default).

## R4. Backoff formula and defaults

- **Decision**:
  - `wait(n) = uniform(0.5, 1.0) × min(MAX, BASE × 2^(n−1))` for the wait after failed attempt `n` ("equal jitter").
  - For 429 with a usable `Retry-After`, `wait = min(MAX, max(hint, wait(n)))`.
  - Defaults: `ODOO_RETRY_ATTEMPTS=5` (attempts in total, including the first), `ODOO_RETRY_BASE_SECONDS=1`, `ODOO_RETRY_MAX_SECONDS=30`, `ODOO_TIMEOUT_SECONDS=120` (the existing per-request timeout, now overridable).
  - Values come from constructor arguments first, then environment variables (including `odoo/.env`, which the client already reads), then the defaults. A value that is not a number or is out of range (attempts < 1, base < 0, max < base, timeout ≤ 0) stops the run before any request with a message naming the variable.
- **Rationale**:
  - Two consecutive 503s use attempts 1 and 2, then attempt 3 succeeds, so 5 attempts leave margin (FR-008, SC-003).
  - The worst-case total wait is 1 + 2 + 4 + 8 = 15 s before the last attempt, short enough for a nightly job and well under a typical scheduler timeout.
  - Equal jitter keeps a minimum wait of half the nominal value, so retries never collapse to zero, while still spreading clients apart.
  - Environment variables are how the client is already configured (`ODOO_URL`, `ODOO_DB`, `ODOO_API_KEY`), so FR-008's "adjustable without code changes" needs no new mechanism or CLI flag (FR-022 keeps the CLI unchanged).
- **Alternatives considered**: Full jitter `uniform(0, cap)` (can retry instantly, which is unhelpful against a restarting server); fixed waits (not exponential); new CLI flags (would change the CLI contract that FR-022 freezes).

## R5. `Retry-After` parsing

- **Decision**: Accept a non-negative integer or decimal number of seconds, or an HTTP date (parsed with `email.utils.parsedate_to_datetime`, converted to seconds from now). Missing, malformed, negative or past values fall back to the normal backoff; any value is capped at `MAX`.
- **Rationale**: Covers both forms allowed by RFC 9110 and the spec edge case "missing, malformed or very large".
- **Alternatives considered**: Seconds only (a date would be treated as malformed, which is safe but ignores a valid hint).

## R6. Structured logging: standard-library `logging` with a JSON-lines formatter, written to standard error

- **Decision**:
  - Use stdlib `logging`. `odoo_extract.py` installs one `StreamHandler(sys.stderr)` with a small `JsonLinesFormatter` on the root of the `odoo` logger namespace when run as a script (`configure_logging()`), and removes the current `print` calls.
  - Every line is one JSON object: `ts` (UTC ISO-8601, millisecond precision), `level`, `logger`, `event`, then the event's fields. Event fields are passed through `logger.info(event, extra={"fields": {...}})`.
  - The client logs through `logging.getLogger("odoo.client")` and never configures handlers, so the seed script keeps working (Python's last-resort handler prints warnings and errors to standard error as plain text there).
  - Field names and events are fixed in [contracts/log-events.md](./contracts/log-events.md).
- **Rationale**: No new dependency (FR-021). Standard error is where a scheduler or Lakeflow job task captures output (spec assumption "Log destination"). Keeping handler setup out of the client means the library never takes over the logging of whoever imports it.
- **Alternatives considered**: `structlog` or `python-json-logger` (new runtime dependencies); printing `json.dumps` directly (no levels, no way for tests to capture through `caplog`, harder to keep secret masking in one place).

## R7. Keeping the API key out of every log line and error

- **Decision**: Two layers.
  1. **At the source**: the client builds every error message through `_redact(text)`, which replaces the key with `***` and also masks any `bearer <token>` pattern. Messages derived from Odoo's error body use only its `message` field (never `debug`, which holds a server traceback), redacted and truncated to 500 characters. Exceptions raised from a `requests` exception use `raise ... from None`, so a chained traceback cannot carry a request object into the log.
  2. **At the sink**: the client registers its key with a module-level secret registry (`register_secret`), and `JsonLinesFormatter` applies the same masking to the final serialised line, so a mistake in a future message still cannot leak the key.
- **Rationale**: FR-017 and SC-006, including the edge case of an error body that echoes request headers. The key never appears in the URL (it travels in the `Authorization` header), so `requests` exception texts do not contain it today, but the second layer makes the rule independent of that.
- **Alternatives considered**: Masking only in the formatter (exceptions raised to a caller that prints them would still leak); masking only at the source (relies on every future message being built correctly).

## R8. Watermark safety: one model at a time, atomic write, never without `--volume`

- **Decision**:
  - Per model, in order: extract → write the local file (if any rows) → upload it (if `--volume`) → compute the new watermark from the uploaded rows → save the whole state atomically → next model.
  - Without `--volume`, the state file is read (to build incremental requests) but never created or written.
  - Atomic save: write JSON to a temporary file in the same folder, `flush` and `os.fsync`, then `os.replace` onto the state path. `os.replace` is atomic on both POSIX and Windows when source and target are on the same volume.
  - `--full` ignores watermarks for the requests but starts from the existing state when it can be read, so models with no rows keep their previous watermark (FR-003). If the state is unreadable and `--full` is given, the run logs a warning and starts from an empty state; without `--full` it stops (FR-005).
  - New watermark = `max(write_date)` over the uploaded rows that have a `write_date`, compared as strings (Odoo's `YYYY-MM-DD HH:MM:SS` sorts correctly, as today); if none has one, the previous value is kept. This also fixes today's `ValueError` from `max()` over an empty sequence.
- **Rationale**: FR-001 to FR-005 and the crash, partial-upload and full-re-extract edge cases. Saving after each upload means a later failure in the same run cannot undo models already delivered.
- **Alternatives considered**: Saving once at the end of the run (a failure in model 6 would discard the watermarks of models 1–5 that were delivered, causing needless re-delivery); a per-model state file (changes the state format and the `--state` contract); writing in place (a crash mid-write leaves invalid JSON).

## R9. Upload seam and failure handling

- **Decision**: A small `make_uploader(volume)` function in `odoo_extract.py` returns a callable `upload(local_path, relative_path)` that wraps `WorkspaceClient().files.upload(..., overwrite=True)` exactly as today. It is created once, before the first model, only when `--volume` is given, so a missing `databricks-sdk` or failed Databricks authentication stops the run before any Odoo request. Tests replace `make_uploader` with a fake. An upload exception stops the run (spec assumption "Stop on first failure").
- **Rationale**: Keeps the Databricks SDK an optional, lazily imported dependency (unchanged), gives tests one seam to fake the volume (FR-019), and fails early on volume misconfiguration.
- **Alternatives considered**: Creating the client lazily at the first upload (a bad Databricks login would only be found after extracting); mocking `databricks.sdk` in `sys.modules` (brittle and needs the SDK's shape in tests).

## R10. Exit status and run summary

- **Decision**: `main(argv=None) -> int` returns `0` on success and `1` on any failure; the `__main__` block calls `sys.exit(main())`. `main` catches `OdooError`, upload errors, state errors and the client's `SystemExit` for a missing key, logs a `model_result` for the failing model (when there is one) and a `run_summary` with `result: "failed"` and the redacted error, then returns 1. `KeyboardInterrupt` is logged in the summary and re-raised so the shell sees an interruption. Argument errors keep argparse's own behaviour (exit 2, usage on standard error).
- **Rationale**: FR-006 and FR-016 (the summary is written also on failure). `main(argv)` lets tests drive the CLI in-process, which is needed for coverage and for capturing log lines.
- **Alternatives considered**: Letting exceptions propagate (exit 1 with a traceback, but no summary line and an unstructured trace); a distinct exit code per failure kind (no consumer needs it; the log carries the reason).

## R11. Test doubles: `responses` for Odoo, a fake uploader for the volume

- **Decision**: Add `responses==0.26.3` to `requirements-test.txt`. Each test registers the JSON-2 endpoints it needs (`POST {url}/json/2/{model}/{method}`); ordered registrations model "503, 503, 200"; `body=requests.Timeout(...)` or `ConnectionError` models network failures; `responses` fails any unregistered request, so a test cannot reach the network. The volume is a fake uploader that records calls and can be told to fail on a given model.
- **Rationale**: `responses` patches `requests` at the adapter level, so the real `OdooClient` code (session headers, JSON encoding, status handling) is exercised. It also records each request, which the tests use to count attempts (SC-004: exactly one request on 401) and to check the incremental domain (`write_date >= since`).
- **Alternatives considered**: A hand-written fake `requests.Session` (bypasses the client's real request building); `requests-mock` (equivalent; `responses` has the simpler ordered-response API); a local HTTP server (slower, real sockets).

## R12. Test isolation from the developer's machine

- **Decision**: `tests/odoo/conftest.py` has autouse fixtures that: set `ODOO_URL`, `ODOO_DB`, `ODOO_API_KEY` (a known fake key) and delete every `ODOO_RETRY_*` / `ODOO_TIMEOUT_SECONDS` variable; point the client's dotenv path at a non-existent file (the path becomes a module constant `ENV_FILE`, so tests patch it instead of reading `odoo/.env`); activate `responses`; and give the client a recording `sleep` and a seeded `random.Random`. `--state` and `--out` always point into `tmp_path`.
- **Rationale**: FR-019 (no network, no real waits, no credentials, no local `.env`) and SC-007.
- **Alternatives considered**: Relying on the CI runner having no `.env` (would still read a developer's real key locally).

## R13. Importing the `odoo/` scripts from tests

- **Decision**: Add `"odoo"` to `pythonpath` in `[tool.pytest.ini_options]` (`pythonpath = ["src", "odoo"]`) so tests `import odoo_client` and `import odoo_extract` the same way the scripts import each other. Tests live in `tests/odoo/` without an `__init__.py`, with unique file names (`test_odoo_client.py`, `test_odoo_extract.py`, `test_normalize.py`, `test_secrets.py`).
- **Rationale**: Keeps the scripts runnable as `python odoo/odoo_extract.py` with their existing sibling import; no package restructuring.
- **Alternatives considered**: Turning `odoo/` into a package (changes how the scripts are run, and the name `odoo` would shadow the real Odoo package for anyone who has it installed); `sys.path` manipulation in conftest (hidden and order-dependent).

## R14. Coverage measurement and threshold

- **Decision**: Add `pytest-cov==7.1.0` and `coverage==7.18.0` to `requirements-test.txt`. Configure in `pyproject.toml`:
  - `[tool.coverage.run]` `include = ["odoo/odoo_client.py", "odoo/odoo_extract.py"]` with a comment recording that `odoo/seed_odoo_crm.py` is excluded (spec assumption "Coverage scope");
  - `[tool.coverage.report]` `fail_under = 80`, `show_missing = true`.

  Change the CI `test` step command from `python -m pytest -q --durations=5` to `python -m pytest -q --durations=5 --cov`. Coverage is opt-in through `--cov`, so a developer running a single test file locally is not failed by the threshold.
- **Rationale**: FR-020 (below 80% fails the test check) with the exclusion recorded where the threshold is configured, as the specify review asked.
- **Alternatives considered**: `--cov --cov-fail-under=80` in `addopts` (every local partial run would fail the threshold); a separate CI job (a new required check would need a branch-protection change); measuring all of `odoo/` (the seed script is a one-off loader with no tests in scope, which would push the figure below 80%).
- **Cross-feature note**: `specs/001-ci-pipeline/contracts/ci-checks.md` documents the old test command. This plan does not modify `specs/001-ci-pipeline` (task constraint); the new command is recorded in [contracts/cli.md](./contracts/cli.md) and the drift is listed in plan.md for the coordinator.

## R15. Python version and dependency pins

- **Decision**: Code targets Python 3.11 (the CI version and ruff's `target-version`). Add `requests==2.34.2` to `requirements-test.txt`, because the test environment does not have `requests` today and `odoo_client` imports it. `odoo/requirements.txt` stays unchanged (`requests>=2.31`, `numpy`, `databricks-sdk`).
- **Rationale**: FR-021. `responses` 0.26 depends on `requests` and `urllib3`, which the pin satisfies. Python 3.11 compatibility of the pinned versions is to be confirmed at implement time by the CI run (the local machine runs 3.14).
- **Alternatives considered**: Leaving `requests` unpinned (pulled in by `responses` anyway, but an explicit pin keeps the test environment reproducible).
