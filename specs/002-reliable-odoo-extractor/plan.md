# Implementation Plan: Reliable Odoo extractor — retries, logging and unit tests

**Branch**: `nsandrin-clean` (spec directory `002-reliable-odoo-extractor`; no new branch, per the spec header and coordinator instruction) | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Make the nightly Odoo extract safe to run unattended. Four changes:

1. **Watermarks move only after delivery.** The state file is updated one model at a time, right after that model's file is uploaded, through an atomic temp-file-and-replace write. It is never written without `--volume`.
2. **Retries in the client.** `OdooClient.call` retries read methods on timeouts, connection errors, 429 and 5xx, with exponential backoff and jitter and honouring `Retry-After`. It fails at once on 401/403, on other 4xx and on unreadable bodies, and never retries writes.
3. **Structured logs.** The extractor writes JSON lines to standard error through stdlib `logging`: `run_start`, `model_result`, `odoo_retry`, `state_unreadable` and `run_summary`. The API key is masked at the source and again in the formatter.
4. **Offline tests.** New `tests/odoo/` tests use `responses` for Odoo and a fake volume uploader. They cover the extractor code to at least 80%, and the CI `test` job enforces that threshold.

The design decisions are in [research.md](./research.md) R1–R15.

## Technical Context

**Language/Version**: Python 3.11 (CI `setup-python` and ruff `target-version`); local development machine has 3.14.

**Primary Dependencies**: Runtime is unchanged: `requests>=2.31` and optional `databricks-sdk>=0.40` for `--volume` (`odoo/requirements.txt`). Standard library only for retries, logging and atomic writes (`logging`, `json`, `random`, `time`, `email.utils`, `os`, `tempfile`). Test-only: `requests==2.34.2`, `responses==0.26.3`, `pytest-cov==7.1.0`, `coverage==7.18.0` (added to `requirements-test.txt`), alongside the existing `pytest==9.2.0`.

**Storage**: Local files. Watermark state JSON (`odoo/extract_state.json`, format unchanged) and JSON Lines extract files, uploaded to a Unity Catalog volume through the Databricks Files API.

**Testing**: pytest with `responses` (simulated JSON-2 API) and a fake uploader (simulated volume). Coverage via `pytest-cov`, limited to `odoo/odoo_client.py` and `odoo/odoo_extract.py`, with `fail_under = 80`.

**Target Platform**: Command-line script on a developer laptop or a scheduled job (README "Schedule the extract" suggests a Lakeflow Job task). Linux CI runner (`ubuntu-latest`).

**Project Type**: CLI script plus a small client library inside an existing data/analytics repository.

**Performance Goals**:
- A rejected key fails after one request, in under 5 s (SC-004).
- The extractor tests add under 10 s to the test check (SC-007). No real sleeps; `sleep` is injected.

**Constraints**:
- No new runtime dependencies (FR-021).
- CLI options, file layout, record format and model list unchanged (FR-022).
- The API key is never logged or raised (FR-017).
- Tests run offline, without credentials and without reading `odoo/.env` (FR-019).
- No live Odoo or Databricks calls during planning or validation.
- No branch creation, no commits, no changes to `specs/001-ci-pipeline` (task constraints).

**Scale/Scope**:
- 8 Odoo models of about 1k records each (700 opportunities, 150 companies), pages of 500.
- Worst-case retry wait per request is about 15 s with the defaults.
- Changes about 2 source files, 3 configuration files, 1 workflow line and 1 example env file, and adds 5 test files.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

**Status: no gates to evaluate.** `.specify/memory/constitution.md` is still the unfilled Spec Kit template: every principle, section and governance rule is a `[PLACEHOLDER]` token, and it has no version or ratification date. It is not approved project policy, so this plan does not derive gates from it and does not invent any. The spec records the same thing (Assumptions, "Constitution").

The gates this plan does hold itself to come from the spec and from repository conventions already in force. They are not constitutional principles:

| Check | Source | Pre-design | Post-design |
|---|---|---|---|
| No new runtime dependency in `odoo/requirements.txt` | FR-021 | Pass | Pass: retries, logging and atomic write use only the standard library (R1, R6, R8) |
| Observable CLI and file contract unchanged | FR-022 | Pass | Pass: [contracts/cli.md](./contracts/cli.md) adds no option; state and file formats unchanged ([data-model.md](./data-model.md)) |
| Tests offline and fast, wired into the existing `test` job | FR-019, FR-020, SC-007 | Pass | Pass: `responses` + fake uploader + injected sleep; one flag added to the existing job (R11, R12, R14) |
| Existing lint rules (`ruff check .`, `select = E4, E7, E9, F`) still pass, no new per-file ignores | `pyproject.toml` comment on per-file ignores | Pass | Pass: no ignore needed by the design |
| Required CI check names unchanged | `.github/workflows/ci.yml` comment, CONTRIBUTING.md | Pass | Pass: job `test` keeps its name |

No violations, so Complexity Tracking is empty. Once a real constitution is ratified (`/speckit-constitution`), this check should be re-run against it.

## Project Structure

### Documentation (this feature)

