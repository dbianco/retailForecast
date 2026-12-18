# Tasks: Reliable Odoo Extractor

**Input**: Design documents from `/specs/002-reliable-odoo-extractor/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, contracts/log-events.md, quickstart.md

**Tests**: Requested by the spec (User Story 4, FR-013). Each story phase includes its tests, written first and failing before the implementation. Tests use a fake HTTP session and a fake uploader, with no network.

**Organization**: Grouped by user story. US1 and US2 are both P1 and independent of each other; US3 builds on the events they emit; US4 holds the cross-cutting coverage gate and the leftover normalisation and paging tests.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story the task belongs to (US1 to US4)
- Source, comments, log messages and test names are in English (global rule). Keep Python 3.9 compatibility (`from __future__ import annotations`, no `match`).

## Path Conventions

Flat scripts in `odoo/`, tests in `tests/odoo/`, config at the repository root (see plan.md, Project Structure).

## Decisions taken from the plan review (`reviews/plan-review.md`)

- `run()` uses the signature in `contracts/cli.md`: `run(client, out, volume, state_path, full=False, uploader=None, now=None) -> int`. Treat R10 in research.md as superseded (T021 aligns it).
- The saved state always merges with the prior entries. `--full` and a corrupt or missing state file only change what is *read* for this run's `since` values, never which entries get dropped from the saved file (T009, T012).
- `OdooClient.create` passes `retry=False` so the seed script's writes are never retried (T019).
- A missing `ODOO_API_KEY` exits with code 2, as `contracts/cli.md` states (T027).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Test tooling and configuration so that the new tests run locally and in CI.

- [ ] T001 Add `requests` and `pytest-cov` to `requirements-test.txt` (`requirements-dev.txt` already includes it)
- [ ] T002 Update `pyproject.toml`: add `"odoo"` to `pythonpath` under `[tool.pytest.ini_options]`, and add `[tool.coverage.run]` with `source = ["odoo"]` and `omit = ["odoo/seed_odoo_crm.py"]`
- [ ] T003 [P] Update the test step of `.github/workflows/ci.yml` to run `pytest --cov --cov-fail-under=80`; keep every job name unchanged
- [ ] T004 [P] **Decision: skip.** The existing `tests/` layout has no `__init__.py` and the new test files in `tests/odoo/` have unique basenames, so pytest discovery works without a package marker. Creating `tests/odoo/__init__.py` would also risk shadowing the `odoo` package import name. No action; close with the commit message `tasks(T004): no change needed, see decision`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The refactors and test doubles every story depends on.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [ ] T005 Create `tests/odoo/conftest.py` with `FakeSession` (scripted responses: status, JSON body, headers, or a raised exception; records every request), `FakeUploader` (records `(local_path, remote_path)` calls, can be told to fail), a fake clock and recording `sleep`, a `FAKE_API_KEY` constant such as `sk-test-LEAKCHECK-123`, and a fixture that builds an `OdooClient` over the fakes. **Depends on T006** (the fixture wires `session`, `policy` and `sleep` through the new `__init__` parameters T006 adds); run T005 after T006, not in parallel
- [ ] T006 Refactor `OdooClient.__init__` in `odoo/odoo_client.py` to accept optional `session`, `policy` and `sleep` (defaults: a real `requests.Session`, the default `RetryPolicy`, `time.sleep`) as in `contracts/cli.md`; behaviour stays the same for existing callers
- [ ] T007 Split `main()` in `odoo/odoo_extract.py` into `parse_args()` and `run(client, out, volume, state_path, full=False, uploader=None, now=None) -> int` per `contracts/cli.md`, with `main()` only wiring the real client and uploader; move the Databricks SDK upload into a default uploader that imports `databricks.sdk` lazily; behaviour stays the same until the story tasks change it

**Checkpoint**: Fakes exist and `run()` is callable from tests. Stories can start.

---

## Phase 3: User Story 1 - No CRM change is lost when a run fails (Priority: P1) 🎯 MVP

**Goal**: A model's marker moves only after its file was delivered, and the state file is never left partial.

**Independent Test**: Run `run()` with an uploader that fails or with no volume, and check that `extract_state.json` is byte-identical and the next run re-extracts the same records (`quickstart.md` step 3).

### Tests for User Story 1 ⚠️ (write first, confirm they fail)

- [ ] T008 [P] [US1] In `tests/odoo/test_watermark.py`, add tests for acceptance scenarios 1 to 4 and the edge cases: marker unchanged when the upload fails or the run is interrupted before delivery; no `--volume` leaves the state file byte-identical (SC-002); with two models, the first delivered and the second failing, only the first marker advances; after a delivered file the marker equals the maximum `write_date` in that file (see `data-model.md` Watermark state); a model with no changed records delivers no file and keeps its marker; a second run after a failed upload re-extracts the same records (SC-001)
- [ ] T009 [P] [US1] In `tests/odoo/test_watermark.py`, add tests for state persistence (FR-009): the state is written through a temp file in the same folder and `os.replace` (simulate a crash between the two and assert the old file is intact); a missing, empty or corrupt state file is treated as empty state with no salvage (consistent with T010 returning `{}` and `data-model.md`), and the saved file is rebuilt from the markers this run commits; `--full` ignores existing entries for the read but does not drop them from the saved file

### Implementation for User Story 1

- [ ] T010 [US1] In `odoo/odoo_extract.py`, add `load_state(path)` and `save_state(path, state)`: `load_state` returns `{}` for a missing, empty or corrupt file and reports which of these happened (for the `state_reset` event); `save_state` writes `<state>.tmp` in the same directory, calls `fsync`, then `os.replace` (research R6, FR-009)
- [ ] T011 [US1] In `odoo/odoo_extract.py`, rework the per-model loop in `run()` to the deliver-then-commit order: extract, write the file, upload it with the uploader, and only then set `state[model]` to the maximum `write_date` of the delivered file and call `save_state`; with `volume` unset nothing commits (FR-006, FR-007); skip the file, upload and commit when no records were read; an exception raised by the uploader is caught at the model boundary (not the run boundary) so only the current model fails — its marker stays unchanged, previously committed markers stand, and the loop continues with the next model (see T020 for the `delivery: failed` wiring and T013 for the exit code)
- [ ] T012 [US1] In `odoo/odoo_extract.py`, implement the merge rule: `run()` builds the `since` values from `load_state` (or none for `--full`), but always saves into a copy of the previously loaded state so entries are never dropped; track each model's status (`ok`, `no_changes`, `not_delivered`, `failed`) as in `data-model.md` Model extract
- [ ] T013 [US1] In `odoo/odoo_extract.py`, make a failure on one model not stop the others and not roll back markers already committed; the run returns exit code 1 when any model failed (FR-008, R8), whether the failure was an `OdooRetriesExhausted`, an `OdooRequestError` or an uploader exception caught in T011. Auth failures are handled in US2

**Checkpoint**: US1 tests pass; a failed or skipped upload never moves a marker.

---

## Phase 4: User Story 2 - Temporary CRM errors do not fail the run (Priority: P1)

**Goal**: The client retries timeouts, rate limits and server errors with growing waits, and fails at once on credential errors.

**Independent Test**: Two 503 responses then a success complete with exactly two retries; a 401 raises with no retry (`quickstart.md` step 2).

### Tests for User Story 2 ⚠️

- [ ] T014 [P] [US2] In `tests/odoo/test_client_retry.py`, add tests for retry behaviour at the client level, asserting only on the recorded `sleep` calls, the number of requests the fake session saw, and the exceptions raised: 503, 503, then 200 returns the body after exactly two recorded sleeps of 1 s and 2 s (the test MUST build `RetryPolicy(..., jitter=0)` and pass it through the T006 `policy` parameter so the assertion is exact); `requests.Timeout`, `requests.ConnectionError` and a 429 are retried like a 5xx; a numeric `Retry-After` is used and capped at `max_delay`, and an HTTP-date value falls back to backoff (research R3); exhausting `max_attempts` raises `OdooRetriesExhausted` carrying the attempt count and last reason. Marker-level consequences and the `retry` event shape are verified in US3 (T022), not here
- [ ] T015 [P] [US2] In `tests/odoo/test_client_retry.py`, add tests that 401 and 403 raise `OdooAuthError` after exactly one request with a message naming credentials and `ODOO_API_KEY`, that another 4xx (for example 400 or 404) raises `OdooRequestError` after one request with status and truncated detail, and that `create` is never retried (a 503 on `create` fails after one attempt)
- [ ] T016 [P] [US2] In `tests/odoo/test_run_failures.py` (new), add tests for run-level behaviour that assert only on exit codes and marker state, not on event shapes: an auth error aborts the run immediately with exit code 2 and no further marker advances after the auth error (markers already committed in this run are kept per T013/FR-008); a transient failure on one model lets the other models run, that model's marker is unchanged while the others advance, and `run()` returns exit code 1; an uploader exception on one model is treated the same as a transient failure (only that model fails, prior markers stand, run exits 1 — see T020 for the `delivery: failed` wiring). The event-shape checks (`auth_failed`, `model_failed` fields including `attempts`) are verified in US3 (T022)
- [ ] T036 [P] [US2] In `tests/odoo/test_cli_options.py` (new), add tests for the new `--max-attempts` and `--max-wait` options that cover: `parse_args()` default values match the `RetryPolicy` defaults in `data-model.md`; passing `--max-attempts 3 --max-wait 5` builds a `RetryPolicy` with those values; a retry loop built from an overridden policy stops after exactly `max_attempts` attempts and never sleeps longer than `max_wait` seconds (recorded via the fake `sleep`); each of the invalid values `0`, `-1` and `2.5` on EITHER `--max-attempts` or `--max-wait` exits via argparse's usage-error path with code 2 and a clear message — both options require a positive integer (`>= 1`)

### Implementation for User Story 2

- [ ] T017 [US2] In `odoo/odoo_client.py`, define the error classes `OdooError`, `OdooAuthError`, `OdooRequestError`, `OdooTransientError` and `OdooRetriesExhausted` as described in `data-model.md` Errors, and the `RetryPolicy` dataclass with the defaults in `data-model.md` RetryPolicy (`max_attempts`, `base_delay`, `factor`, `max_delay`, `jitter`)
- [ ] T018 [US2] In `odoo/odoo_client.py`, rewrite `OdooClient.call` with the retry loop: retry `requests.Timeout`, `requests.ConnectionError`, 429 and 5xx; honour a numeric `Retry-After` capped at `max_delay`; map 401/403 to `OdooAuthError` (message names credentials and `ODOO_API_KEY`) and other 4xx to `OdooRequestError`; raise `OdooRetriesExhausted` after the limit; call the injected `sleep`; never put headers or the key in exception text (FR-001 to FR-004, FR-010)
- [ ] T019 [US2] In `odoo/odoo_client.py`, add a `retry: bool = True` parameter to `call` and make `OdooClient.create` pass `retry=False`; keep `odoo/seed_odoo_crm.py` unchanged
- [ ] T020 [US2] In `odoo/odoo_extract.py`, handle the errors in `run()`: an `OdooAuthError` emits an `auth_failed` line and returns 2 immediately; `OdooRetriesExhausted` and `OdooRequestError` fail only the current model (T013) and the run returns 1; an uploader exception (raised inside T011's upload step) is caught at the model boundary and emits that model's `model_done` with `delivery: "failed"` (per `contracts/log-events.md` — upload failure reuses the existing `failed` value of `delivery` on `model_done`, not a separate `model_failed` event; the exception class and message are NOT carried in the event, since `model_done` has no error field in the contract), markers for prior models stand, run exits 1. During US2 the event emission is a plain `print(...)` to stderr with the event name and the essential fields as a human-readable text line (the US2 checkpoint says "still printed as text"); T027 later replaces those `print` calls with the structured JSON emitter from T025 (`setup_logging`) as a mechanical swap. Add `--max-attempts` and `--max-wait` to `parse_args()` as positive integers (`>= 1`) using an `argparse` type (a single `positive-int` validator reused for both) that rejects non-integers, negatives and zero; invalid values use argparse's own usage-error path which exits with code 2 (`contracts/cli.md`); build the `RetryPolicy` from the parsed values
- [ ] T021 [P] [US2] Final consistency check across the five spec-side artifacts. Re-read `specs/002-reliable-odoo-extractor/research.md` R10, `specs/002-reliable-odoo-extractor/plan.md` Design Decision 1 and Project Structure, `specs/002-reliable-odoo-extractor/data-model.md` Watermark state Rules, and `specs/002-reliable-odoo-extractor/contracts/cli.md` Behaviour, and confirm all five carry the same `run()` signature, the merge-on-`--full` wording, the `retry=False` note on `OdooClient.create`, the seven test-file list (`test_watermark.py`, `test_client_retry.py`, `test_run_failures.py`, `test_cli_options.py`, `test_logging_and_secrets.py`, `test_jsonlog.py`, `test_normalize_and_paging.py`), and the exit-code 2 behaviour. Fix any residual drift only. Most of this was aligned by an earlier pass; this task is a check, not a rewrite

**Checkpoint**: US1 and US2 both work at the exit-code and marker level; unattended runs survive brief outages and stop on bad credentials. The JSON event stream is still printed as text until US3 lands; T022 adds the final event-shape coverage.

---

## Phase 5: User Story 3 - Each run leaves a machine-readable trace (Priority: P2)

**Goal**: One JSON line per event on stderr, with the API key never present.

**Independent Test**: Run an extract and parse every captured stderr line as JSON; check each model's fields and scan for the fake key (`quickstart.md` step 4).

### Tests for User Story 3 ⚠️

- [ ] T022 [P] [US3] In `tests/odoo/test_logging_and_secrets.py`, add tests for the event shapes in `contracts/log-events.md` — assertions must match the contract exactly, no extra fields: every captured line parses as structured JSON with `ts`, `level`, `event`; each model has a `model_done` with `records_read`, `file`, `delivery` (`delivered`, `skipped`, `failed` or `none`), `marker` and `duration_s`, including a zero-record model; the upload-failure scenario from T016 is re-exercised here and emits `model_done` with `delivery: "failed"` for the failed model, with NO `model_failed` event for that upload (per the contract, upload failures do not emit `model_failed`); each retry is its own `retry` event with `model`, `method`, `attempt`, `reason` and `wait_s` (the 503, 503, 200 scenario from T014 is re-exercised here under `setup_logging` and the two `retry` events are asserted); `run_started` and `run_finished` carry their fields; `state_reset` fires with `reason: "corrupt"` when the state file is unreadable, with `reason: "missing"` when the file does not exist on disk, and with `reason: "full_flag"` when `--full` is passed on an otherwise readable state; the transient-failure-on-one-model scenario from T016 (retries exhausted during extraction) is re-exercised under `setup_logging` and emits `model_failed` with exactly the contract fields — `model`, `error` (redacted), and `attempts` equal to the retry count that was reached (no `reason` field, no `delivery` field); an auth error emits `auth_failed` with only the contract field — `error` (redacted, mentioning credentials) — and no `model` or `reason` field
- [ ] T023 [P] [US3] In `tests/odoo/test_logging_and_secrets.py`, add secret tests with `FAKE_API_KEY`: run successful, retried, auth-failed and exhausted-retry scenarios, and assert the key appears nowhere in captured stderr, exception text (`str` and `repr`), or log records, including when a fake `requests` exception echoes the URL or a header (SC-006)
- [ ] T024 [P] [US3] Create `tests/odoo/test_jsonlog.py` with unit tests for the formatter and filter: key replaced by `***` in `msg`, `args`, event fields and formatted exception text; non-string field values are serialised safely
- [ ] T035 [P] [US3] In `tests/odoo/test_run_failures.py` (reuse the file from T016), add a test that invoking `main()` with `ODOO_API_KEY` unset raises `SystemExit` with code 2 and the captured stderr contains a one-line message naming credentials. The test MUST patch `odoo.odoo_client._load_dotenv` (or point its env file path to a tmp directory) BEFORE unsetting `ODOO_API_KEY`, otherwise a developer's `odoo/.env` would be read at `OdooClient.__init__` and the test would not be hermetic. Capture stderr with `capsys`/`capfd` and assert the one-line credentials message is present and that the fake API key value (`FAKE_API_KEY` from `conftest.py`, substituted into `ODOO_API_KEY` and then unset for this test) never appears in stderr (covers the `odoo_client.py:38` change in T027)

### Implementation for User Story 3

- [ ] T025 [US3] Create `odoo/jsonlog.py` with `JsonFormatter` (one object per line with `ts` in UTC ISO-8601, `level`, `event`, and event fields), `RedactingFilter` (replaces the key value with `***` in `msg`, `args`, event fields and exception text), and `setup_logging(api_key)` writing to stderr (research R4, R5)
- [ ] T026 [US3] In `odoo/odoo_client.py`, log a `retry` event for each retry (`model`, `method`, `attempt`, `reason`, `wait_s`) through the module logger
- [ ] T027 [US3] In `odoo/odoo_extract.py`, replace every `print` (including the US2 text-line event emission from T020) with the structured JSON emitter: `run_started`, `state_reset` (`missing`, `corrupt` or `full_flag`), `model_done`, `model_failed`, `auth_failed`, `run_finished`; call `setup_logging` from `main()`; print nothing to stdout. Also edit `odoo/odoo_client.py:38` so the missing-key check writes the one-line credentials message to stderr and THEN exits with code 2 — in that exact order: `print("Set ODOO_API_KEY to your Odoo API key", file=sys.stderr); raise SystemExit(2)`. Today the line is `raise SystemExit("Set ODOO_API_KEY ...")`, which prints the message AND exits with code 1; a bare `SystemExit(2)` would exit 2 but print nothing, so the two statements MUST be kept in the print-then-exit order. Keep the message tech-neutral and never echo the environment variable's value (`contracts/cli.md` exit code 2)

**Checkpoint**: A run's stderr is fully machine-parseable and key-free.

---

## Phase 6: User Story 4 - Extractor behaviour is verified by automated tests (Priority: P2)

**Goal**: The existing behaviour that stories 1 to 3 must not break is pinned, and the 80% coverage gate holds.

**Independent Test**: `pytest --cov --cov-fail-under=80` passes with no network access (`quickstart.md` step 1).

### Tests for User Story 4 ⚠️

- [ ] T028 [P] [US4] In `tests/odoo/test_normalize_and_paging.py`, add tests for `normalize`: many-to-one becomes `<field>_id` and `<field>_name` columns; many-to-many and one-to-many stay as lists of ids; `false` becomes `null` (FR-011)
- [ ] T029 [P] [US4] In `tests/odoo/test_normalize_and_paging.py`, add tests for `extract_model` paging: a model spanning several pages (page size 500, use a smaller test page size or a large fake data set) returns every record exactly once, and the last short page ends the loop (FR-012); archived records are included in the domain
- [ ] T030 [US4] Run `pytest --cov --cov-fail-under=80` and, if the total for `odoo/` (seed script omitted) is below 80%, add the missing tests to the file that matches the uncovered code

**Checkpoint**: All four stories are verified and the gate passes.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [ ] T031 [P] Run `ruff check .` and fix findings in `odoo/` and `tests/odoo/` (import order, line length 130)
- [ ] T032 [P] Update `CLAUDE.md` (Odoo extract bullet and Commands) and `README.md` where they describe the extract: deliver-then-commit markers, retries, JSON logs on stderr, the new options and exit codes
- [ ] T033 Check Python 3.9 compatibility of the new code by running the tests under 3.9 if available, or by reviewing for `match`, `X | Y` outside annotations and other 3.10+ syntax
- [ ] T034 Run the manual steps in `quickstart.md` that need no Odoo (steps 1 to 4); run step 5 only if a local Odoo is available, and record which steps ran

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies. T003 and T004 run in parallel with each other after T001.
- **Foundational (Phase 2)**: Depends on Setup. T006 and T007 can run in parallel with each other (different files). T005 depends on T006 (it uses the new `session`/`policy`/`sleep` parameters) and so runs after T006; it can run in parallel with T007.
- **User Stories (Phase 3+)**: All depend on Phase 2.
  - **US1** and **US2** touch the same two files, so run them one after the other (US1 first as the MVP), though their tests (T008, T009, T014 to T016) can be written in parallel.
  - **US3** depends on US1 and US2: it adds the JSON log format on top of the seam those stories already use. T025 (`jsonlog.py`) introduces the format, T026 wires `retry` events into the retry loop T018 built, T027 replaces the prints in `run()` with `run_started`/`model_done`/`model_failed`/`auth_failed`/`run_finished` events over the exit-code and marker behaviour T011–T013 and T020 established. The event-shape assertions (retry fields, auth_failed fields, model_failed fields) all live in T022 under US3.
  - **US4** tests (T028, T029) only depend on Phase 2 and can run in parallel with any story; T030 runs last.
- **Polish (Phase 7)**: After all stories.

### Within Each Story

- Tests first and failing, then implementation.
- Errors and policy (T017) before the retry loop (T018); T018 before T019 and T020.
- `load_state`/`save_state` (T010) before the commit logic (T011) and merge rule (T012).

### Parallel Opportunities

- T003 and T004 together (T004 is a no-op decision). T006 and T007 together; T005 after T006 (parallel with T007 only).
- T008 and T009 together (same file: coordinate as two test groups); T014, T015, T016, T036 together.
- T022, T023, T024, T035 together; T028 and T029 together.
- T031 and T032 together.

---

## Parallel Example: User Story 2 tests

```text
Task: "Retry behaviour tests in tests/odoo/test_client_retry.py"      (T014)
Task: "Auth and 4xx tests in tests/odoo/test_client_retry.py"         (T015)
Task: "Run-level failure tests in tests/odoo/test_run_failures.py"    (T016)
Task: "CLI option tests in tests/odoo/test_cli_options.py"            (T036)
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1: Setup. 2. Phase 2: Foundational. 3. Phase 3: US1. 4. Validate with `pytest tests/odoo/test_watermark.py`. The extract no longer loses changes, which is the core risk.

### Incremental Delivery

Setup and Foundational, then US1 (no lost changes), US2 (retries), US3 (logs), US4 (coverage gate), and Polish. Each step leaves ruff and pytest green.

---

## Notes

- Constraint citations: retry defaults and wait formula come from `data-model.md` RetryPolicy (`RetryPolicy.max_attempts`, `RetryPolicy.base_delay`, `RetryPolicy.factor`, `RetryPolicy.max_delay`, `RetryPolicy.jitter`); the marker value and rules from `data-model.md` Watermark state; status values from `data-model.md` Model extract (`status`). Tasks above cite them instead of restating the numbers.
- The seed script, pipeline and `data/` are not modified.
- Commit after each task or logical group, on the feature branch.
