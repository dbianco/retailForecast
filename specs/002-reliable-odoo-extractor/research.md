# Research: Reliable Odoo Extractor

## R1. Retry implementation
- **Decision**: Hand-written loop in `OdooClient.call` with a `RetryPolicy` dataclass (max_attempts=5, base=1 s, factor=2, max_wait=30 s, jitter up to 10%). `sleep` is an injectable callable.
- **Rationale**: The logic is about 30 lines. A hand-written loop lets us emit the retry log events the spec requires (reason, attempt, wait) and keeps the test fake simple.
- **Alternatives**: `urllib3.Retry` on a session adapter (retries are invisible to our log and hard to assert on); `tenacity` or `backoff` (a new dependency for a small need).

## R2. What is retried
- **Decision**: Retry `requests.Timeout`, `requests.ConnectionError`, HTTP 429 and 5xx. Fail at once on 401/403 (`OdooAuthError`, message names credentials and `ODOO_API_KEY`) and on other 4xx (`OdooRequestError`).
- **Rationale**: Matches FR-001 to FR-003. A JSON-2 write call (`create`) is not idempotent. The extract only reads, but the seed script shares the client, so `call` takes `retry=False` for writes.
- **Alternatives**: Retry everything (could duplicate seed data); retry only 5xx (misses timeouts, the most common transient failure).

## R3. Retry-After
- **Decision**: If a numeric `Retry-After` is present on 429/503, wait that long, capped at `max_wait`. Ignore HTTP-date values and fall back to backoff.
- **Rationale**: Odoo and proxies send seconds. Parsing dates adds code for no observed benefit.

## R4. Log format and sink
- **Decision**: stdlib `logging`, a `JsonFormatter` writing one object per line to stderr, with `ts`, `level`, `event` and event fields. No log file (out of scope per spec). Console prints are replaced by events.
- **Rationale**: stderr JSON lines are what schedulers collect, and stdlib needs no dependency.
- **Alternatives**: `structlog` (new dependency); a log file option (spec says out of scope).

## R5. Secret redaction
- **Decision**: Two layers. (a) The client never includes request headers or the key in exception text. (b) A `logging.Filter` replaces the key value with `***` in `msg`, `args`, event fields and formatted exception text. Tests use a recognisable fake key and scan all captured output.
- **Rationale**: Layer (a) prevents leaks and layer (b) catches mistakes such as `requests` exceptions that echo a URL or header.

## R6. Atomic state
- **Decision**: Write JSON to `<state>.tmp` in the same directory, `fsync`, then `os.replace`.
- **Rationale**: `os.replace` is atomic on POSIX and Windows. A crash leaves either the old or the new file (FR-009).

## R7. Ordering and watermark semantics
- **Decision**: Keep the existing `write_date >= since` filter, so re-reading boundary records is harmless because the silver tables deduplicate. The watermark moves to the maximum `write_date` in the delivered file.
- **Rationale**: Preserves the current behaviour and tolerates the duplicate-after-failure case the spec accepts.

## R8. Failure policy across models
- **Decision**: Continue past a failed model unless it is an auth error. Exit code 1 if any model failed. Markers for models delivered before or after the failure are kept.
- **Rationale**: FR-008. Models are independent, and an auth failure would fail every model anyway.

## R9. Test approach and coverage
- **Decision**: pytest with a `FakeSession` that returns scripted responses (status, JSON, headers, or a raised exception), a `FakeUploader` that records or fails, and a fake clock. Add `pytest-cov` and `requests` to `requirements-test.txt`. `[tool.coverage.run]` sets `source = ["odoo"]` and omits `seed_odoo_crm.py`. CI runs `pytest --cov --cov-fail-under=80`.
- **Rationale**: No network and no new mocking library. Injecting the session and uploader is simpler than patching.
- **Alternatives**: `responses` or `requests-mock` (an extra dependency); a live Odoo container (not network-free).

## R10. Refactor for testability
- **Decision**: Split `main()` into `parse_args()` and `run(client, out, volume, state_path, full=False, uploader=None, now=None) -> int` (matches `contracts/cli.md`). `OdooClient` accepts an optional `session`, `policy` and `sleep`. The uploader is a callable `(local_path, remote_path)`, defaulting to the Databricks SDK wrapper, imported lazily. `main()` calls `parse_args()` and passes the resolved values to `run()`.
- **Rationale**: The current `main()` builds everything inline, which blocks testing. Taking resolved values rather than the parsed `args` namespace keeps `run()` easy to call from tests.
