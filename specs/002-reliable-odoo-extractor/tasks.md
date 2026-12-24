---

description: "Task list for F2 Reliable Odoo extractor — retries, logging and unit tests"
---

# Tasks: Reliable Odoo extractor — retries, logging and unit tests

**Input**: Design documents from `specs/002-reliable-odoo-extractor/`

**Prerequisites**: plan.md, spec.md, research.md (R1–R15), data-model.md, contracts/ (cli.md, log-events.md, odoo-client.md), quickstart.md, reviews/plan-review.md

**Tests**: Requested. User Story 4 and FR-018 to FR-020 make automated tests part of the feature. In each story phase, write the tests first and make sure they fail before you implement.

**Organization**: Tasks are grouped by user story so each story can be implemented and tested on its own. The scenario-to-test map in quickstart.md §2 gives the test keyword for every scenario. Use those keywords as test names, for example `test_upload_fails_keeps_watermark`, so that `pytest -k <keyword>` finds them.

**Constraints for whoever implements this list**: work on the current branch `nsandrin-clean` and do not create or switch branches. Do not commit unless the coordinator asks. Do not edit anything under `specs/001-ci-pipeline/`. Make no live Odoo or Databricks calls: every test uses `responses` and a fake uploader.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: the user story the task belongs to (US1–US4)

## Path Conventions

This is a single repository with a flat layout. Runtime code is in `odoo/`, tests are in `tests/odoo/`, configuration is at the repository root (`pyproject.toml`, `requirements-test.txt`) and CI is in `.github/workflows/ci.yml`.

## How the plan-review warnings are handled

| Warning (reviews/plan-review.md) | Task(s) |
|---|---|
| The `not_attempted` upload value is not listed in spec FR-014 | T009 adds it to spec.md FR-014 and US3-1, so the spec, data-model.md §3, log-events.md and the tests use the same five values. T038 tests it. |
| SC-003 needs an extractor-level test (`main()` against 503, 503, 200) | T029 in `tests/odoo/test_odoo_extract.py`, in addition to the client-level T024 |
| Meaning of `retry=True` is undefined | T028 (test) and T035 (implementation + contract update). `retry=True` is accepted only for a method in `READ_METHODS`, where it means the same as `None`. On any other method it raises `ValueError` before any request is sent. |
| Branch decision (`nsandrin-clean` instead of `feature/F2-…`) left open | Not a code task. T058 lists it in the report to the coordinator. No branch is created. |
| Python 3.11 compatibility of the new pins has not been checked; CI test step `timeout-minutes: 1` | T002 installs the pins on Python 3.11 before any test is written. T057 confirms that the first CI run with `--cov` stays within the 1-minute step timeout. |
| `specs/001-ci-pipeline/contracts/ci-checks.md` will no longer match the CI test command | T058 reports the drift to the coordinator. `specs/001-ci-pipeline/` is not edited. |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Test dependencies, import path and coverage configuration. Check the Python 3.11 pins first.

- [X] T001 Add the pinned test dependencies `requests==2.34.2`, `responses==0.26.3`, `pytest-cov==7.1.0` and `coverage==7.18.0` to `requirements-test.txt`, keeping the existing pins. Do not touch `odoo/requirements.txt` (FR-021, research R15).
- [X] T002 Before writing any test, check the T001 pins on Python 3.11 (plan-review warning). Create a throwaway 3.11 virtual environment (`py -3.11 -m venv .venv311` on Windows, or `python3.11 -m venv .venv311`), run `pip install -r requirements-test.txt` and `python -c "import requests, responses, pytest_cov, coverage"`, then delete the environment. If no 3.11 interpreter is available locally, use a `python:3.11-slim` container or say in the T058 report that the first CI run is the 3.11 check. If any pin fails, choose the newest version that supports 3.11 and update `requirements-test.txt` and contracts/cli.md "Test check" to match. The check covers `requirements-test.txt`.
  - Verified on Python 3.11.18: pip installation, pip check and all four imports passed. A separate uv environment passed all 29 existing tests. Both temporary environments were removed.
- [X] T003 [P] In `pyproject.toml`, change `[tool.pytest.ini_options]` to `pythonpath = ["src", "odoo"]`. Add `[tool.coverage.run]` with `include = ["odoo/odoo_client.py", "odoo/odoo_extract.py"]` and a comment saying that `odoo/seed_odoo_crm.py` is excluded because it is a one-time loader outside F2. Add `[tool.coverage.report]` with `fail_under = 80` and `show_missing = true` (research R13, R14; contracts/cli.md "Test check"). Do not add `--cov` to `addopts`.
- [X] T004 [P] Create the folder `tests/odoo/` with no `__init__.py`, as research R13 requires.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Test isolation, the shared error and redaction primitives, the `main(argv) -> int` and uploader seams, and characterisation tests that lock today's behaviour before it changes (plan "Implementation outline" steps 1–2).

