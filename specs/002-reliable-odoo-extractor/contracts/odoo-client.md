# Contract — `odoo/odoo_client.py` public interface

Phase 1 output for [plan.md](../plan.md). Used by `odoo_extract.py`, `seed_odoo_crm.py` and later features (F3, F10). Existing signatures keep working; additions are keyword-only with defaults.

## `OdooClient`

```python
OdooClient(
    url: str | None = None,
    db: str | None = None,
    api_key: str | None = None,
    timeout: float | None = None,          # was: int = 120; None → ODOO_TIMEOUT_SECONDS or 120
    *,
    retry_attempts: int | None = None,      # None → ODOO_RETRY_ATTEMPTS or 5
    retry_base_seconds: float | None = None,
    retry_max_seconds: float | None = None,
    sleep: Callable[[float], None] = time.sleep,   # injectable for tests
    rng: random.Random | None = None,              # jitter source, injectable for tests
)
```

- Loads `odoo/.env` (path in module constant `ENV_FILE`) with `setdefault`, as today.
- Missing key → `SystemExit("Set ODOO_API_KEY (environment variable or odoo/.env)")` (unchanged).
- Invalid retry or timeout value → `OdooConfigError` naming the variable and the valid range, before any request.
- Registers the key with `register_secret()` so log formatters can mask it.
- `retry_policy` attribute exposes the effective values (used in the `run_start` log event).
- Session headers unchanged (`Authorization: bearer …`, `X-Odoo-Database`, `Content-Type`, `User-Agent`).

### `call(model, method, *, retry: bool | None = None, **kwargs)`

- `POST {url}/json/2/{model}/{method}` with `kwargs` as the JSON body (unchanged).
- `retry=None` → retried when `method` is in `READ_METHODS` (`search_read`, `read`, `search`, `search_count`, `fields_get`); `retry=False` → never retried. Write methods are never retried (FR-012).
- `retry=True` → accepted only for a method in `READ_METHODS`, where it means the same as `None`. On any other method `call()` raises `ValueError("retry=True is only allowed for read methods [...]; <method> is not retried (FR-012)")` before any request is sent, so there is no way to opt a write into retries.
- Classification, backoff and `Retry-After` handling: [data-model.md §5](../data-model.md#5-retry-policy) and [research.md R2–R5](../research.md).
- Each retry logs `odoo_retry` on logger `odoo.client` ([log-events.md](./log-events.md)) and calls `sleep(wait)`.
- Returns the decoded JSON body on 2xx.

### Convenience wrappers (unchanged signatures)

`search_read(model, domain=None, fields=None, **kw)`, `create(model, vals_list)`, `fields_get(model)`.

## Exceptions

All derive from `OdooError(RuntimeError)` and carry `model`, `method`, `status` (int or None) and `reason` attributes.

| Class | Raised when | Message shape |
|---|---|---|
| `OdooAuthError` | 401 / 403 | `crm.lead.search_read failed (401): the API key was rejected or lacks access to crm.lead` |
| `OdooRequestError` | other 4xx; 2xx with non-JSON body; permanent transport error; temporary failure on a non-retried call | `crm.lead.search_read failed (404): <Odoo message, redacted, ≤500 chars>` |
| `OdooRetryExhausted` | temporary failure on every attempt | `crm.lead.search_read failed after 5 attempts; last error: http_503` |
| `OdooConfigError` | invalid setting | `ODOO_RETRY_ATTEMPTS must be an integer >= 1, got 'abc'` |

Exceptions built from a `requests` exception are raised `from None`.

## Secret handling

| Function | Contract |
|---|---|
| `register_secret(value: str) -> None` | adds a non-empty value to a module-level set |
| `redact(text: str) -> str` | replaces every registered secret and every `bearer <token>` (case-insensitive) with `***` |

Every exception message and every `extra` field logged by the client passes through `redact`. The extractor's JSON formatter applies `redact` recursively to string values before JSON encoding as a second layer. The key must not appear in: any log line, `str(exc)`, `repr(exc)`, or the args of any raised exception (FR-017, tested in `tests/odoo/test_secrets.py`).
