# Implement review — claude — 2026-12-21

verdict: PASS

## Summary
Reviewed the uncommitted working tree of `feature/F9-F10-planner-app-and-health-writeback` against `HEAD` (9 modified and 19 new files outside `specs/009-forecast-review-app/`): no blocking defect found in the partial build, with 537 tests passing and 10 dashboard tests skipped on a local Postgres 18 (CI uses 17), `ruff` and `sqlfluff` clean, and nothing checked in a Databricks workspace.

## Findings
- category: correctness
  severity: warn
  detail: Lakehouse failures are swallowed without a log line. `apps/forecast_review/lakehouse.py:49` maps every exception to `NotSignedIn` or `Unavailable`, and `app.py:62` and `app.py:141` catch `ReviewError` and show only the message. A permission error, a missing column or a wrong warehouse id therefore appears as "The lakehouse is unavailable or waking up" and leaves nothing to diagnose it with, which matters for the unrun gates G1 and G2. The change store does log the error type (`change_store.py:42`).
- category: correctness
  severity: warn
  detail: A failed start leaks a connection pool. `apps/forecast_review/app.py:34-38` builds `lakebase_pool()` (opened at once, `change_store.py:107`) and then calls `ensure_schema()`. If that raises (database waking up, missing privilege), `st.cache_resource` caches nothing and the pool is never closed, so each later interaction opens another pool with its own worker threads and token requests.
- category: correctness
  severity: warn
  detail: Each warehouse read opens a new connection (`apps/forecast_review/lakehouse.py:42-44`). By inspection a cold page load opens 4 and a warm one 2; a save opens about 11, because `app.py:56` resolves the user, `review_service.py:248` resolves it again and the week check runs twice (`review_service.py:256` and `:232`). This puts SC-001 (under 2 seconds) at risk. Not measured.
- category: correctness
  severity: warn
  detail: `apps/forecast_review/change_store.py:43` says "Nothing was saved" for every `psycopg.Error`. The same context serves reads (`records`, `find_request`), and a connection lost while the commit is being acknowledged can leave the record stored, so the message can be false.
- category: test-coverage
  severity: warn
  detail: T022 and T028 screen behaviour is only partly tested, and `app.py` is left out of coverage. `tests/forecast_review/test_app_screen.py` has no case for the no-stores message (`app.py:130`), the no-reviewable-week message (`app.py:136`), the unavailable message (`app.py:143`) or the warning that shows both model values after a new run (`app.py:92`).

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS

Notes on scope: T023, T039 and T043 are open by coordinator decision. T002-T009 and T044 are ticked but marked NOT RUN by the same decision (`gates.md`), so the first checklist line does not count them as done in a workspace.