```text
specs/002-reliable-odoo-extractor/
├── spec.md              # Feature specification (input)
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R15
├── data-model.md        # Phase 1: state, extract file, model result, retry policy, errors
├── quickstart.md        # Phase 1: offline validation guide and scenario → test map
├── contracts/
│   ├── cli.md           # command, exit codes, environment variables, CI test check
│   ├── log-events.md    # JSON-lines log schema and events
│   └── odoo-client.md   # OdooClient API, exceptions, secret handling
├── checklists/
│   └── requirements.md  # (from /speckit-specify)
├── reviews/
│   └── specify-review.md
└── tasks.md             # Phase 2 output (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
odoo/
├── odoo_client.py        # CHANGED: retry loop, error classes, config validation, redact/register_secret,
│                         #          ENV_FILE constant, injectable sleep/rng, odoo_retry log events
├── odoo_extract.py       # CHANGED: main(argv) -> int, per-model extract→write→upload→save,
│                         #          atomic state save, state validation, JsonLinesFormatter,
│                         #          make_uploader seam, model_result/run_summary events, usage text
├── seed_odoo_crm.py      # UNCHANGED (inherits fail-fast and redaction; create() is not retried)
├── requirements.txt      # UNCHANGED
└── .env.example          # CHANGED: commented ODOO_RETRY_* / ODOO_TIMEOUT_SECONDS with defaults

tests/
├── conftest.py           # UNCHANGED
└── odoo/                 # NEW (no __init__.py)
    ├── conftest.py       # autouse isolation: env vars, ENV_FILE, responses, recording sleep, seeded rng;
    │                     # helpers to register JSON-2 endpoints and a fake uploader
    ├── test_normalize.py # many2one / many2many / one2many / false flattening
    ├── test_odoo_client.py   # classification, backoff, Retry-After, fail-fast, writes, config
    ├── test_odoo_extract.py  # pagination, incremental/full, watermark rules, upload failures, logs, exit codes
    └── test_secrets.py   # key absent from logs and exceptions in all scenarios

pyproject.toml            # CHANGED: pythonpath += "odoo"; [tool.coverage.run] include; [tool.coverage.report] fail_under=80
requirements-test.txt     # CHANGED: + requests, responses, pytest-cov, coverage (pinned)
.github/workflows/ci.yml  # CHANGED: test step command gains --cov
README.md                 # CHANGED (small): Odoo section notes JSON-lines logs on stderr and the watermark rule
```

**Structure Decision**: Keep the existing flat layout. `odoo/` holds standalone scripts that import each other as siblings, and tests reach them by adding `odoo` to pytest's `pythonpath` (R13). Retry, logging and redaction logic live in the two files the F2 entry names, so no new runtime module is introduced. The JSON formatter lives in `odoo_extract.py`, the only place that configures logging (R6).

## Implementation outline (for `/speckit-tasks`)

The ordering keeps every step testable:

1. **Test scaffolding**: pins in `requirements-test.txt`, `pythonpath` and coverage configuration in `pyproject.toml`, and `tests/odoo/conftest.py` with isolation fixtures. Make `ENV_FILE` a module constant in the client.
2. **Characterisation tests** for today's behaviour that must not change: `normalize`, pagination, incremental domain, file layout and `_extracted_at` (FR-022). These pass before any change.
3. **Client**:
   - error classes, `redact`/`register_secret` and config resolution and validation;
   - the classification and retry loop with injected `sleep`/`rng`, and `Retry-After`;
   - `odoo_retry` logging.
   - Tests: `test_odoo_client.py` and the client half of `test_secrets.py`.
4. **Extractor**:
   - `main(argv) -> int`, state load and validation, `make_uploader`;
   - the per-model loop with atomic save, `JsonLinesFormatter` and `configure_logging`;
   - `model_result` and `run_summary`, exit codes, usage text.
   - Tests: `test_odoo_extract.py` and the extractor half of `test_secrets.py`.
5. **Wiring and docs**: `--cov` in `.github/workflows/ci.yml`, `odoo/.env.example`, README Odoo section. Run `ruff check .` and `python -m pytest -q --durations=5 --cov` (coverage ≥ 80%, extractor tests < 10 s).

Requirement → design trace:

| Requirements | Where |
|---|---|
| FR-001–FR-006 | research R8, R9, R10; data-model §1; contracts/cli.md exit status |
| FR-007–FR-012 | research R1–R5; data-model §5, §6; contracts/odoo-client.md |
| FR-013–FR-016 | research R6, R10; contracts/log-events.md |
| FR-017 | research R7; contracts/odoo-client.md "Secret handling"; log-events.md line format |
| FR-018–FR-021 | research R11–R15; contracts/cli.md "Test check"; quickstart.md scenario map |
| FR-022–FR-023 | contracts/cli.md "Command"; data-model §2 |

## Decisions on open points from the specify review

The specify review (reviews/specify-review.md) raised five warnings. They were resolved as follows; the coordinator may override any of them:

- **Coverage scope**: the threshold is measured over `odoo/odoo_client.py` and `odoo/odoo_extract.py`. The seed-script exclusion is recorded in a comment next to `[tool.coverage.run] include` in `pyproject.toml` (R14).
- **Branch**: the work stays on `nsandrin-clean` with no new branch, as instructed for this run. The difference from docs/plan.md's "one branch per feature" is left for the coordinator.
- **Stop on first failure** and **writes not retried**: adopted as the spec's assumptions state (R9, R3).
- **Retry defaults and override mechanism**: 5 attempts, 1 s base, 30 s cap, equal jitter, set through `ODOO_RETRY_*` environment variables (R4). SC-004 holds because 401 is never retried. SC-007 holds because `sleep` is injected.

## Follow-ups (outside this plan's write scope)

- `specs/001-ci-pipeline/contracts/ci-checks.md` documents the `test` command as `python -m pytest -q --durations=5`. After F2 it becomes `... --cov`, and the coverage tables appear in the job log. This plan does not edit `specs/001-ci-pipeline` (task constraint), so the coordinator should decide whether F1's contract gets a note.
- Python 3.11 compatibility of the newly pinned test packages has not been checked here. The local interpreter is 3.14 and the CI run at implement time confirms it.

## Complexity Tracking

No constitution violations to justify (no ratified constitution; see Constitution Check).