**⚠️ CRITICAL**: Finish this phase before starting any user story.

- [X] T005 In `odoo/odoo_client.py`, add a module constant `ENV_FILE = Path(__file__).with_name(".env")` and have `_load_dotenv()` read `ENV_FILE`, so tests can redirect it (research R12). Behaviour does not change.
- [X] T006 In `odoo/odoo_client.py`, add the exception hierarchy from `data-model.md` §6 Errors and contracts/odoo-client.md "Exceptions": `OdooError(RuntimeError)` with attributes `model`, `method`, `status` and `reason`, and the subclasses `OdooAuthError`, `OdooRequestError`, `OdooRetryExhausted` and `OdooConfigError`. Each message must contain what `data-model.md` §6 Errors."Message must contain" lists for that class. Add `register_secret(value)` and `redact(text)`: a module-level set of secrets, and masking of every registered secret plus any case-insensitive `bearer <token>` with `***` (contracts/odoo-client.md "Secret handling"; research R7). Call `register_secret(key)` in `OdooClient.__init__`. Change the current `RuntimeError` in `call()` to raise `OdooAuthError` for 401/403 and `OdooRequestError` for other 4xx and 5xx. Build messages through `redact`, use only Odoo's `message` field truncated to 500 characters, and never the `debug` field. Retries come in US2.
- [X] T007 In `odoo/odoo_extract.py`, refactor without changing behaviour. Change `main()` to `main(argv: list[str] | None = None) -> int` so it parses `argv`, and make the `__main__` block call `sys.exit(main())`. Add `make_uploader(volume) -> Callable[[Path, str], None]`, which wraps `WorkspaceClient().files.upload(f"{volume}/{rel}", fh, overwrite=True)` with the SDK imported lazily (research R9, R10; contracts/cli.md "Python entry point"). Add `StateError(Exception)` (`data-model.md` §6 Errors). Open extract files with `encoding="utf-8"` (`data-model.md` §2 Model extract file.Encoding).
- [X] T008 Create `tests/odoo/conftest.py` with autouse fixtures (research R12; quickstart US4-6):
  - set `ODOO_URL`, `ODOO_DB` and a known fake `ODOO_API_KEY` (`sk-test-SECRET-…`);
  - delete `ODOO_RETRY_ATTEMPTS`, `ODOO_RETRY_BASE_SECONDS`, `ODOO_RETRY_MAX_SECONDS` and `ODOO_TIMEOUT_SECONDS`;
  - monkeypatch `odoo_client.ENV_FILE` to a path under `tmp_path` that does not exist;
  - activate `responses` so unregistered requests fail;
  - clear the secret registry between tests.

  Add helpers:
  - `register_odoo(model, method, *responses_or_exceptions)` for ordered JSON-2 responses on `POST {ODOO_URL}/json/2/{model}/{method}`;
  - a `fields_get` stub for every model in `MODELS`;
  - a `FakeUploader` fixture that records `(local_path, relative_path)`, can fail on a named model, and is installed by monkeypatching `odoo_extract.make_uploader`;
  - a `run_extract(*args)` helper that calls `odoo_extract.main([...])` with `--out` and `--state` under `tmp_path`.
- [X] T009 [P] Close the first plan-review warning by updating `specs/002-reliable-odoo-extractor/spec.md`: add `not attempted (extraction failed before a file existed)` to the upload results in FR-014 and in User Story 3 Acceptance Scenario 1. This matches `data-model.md` §3 Model result.upload and contracts/log-events.md. Then remove the `not_attempted` line from plan.md "Follow-ups".
- [X] T010 [P] Write characterisation tests in `tests/odoo/test_normalize.py` for `normalize` (US4-1; FR-018). Cover every row of the flattening table for `data-model.md` §2 Model extract file: many2one `[id, name]` and `false`, many2many and one2many lists, `false` and `[]`, `false` on a char field and on a boolean field, and other values passed through unchanged.
- [X] T011 [P] Write characterisation tests in `tests/odoo/test_odoo_extract.py`, run without `--volume`:
  - `pagination` (US4-2): 0, 499, 500, 1000 and 1001 records with `PAGE = 500`. Each record is written once and the requests stop after the short or empty page. Check the `limit`/`offset`/`order` request bodies against `data-model.md` §2 "Extraction request".
  - `incremental` (US4-3): with a saved watermark, the `search_read` domain contains `["write_date", ">=", w]`. With `--full` it does not.
  - file layout and `_extracted_at` (FR-022): check `data-model.md` §2 Model extract file."Local path" and Model extract file."Extra field".

  These tests must pass against the code as it is after T005–T007.

**Checkpoint**: `python -m pytest tests/odoo -q` passes offline, and nothing reads `odoo/.env`.

---

