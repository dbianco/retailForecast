# Contract: review service and screen

`apps/forecast_review/review_service.py`. Every function takes the caller's identity and allowed stores as resolved from the user's token in that call; none accepts a user name from the screen.

| Function | Input | Result |
| --- | --- | --- |
| `list_stores(user)` | user context | stores visible to the user (may be empty) |
| `list_weeks(user, store_id)` | store | reviewable weeks, earliest first (may be empty) |
| `get_lines(user, store_id, week_start)` | store, week | one line per category (see data model) and its history |
| `adjust(user, request)` | request_id, store_id, category, week_start, new_value, reason, shown_version, shown_run_id | new record |
| `approve(user, request)` | request_id, store_id, category, week_start, shown_version, shown_run_id | new record |

## Order of checks on a write

1. Token present and user resolved, else `NotSignedIn`.
2. Store is in the user's stores, else `NotAllowed` (same answer for unknown stores).
3. `request_id` already stored by this user: return that record. It comes before the week check, so a retry after a new forecast run returns the saved record instead of `InvalidInput`.
4. Week is reviewable and category exists for it, else `InvalidInput`.
5. `adjust` only: value is a whole number 0 to 100,000 and reason is 1 to 500 characters, else `InvalidInput`.
6. Line not approved, else `AlreadyApproved`.
7. `shown_version` and `shown_run_id` equal the current ones, else `LineChanged`.
8. Insert. On a unique or trigger violation, a record with this `request_id` stored by this user is returned (two concurrent submits of one request are not a conflict); otherwise it maps to `LineChanged` or `AlreadyApproved`.

A database error maps to `Unavailable`; nothing is reported as saved unless the transaction committed. All SQL uses bound parameters, on the warehouse and on Postgres.

## Screen

- Store and week pickers; one row per category: model value, low–high (labelled "approximate, wider than a weekly interval"), B2B units, current value, status, history.
- Warnings: new value outside low–high (allowed); model value differs from the one at the last adjustment (both shown).
- Messages: no stores; no reviewable week; data store waking up or unavailable; reload needed.
- Editing controls are absent for approved lines.
