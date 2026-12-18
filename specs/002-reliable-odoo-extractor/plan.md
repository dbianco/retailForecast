# Implementation Plan: Reliable Odoo Extractor

**Branch**: `002-reliable-odoo-extractor` (spec names `feature/F2-odoo-extractor-reliability`) | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

## Summary

Make the scheduled Odoo extract safe to run unattended. The client retries temporary failures with exponential backoff and fails fast on credential errors. The extract delivers each model's file first and only then advances that model's watermark, which is saved atomically after every model. All events go out as one JSON log line each, with the API key redacted. A network-free pytest suite with a fake HTTP session and a fake uploader covers the extractor at 80% or more.

## Technical Context

**Language/Version**: Python 3.9+ locally (ruff target py39), 3.11 in CI

**Primary Dependencies**: `requests` (existing), stdlib `logging`, `json`, `os`; `databricks-sdk` only for upload (existing, lazily imported)

**Storage**: JSONL files, plus a local JSON watermark file (`odoo/extract_state.json`)

**Testing**: pytest, plus `pytest-cov` (new test dependency) with `--cov-fail-under=80`

**Target Platform**: A developer or scheduler machine outside Databricks, run as a CLI script

**Project Type**: CLI scripts (`odoo/odoo_client.py`, `odoo/odoo_extract.py`)

**Performance Goals**: N/A. A nightly run reads a few thousand records, with a page size of 500.

**Constraints**: Tests run without network access. The API key must never be logged. The CLI stays backward compatible (`--out`, `--volume`, `--state`, `--full`). Keep `odoo/` scripts importable side by side, as they are today.

**Scale/Scope**: 8 CRM models, small volumes. Only the client, the extract script and their tests change; the seed script, pipeline and Databricks side do not.

No NEEDS CLARIFICATION remain; the open items in the spec (retry defaults, log sink) are resolved in [research.md](./research.md).

## Constitution Check

`.specify/memory/constitution.md` is still the unfilled template, so there are no ratified principles to gate on. The repo rules in `CLAUDE.md` serve as the gate instead:

- Source, comments, logs and test names in English. Pass.
- Keep Python 3.9 compatibility (`from __future__ import annotations`, no `match`). Pass.
- CI checks (ruff, pytest) must stay green, and CI job names must not change. Pass.
- Do not touch the seed script, pipeline or `data/`. Pass.

Re-checked after Phase 1 design: no violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/002-reliable-odoo-extractor/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    ├── cli.md
    └── log-events.md
```

`tasks.md` comes from `/speckit-tasks`.

### Source Code (repository root)

```text
odoo/
├── odoo_client.py       # retry policy, typed errors, key redaction
├── odoo_extract.py      # run(), per-model deliver-then-commit, atomic state, JSON logging
├── jsonlog.py           # new: JSON formatter and secret-redacting filter
└── seed_odoo_crm.py     # unchanged; excluded from coverage
tests/
└── odoo/
    ├── conftest.py              # FakeSession, FakeUploader, fake clock
    ├── test_cli_options.py      # --max-attempts, --max-wait parsing, validation, policy wiring
    ├── test_client_retry.py
    ├── test_jsonlog.py          # JsonFormatter and RedactingFilter unit tests
    ├── test_logging_and_secrets.py
    ├── test_normalize_and_paging.py
    ├── test_run_failures.py     # run()-level auth, transient, upload failures (T016, T035)
    └── test_watermark.py
pyproject.toml           # pythonpath adds "odoo"; coverage config (source=odoo, omit seed)
requirements-test.txt    # + requests, pytest-cov
.github/workflows/ci.yml # test step runs pytest with --cov (job name unchanged)
```

**Structure Decision**: Single project, flat scripts as today. The only new module is `jsonlog.py`, small enough to unit test alone. Tests go in `tests/odoo/`, and `odoo/` is added to the pytest `pythonpath`.

## Design Decisions

1. **Retry** lives in `OdooClient.call`, controlled by a `retry: bool = True` parameter. `OdooClient.create` (`odoo_client.py:62`) calls `call(..., retry=False)` so the seed script's writes are never retried; this keeps the seed script unchanged and preserves idempotency boundaries (research R2). The `RetryPolicy` defaults are 5 attempts, a 1 s base, doubling, capped at 30 s, with small jitter. `sleep` is injectable so tests do not wait. A `Retry-After` header is honoured and capped at the maximum wait.
2. **Error taxonomy**: `OdooAuthError` (401/403, never retried), `OdooRequestError` (other 4xx, never retried), `OdooTransientError` (timeout, connection error, 429, 5xx, retried), and `OdooRetriesExhausted` (cause and attempt count, raised once the limit is hit). All carry a redacted message.
3. **Deliver then commit**: for each model, extract, write the file, upload it, and only then set `state[model]`. The state is written atomically (temp file in the same folder, then `os.replace`) after every committed model. With no `--volume`, nothing commits (FR-007).
4. **Failure isolation**: a transient or request failure on one model is logged and recorded, and the loop continues with the remaining models. An auth error aborts the run at once. Any failure makes the process exit 1 (FR-008).
5. **Corrupt or missing state** is treated as a first run, with a warning event (FR edge case).
6. **Logging**: stdlib logging with a JSON formatter on stderr. `jsonlog` also redacts the API key from message, args and exception text. The client never puts headers into error text.
7. **Tests** inject a fake `requests.Session` and a fake uploader into `run()`, so there is no network and no patching of the Databricks SDK.

## Complexity Tracking

No constitution violations to justify.