## Phase 3: User Story 1 - No CRM change is lost when a run fails or only writes local files (Priority: P1) 🎯 MVP

**Goal**: A model's watermark moves only after that model's file has been uploaded. It is saved atomically before the next model and never saved without `--volume`. Any failure that stops the run exits with 1.

**Independent Test**: Use a simulated Odoo and the fake uploader. Make the upload fail for one model and run again: the second run asks for and uploads the same records. Run without `--volume`: the state file is byte-for-byte unchanged, or is not created if it did not exist (quickstart §2, rows US1-1 to FR-005).

### Tests for User Story 1 ⚠️ write first, make sure they fail

- [X] T012 [P] [US1] In `tests/odoo/test_odoo_extract.py`, add `upload_fails` (US1-1, SC-001, FR-002). With `--volume`, the fake uploader fails on `crm.stage`. Expect exit 1 and an unchanged `crm.stage` watermark. A second run sends a `search_read` domain with the old watermark and the fake uploader receives the same records.
- [X] T013 [P] [US1] In `tests/odoo/test_odoo_extract.py`, add `no_volume` (US1-2, SC-002, FR-001). (a) With an existing state file, the run exits 0, writes files, and leaves the state file bytes identical. (b) With no state file, none is created. Run both cases with and without `--full`.
- [X] T014 [P] [US1] In `tests/odoo/test_odoo_extract.py`, add `saved_per_model` (US1-3, FR-002): the upload fails on the third model in `MODELS` order. The first two models' new watermarks are on disk, the rest are unchanged, and the exit code is 1.
- [X] T015 [P] [US1] In `tests/odoo/test_odoo_extract.py`, add `no_rows_keeps` (US1-4, FR-003): a model that returns 0 rows keeps its previous watermark, with and without `--full`. Also add `no_write_date`: rows without `write_date` are uploaded and the watermark is unchanged. Test the new value of `data-model.md` §1 Watermark state.value: it is the largest `write_date` of the uploaded rows, compared as a string.
- [X] T016 [P] [US1] In `tests/odoo/test_odoo_extract.py`, add `atomic` (FR-004): monkeypatch `os.replace` in `odoo_extract` to raise. The original state file is intact, no temporary file is left in the state folder, and the exit code is 1.
- [X] T017 [P] [US1] In `tests/odoo/test_odoo_extract.py`, add `corrupt_state` (FR-005). Use three bad state files: invalid JSON, a JSON list, and an object with a non-string value (`data-model.md` §1 Watermark state, "Validation on read"). Without `--full` the run exits 1 before any Odoo request. With `--full` it logs a `state_unreadable` warning and exits 0. A missing file is treated as an empty state.
- [X] T018 [P] [US1] In `tests/odoo/test_odoo_extract.py`, add exit-status tests (US1-5, FR-006; contracts/cli.md "Exit status"). Each of these returns 1: an extraction `OdooRequestError`, an upload exception, a failed state save, and a missing API key (client `SystemExit`; nothing on stdout). Also check that `make_uploader` is called once before the first Odoo request when `--volume` is given, and not called without it (research R9).

### Implementation for User Story 1

- [X] T019 [US1] In `odoo/odoo_extract.py`, implement `load_state(path, full) -> dict` following `data-model.md` §1 Watermark state, "Validation on read", and validate `Watermark state.key` and `Watermark state.value`. A missing file gives `{}`. An unreadable file, invalid JSON, or anything other than an object of strings raises `StateError` naming the path and the reason. With `full=True` it logs a `state_unreadable` warning on logger `odoo.extract` and returns `{}`, using the fields `state_path` and `error` from contracts/log-events.md. With `full=True` and a readable file, it returns the file's contents so models with no rows keep their watermark (FR-003).
- [X] T020 [US1] In `odoo/odoo_extract.py`, implement `save_state(path, state)`. Write the whole object with `indent=2` to a temporary file in the same folder (`tempfile.NamedTemporaryFile(dir=path.parent, delete=False)`), then `flush`, `os.fsync`, and `os.replace` onto `path`. Delete the temporary file on failure and raise `StateError` (`data-model.md` §1 Watermark state "State transitions"; research R8; FR-004).
- [X] T021 [US1] In `odoo/odoo_extract.py`, restructure `main` into the per-model loop from `data-model.md` §1 "State transitions" and research R8:
  1. load the state, and create the uploader once if `--volume` is given;
  2. for each model in `MODELS`: extract, write the file if there are rows, upload it with the fake-replaceable uploader at the relative path `odoo/<folder>/<file>`, compute the new watermark as the largest `write_date` over rows that have one (otherwise keep the previous value), and call `save_state` only in the "upload ok with a new value" branch;
  3. never call `save_state` without `--volume`;
  4. stop at the first failing model.

  Requests use `state.get(model)` unless `--full` is given. Remove the end-of-run `state_path.write_text`.
- [X] T022 [US1] In `odoo/odoo_extract.py`, wrap the run in `main` so that `OdooError`, `StateError`, upload exceptions and the client's `SystemExit` for a missing key return 1 instead of raising, and `KeyboardInterrupt` is re-raised (research R10; contracts/cli.md "Exit status"). Argparse errors keep exit 2. Track the result of each model in memory with the fields of `data-model.md` §3 Model result. Set `Model result.upload` to one of `uploaded`, `skipped_no_volume`, `not_needed`, `failed` or `not_attempted`, `Model result.status` to `ok` or `failed`, and `Model result.watermark_saved` to true only when `save_state` ran for that model. US3 logs these results.

**Checkpoint**: T012–T018 and the Phase 2 tests pass. US1 is deliverable on its own as the MVP.

---

## Phase 4: User Story 2 - Temporary Odoo errors do not fail the nightly run; bad credentials fail at once (Priority: P1)

**Goal**: `OdooClient.call` retries read methods on timeouts, connection errors, 429 and 5xx, with exponential backoff, jitter and `Retry-After`. It fails at once on 401/403, other 4xx, non-JSON 2xx and permanent transport errors. It never retries writes, and it logs one `odoo_retry` line per retry.

**Independent Test**: A simulated Odoo answers 503, 503, 200 and the extract exits 0 with exactly two `odoo_retry` lines. A simulated 401 fails after exactly one request with "API key was rejected" (quickstart §2, rows US2-1 to FR-008).

### Tests for User Story 2 ⚠️ write first, make sure they fail

- [X] T023 [US2] Extend `tests/odoo/conftest.py` with a recording `sleep` fixture (a list of waits, no real sleep) and a seeded `random.Random`. Pass both to every `OdooClient` the tests create, including the one built inside `odoo_extract.main`, by monkeypatching `odoo_extract.OdooClient` with a `functools.partial` (contracts/cli.md "Python entry point").
- [X] T024 [P] [US2] In `tests/odoo/test_odoo_client.py`, add `two_503` (US2-1, FR-015): `search_read` answered 503, 503, 200 returns the 200 body. Exactly two `odoo_retry` records are captured on logger `odoo.client` (`caplog`), with attempts 1 and 2, `reason="http_503"`, the same `model` and `operation`, and `max_attempts=5`.
- [X] T025 [P] [US2] In `tests/odoo/test_odoo_client.py`, add `retried_reasons` and `backoff_grows` (US2-2, FR-007, FR-008). Each of `requests.Timeout`, `requests.ConnectionError`, `ChunkedEncodingError`, 429, 500 and 502 is retried with the matching `reason` (`timeout`, `connection_error`, `http_429`, `http_<status>`; contracts/log-events.md `odoo_retry`). The recorded waits follow `min(max, base × 2^(n−1)) × jitter` with jitter in [0.5, 1.0] (`data-model.md` §5 Retry policy "Wait after failed attempt n").
- [X] T026 [P] [US2] In `tests/odoo/test_odoo_client.py`, add `retry_after` (US2-3; research R5). A 429 with `Retry-After: 7` waits at least 7. An HTTP-date hint is honoured. `abc`, a negative value and a past date fall back to the backoff. `9999` is capped at `Retry policy.max_seconds` (`data-model.md` §5). Check `retry_after_s` in the log record.
- [X] T027 [P] [US2] In `tests/odoo/test_odoo_client.py`, add the following tests:
  - `auth_fails_fast` (US2-4, FR-009, SC-004): 401 and 403 on `fields_get` record exactly one request, raise `OdooAuthError` whose message contains "API key was rejected or lacks access", and do not sleep.
  - `permanent` (US2-5, FR-010): 400 and 404, a 200 with a non-JSON body, `SSLError` and `InvalidURL` are not retried, and raise `OdooRequestError` naming model, method and status or reason.
  - `exhausted` (US2-6, FR-011): 503 on every attempt makes 5 requests and raises `OdooRetryExhausted` with "after 5 attempts" and the last reason.
- [X] T028 [P] [US2] In `tests/odoo/test_odoo_client.py`, add the following tests:
  - `write_not_retried` (FR-012): 503 on `create` sends one request and raises `OdooRequestError`.
  - `retry=False` on `search_read` sends one request.
  - `retry_true_on_write` (plan-review warning): `call("crm.lead", "create", retry=True, ...)` raises `ValueError` before any request is sent, while `retry=True` on `search_read` behaves like `None`.
  - `env_override` and `invalid_config` (FR-008): `ODOO_RETRY_ATTEMPTS=2` gives 2 attempts, constructor arguments take precedence over environment variables, and each out-of-range or non-numeric value raises `OdooConfigError` naming the variable before any request. Test every range in the "Valid range" column of `data-model.md` §5: `Retry policy.attempts` ≥ 1, `Retry policy.base_seconds` ≥ 0, `Retry policy.max_seconds` ≥ base, and `Retry policy.timeout_seconds` > 0.
- [X] T029 [US2] In `tests/odoo/test_odoo_extract.py`, add an extractor-level `two_503` (US2-1, SC-003; plan-review warning). `odoo_extract.main([... "--volume", ...])` runs with the fake uploader, and `crm.lead` `search_read` is answered 503, 503, 200. Expect a return value of 0, exactly two `odoo_retry` lines for that request, and a saved `crm.lead` watermark. In the same file add an extractor-level `exhausted` test (exit 1, the failing model's watermark unchanged; US2-6) and an `auth_fails_fast` test (exit 1, one request recorded, finishes in under 5 s with no recorded sleeps; SC-004).

### Implementation for User Story 2

- [X] T030 [US2] In `odoo/odoo_client.py`, add retry configuration resolution and validation. Extend the `OdooClient.__init__` signature as contracts/odoo-client.md specifies: `timeout: float | None = None`, plus keyword-only `retry_attempts`, `retry_base_seconds`, `retry_max_seconds`, `sleep=time.sleep` and `rng=None`. Resolve each value from the constructor argument, then the environment (after `_load_dotenv`), then the default. Validate the ranges of `data-model.md` §5 Retry policy.attempts, Retry policy.base_seconds, Retry policy.max_seconds and Retry policy.timeout_seconds, and raise `OdooConfigError` with the message shape from contracts/odoo-client.md. Expose `retry_policy` (a dict with `attempts`, `base_seconds`, `max_seconds` and `timeout_seconds`) for the `run_start` event.
- [X] T031 [US2] In `odoo/odoo_client.py`, add `READ_METHODS = {"search_read", "read", "search", "search_count", "fields_get"}` (`data-model.md` §5 Retry policy "retried methods"; research R3) and outcome classification as research R2 tabulates it:
  - temporary: `Timeout`, `ConnectionError` except `SSLError`, `ChunkedEncodingError`, 429, 5xx;
  - auth: 401 and 403;
  - permanent: other 4xx, non-JSON 2xx, `SSLError`, `InvalidURL` and other `RequestException`.

  Exceptions created from `requests` exceptions are raised `from None`.
- [X] T032 [US2] In `odoo/odoo_client.py`, implement `_parse_retry_after(value) -> float | None` (research R5). It accepts non-negative numeric seconds or an HTTP date parsed with `email.utils.parsedate_to_datetime`, converted to seconds from now. It returns `None` for a missing, malformed, negative or past value.
- [X] T033 [US2] In `odoo/odoo_client.py`, rewrite `call(model, method, *, retry=None, **kwargs)` as the per-request state machine in `data-model.md` §5 Retry policy:
  - Compute the wait after failed attempt n as `min(max, base × 2^(n−1)) × rng.uniform(0.5, 1.0)`. For a 429 with a usable hint, use `min(max, max(hint, wait))`.
  - On a temporary failure, if the call is not retryable, raise `OdooRequestError`. If n equals the number of attempts, raise `OdooRetryExhausted`. Otherwise log and call `self._sleep(wait)`.
  - On success, return `resp.json()`.
- [X] T034 [US2] In `odoo/odoo_client.py`, log the `odoo_retry` event before each sleep. Use `logging.getLogger("odoo.client").warning("odoo_retry", extra={"fields": {...}})` with the fields `model`, `operation`, `attempt`, `max_attempts`, `reason`, `wait_s` (3 decimals) and `retry_after_s` from contracts/log-events.md, every string passed through `redact`. The client must not configure any handler (research R6).
- [X] T035 [US2] Define `retry=True` (plan-review warning). In `odoo/odoo_client.py`, `call()` raises `ValueError(f"retry=True is only allowed for read methods {sorted(READ_METHODS)}; {method} is not retried (FR-012)")` before sending when `retry is True` and `method not in READ_METHODS`. `retry=True` on a read method behaves like `None`. Document this in the `call` section of `specs/002-reliable-odoo-extractor/contracts/odoo-client.md`, and in research.md R3 replace "there is no opt-in for writes in this feature" with a pointer to this rule.
- [X] T036 [US2] Check `odoo/seed_odoo_crm.py` without editing it: `create` goes through `call` with `retry=None` and is therefore not retried, `search_count` is retried, and the script still imports and runs with the new client signature (spec Assumptions, "Seed script"). Record the result in the T058 report.

**Checkpoint**: T023–T029 pass together with all US1 tests. US1 and US2 together make an unattended nightly run safe.

---

## Phase 5: User Story 3 - Each run leaves a machine-readable trace (Priority: P2)

**Goal**: Every line the extractor writes is one JSON object on standard error, with the events `run_start`, `model_result`, `odoo_retry`, `state_unreadable` and `run_summary` exactly as contracts/log-events.md defines them. Nothing is written to standard output.

**Independent Test**: Run `main()` against a simulated Odoo and read standard error with `capsys`. Every line parses as JSON with `ts`, `level`, `logger` and `event`. There is one `model_result` per processed model with every required field, and `run_summary` is the last line, also on failure (quickstart §2, row US3).

### Tests for User Story 3 ⚠️ write first, make sure they fail

- [X] T037 [P] [US3] In `tests/odoo/test_odoo_extract.py`, add `log_shape` (US3-4, SC-005, FR-013). After a normal run with `--volume`, every line on stderr passes `json.loads`, has `ts` (ISO-8601 UTC with milliseconds and `Z`), `level`, `logger` and `event`, and stdout is empty.
- [X] T038 [P] [US3] In `tests/odoo/test_odoo_extract.py`, add `log_model_result` (US3-1, FR-014). There is exactly one `model_result` per processed model, with `model`, `records`, `file`, `upload`, `watermark_saved`, `watermark`, `duration_s` and `status`, and `error` only when the model failed. Cover the `data-model.md` §3 Model result.upload values `uploaded` (with `--volume`), `skipped_no_volume` (without), `not_needed` (0 rows), `failed` (upload error) and `not_attempted` (extraction error). Check that `Model result.status` is `failed` and the level is `ERROR` for the last two. Models after a failing one get no `model_result` line.
- [X] T039 [P] [US3] In `tests/odoo/test_odoo_extract.py`, add `log_run_summary` (US3-3, FR-016). `run_start` is the first line and has `mode`, `volume`, `state_path`, `models` and `retry`. `run_summary` is the last line in four cases:
  - success: `result="succeeded"` and the counts `models_processed`, `models_total`, `records_total` and `files_uploaded`;
  - failure: `result="failed"` and a redacted `error` that includes the error class name;
  - missing key: `result="failed"`;
  - `KeyboardInterrupt` raised by the fake uploader: `result="interrupted"`, and the exception is re-raised.
- [X] T040 [P] [US3] In `tests/odoo/test_odoo_extract.py`, add `log_retry_line` (US3-2): in an extractor run with one 503, the `odoo_retry` line goes through the JSON formatter with every field from contracts/log-events.md and `logger="odoo.client"`.

### Implementation for User Story 3

- [X] T041 [US3] In `odoo/odoo_extract.py`, implement `JsonLinesFormatter(logging.Formatter)` (research R6; contracts/log-events.md "Line format"). It writes `ts` as UTC ISO-8601 with milliseconds and `Z`, `level`, `logger`, and `event` from `record.msg`, merges `record.fields`, serialises with `json.dumps(ensure_ascii=False)` on a single line, and applies `odoo_client.redact` to the serialised line as the second masking layer (research R7). Also implement `configure_logging()`, which attaches one `StreamHandler(sys.stderr)` with this formatter to the `odoo` logger at level INFO, does nothing if it is already attached, and sets `propagate=False`. Call it from `main`.
- [X] T042 [US3] In `odoo/odoo_extract.py`, replace every `print` with events on logger `odoo.extract`:
  - `run_start` with `retry=odoo.retry_policy`;
  - one `model_result` per processed model, built from the in-memory model result of T022 (`data-model.md` §3 Model result; INFO when ok, ERROR when failed, `duration_s` rounded to 3 decimals);
  - `run_summary` in a `finally`-style path so it is always the last line, with the `result` values `succeeded`, `failed` and `interrupted` from contracts/log-events.md.

  If the client cannot be created (missing key or `OdooConfigError`), log `run_summary` without `run_start`.
- [X] T043 [US3] Update the module docstring and the `--help` texts of `--volume`, `--state` and `--full` in `odoo/odoo_extract.py` (FR-023; contracts/cli.md "Command"). They must say that watermarks move only after a model's file has been uploaded, are never written without `--volume`, are written atomically, and that progress is written as JSON lines to standard error, plus the new `ODOO_RETRY_*` and `ODOO_TIMEOUT_SECONDS` variables. Option names and defaults stay unchanged (FR-022).
- [X] T044 [US3] In `tests/odoo/test_odoo_extract.py`, add a test that `--help` output (`main(["--help"])` raises `SystemExit(0)`) mentions "upload", "--volume" and "JSON lines", and that the options `--out`, `--volume`, `--state` and `--full` are still present (FR-022, FR-023). Run T038 again to confirm that `not_attempted` appears as the T009 change to spec.md describes.

**Checkpoint**: T037–T044 pass together with all US1 and US2 tests.

---

## Phase 6: User Story 4 - The extractor's behaviour is protected by automated tests (Priority: P2)

**Goal**: The secret rule is proven. The tests are isolated and offline, coverage of the two extractor files is at least 80% and enforced by the CI `test` job, and the extractor tests add less than 10 s.

**Independent Test**: With no network and no Odoo or Databricks credentials, run `python -m pytest -q --durations=5 --cov`. Every test passes and the coverage total for `odoo/odoo_client.py` and `odoo/odoo_extract.py` is at least 80% (quickstart §1).

### Tests for User Story 4

- [X] T045 [P] [US4] Create `tests/odoo/test_secrets.py`, client half (US4-5, FR-017, SC-006). Use the fake key from conftest and run the success, retry (503 then 200), fail-fast (401) and exhausted (503 ×5) scenarios. Also run a 400 whose body `message` echoes `Authorization: bearer <key>` and contains the key in plain text. Check that the key appears in none of the `caplog` messages or `fields` values, `str(exc)`, `repr(exc)`, `exc.args` or `exc.reason`, and that `__cause__` is `None` for exceptions created from `requests` exceptions.
- [X] T046 [P] [US4] Add the extractor half to `tests/odoo/test_secrets.py`. Run `odoo_extract.main` for the same four scenarios plus the echoing-body case, and check that the key appears in no line of the captured stderr. Also check the sink layer: a log call on `odoo.extract` that puts the key directly in a field is masked to `***` by `JsonLinesFormatter`.
- [X] T047 [P] [US4] Create `tests/odoo/test_isolation.py` (US4-6, FR-019). Write a real `.env` containing `ODOO_API_KEY=should-not-be-read` at the path the unpatched `ENV_FILE` would point to (use `tmp_path` and `monkeypatch` to swap `ENV_FILE` back only inside this test, never touching the real `odoo/.env`). Show that the autouse fixture prevents it from being read: the client uses the conftest key. Show that a request to an unregistered URL raises `requests.ConnectionError` from `responses`. Show that no recorded sleep exceeds 0 real seconds by checking that the test's duration is under 1 s.

### Implementation for User Story 4

- [X] T048 [US4] Run `python -m pytest tests/odoo -q --cov --cov-report=term-missing`. Add tests to `tests/odoo/test_odoo_client.py` or `tests/odoo/test_odoo_extract.py` for uncovered branches until the total for `odoo/odoo_client.py` and `odoo/odoo_extract.py` is at least 80%. Do not add `# pragma: no cover` except on the `if __name__ == "__main__":` line (FR-020).
- [X] T049 [US4] In `.github/workflows/ci.yml`, change the `test` job step `Run tests (pytest)` from `python -m pytest -q --durations=5` to `python -m pytest -q --durations=5 --cov`. Keep the job name `test`, the step name and `timeout-minutes: 1` (contracts/cli.md "Test check"; research R14).
- [X] T050 [US4] Check the time budget (SC-007). Run `python -m pytest tests/odoo -q --durations=10`: `tests/odoo` must take less than 10 s in total, and no single test may take more than 1 s. Fix any test that sleeps for real.

**Checkpoint**: The full suite passes with `--cov` at 80% or more, offline, and all four stories are complete.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Documentation, lint, end-to-end validation and the report to the coordinator.

- [X] T051 [P] In `odoo/.env.example`, add the four new variables commented out with their defaults: `# ODOO_RETRY_ATTEMPTS=5`, `# ODOO_RETRY_BASE_SECONDS=1`, `# ODOO_RETRY_MAX_SECONDS=30` and `# ODOO_TIMEOUT_SECONDS=120` (contracts/cli.md "Environment variables").
- [X] T052 [P] In `README.md`, update the Odoo extract paragraph ("Getting data out of Odoo", around line 80) and setup step 8 (around line 172). Say that progress is written as JSON lines on standard error, that watermarks move only after a successful upload and never without `--volume`, and that temporary Odoo errors are retried with the `ODOO_RETRY_*` settings.
- [X] T053 [P] In the module docstring of `odoo/odoo_client.py`, document the retry policy, the `ODOO_RETRY_*` and `ODOO_TIMEOUT_SECONDS` variables, the exception classes, and the rule that writes are not retried (contracts/odoo-client.md).
- [X] T054 Run `ruff check .` with `requirements-lint.txt` installed and fix every finding in `odoo/` and `tests/odoo/` without adding per-file ignores (plan "Constitution Check", lint row).
- [X] T055 Run every step of `specs/002-reliable-odoo-extractor/quickstart.md` offline: §1, the `-k` keywords from §2, the §3 smoke checks (missing key gives one `run_summary` failed line and exit 1 without creating a state file; `--help` text) and §4 lint. Fix any mismatch with quickstart.md, either in the code or in quickstart.md.
- [X] T056 Run `python -m pytest -q --durations=5 --cov` on the whole suite (the forecast and generator tests plus `tests/odoo`) and confirm that the existing tests still pass and the coverage table lists only the two extractor files.
- [ ] T057 After the coordinator has authorised a push, look at the first CI run of the `test` job in `.github/workflows/ci.yml`. Confirm that it installs the pins on Python 3.11 (closing T002 if that check was deferred) and that the `--cov` step finishes within `timeout-minutes: 1`. If it does not, report it to the coordinator instead of raising the timeout yourself.
- [X] T058 Write the implementation report for the coordinator. Do not edit `specs/001-ci-pipeline/`. The report must say:
  - that `specs/001-ci-pipeline/contracts/ci-checks.md` still documents `python -m pytest -q --durations=5` while `.github/workflows/ci.yml` now runs `... --cov`, and that the coordinator should decide whether F1's contract gets a note;
  - that the work stayed on `nsandrin-clean` instead of docs/plan.md's `feature/F<n>-<short-name>`, and that the decision is the coordinator's;
  - the T002 Python 3.11 result;
  - the T036 seed-script check.

---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (Phase 1)**: no dependencies. T002 depends on T001.
- **Foundational (Phase 2)**: depends on Setup and blocks every story. T008 depends on T005–T007. T010 and T011 depend on T008.
- **US1 (Phase 3)**: depends on Phase 2.
- **US2 (Phase 4)**: depends on Phase 2. Its client work (T023–T028, T030–T035) is independent of US1. The extractor-level T029 needs US1's T022 (exit codes, `--volume` loop), so do US1 first or finish T022 before T029.
- **US3 (Phase 5)**: depends on US1 T022 (the in-memory model result) and on US2 T034 (the `odoo_retry` record, used by T040). It can start after US1 if T040 waits for US2.
- **US4 (Phase 6)**: T045 depends on US2. T046 depends on US3 T041. T048–T050 depend on all earlier stories.
- **Polish (Phase 7)**: depends on all stories. T057 needs a push, which needs coordinator authorisation.

### User story completion order

```text
Setup → Foundational → US1 (MVP) → US2 → US3 → US4 → Polish
                        └─ US2 client tasks (T023–T028, T030–T035) may run alongside US1
```

### Within each story

- Tests first; make sure they fail.
- In `odoo/odoo_client.py`: configuration (T030), then classification (T031), `Retry-After` (T032), the loop (T033), logging (T034) and the `retry` flag (T035). These tasks edit the same file, so they run one after another.
- In `odoo/odoo_extract.py`: `load_state` (T019), then `save_state` (T020), the loop (T021) and exit handling (T022). The logging work (T041–T043) comes later.

### Parallel opportunities

- Phase 1: T003 and T004 alongside T001 and T002.
- Phase 2: T009, T010 and T011 once T008 is done. T009 touches only spec.md and plan.md.
- US1 tests T012–T018 are separate tests in one file. Several people can write them at once if the edits are merged carefully; for one implementer they run in sequence.
- US2 tests T024–T028 are all in `test_odoo_client.py` and can be written alongside US1's `test_odoo_extract.py` tests.
- US4: T045, T046 and T047 are separate files or separate halves of a file.
- Polish: T051, T052 and T053 are separate files.

## Parallel Example: User Story 2

```text
# While US1 is implemented in odoo/odoo_extract.py, a second worker can write the client tests:
Task: "T024 [US2] two_503 in tests/odoo/test_odoo_client.py"
Task: "T025 [US2] retried_reasons / backoff_grows in tests/odoo/test_odoo_client.py"
Task: "T026 [US2] retry_after in tests/odoo/test_odoo_client.py"
# then implement T030 → T035 in odoo/odoo_client.py one after another
```

## Parallel Example: User Story 4

```text
Task: "T045 [US4] client half of tests/odoo/test_secrets.py"
Task: "T047 [US4] tests/odoo/test_isolation.py"
```

---

## Implementation Strategy

### MVP first (User Story 1 only)

1. Phase 1, including the Python 3.11 check in T002.
2. Phase 2: isolation, error and redaction primitives, the seams, and the characterisation tests.
3. Phase 3 (US1): watermark safety and exit codes. **Stop and validate**: no CRM change can be lost, which is the main risk F2 exists to remove.

### Incremental delivery

1. US1: watermark safety (MVP).
2. US2: retries and fail-fast. A nightly run now survives temporary errors, and SC-003 is proven at the extractor level by T029.
3. US3: JSON-lines trace.
4. US4: secrets proof and the coverage gate in CI.
5. Polish: documentation, lint, quickstart, CI timing and the coordinator report.

## Notes

- The task IDs follow the execution order. [P] means a different file and no dependency on an incomplete task.
- Every task that implements a constrained field cites it as `data-model.md` §n Entity.field. The cited rule is canonical, and tasks do not restate it unless they narrow it. T035 narrows the contract by defining `retry=True`.
- Do not create branches, commit, edit `specs/001-ci-pipeline/`, or call a live Odoo or Databricks system.
