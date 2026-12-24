"""Minimal client for the Odoo JSON-2 external API (Odoo 19 and later, Community or Enterprise).

    POST {url}/json/2/{model}/{method}
    Authorization: bearer {api_key}
    X-Odoo-Database: {db}
    body: the method's named arguments as JSON ("ids" and "context" are special)

Configuration comes from environment variables (or a .env file next to this script):
    ODOO_URL      e.g. http://localhost:8069
    ODOO_DB       e.g. retail_crm
    ODOO_API_KEY  created in Odoo: avatar > My Preferences > Account Security > New API Key

Retry policy (optional settings, same sources; constructor arguments take precedence):
    ODOO_RETRY_ATTEMPTS      attempts in total, including the first   (default 5, integer >= 1)
    ODOO_RETRY_BASE_SECONDS  base of the exponential backoff          (default 1, >= 0)
    ODOO_RETRY_MAX_SECONDS   cap on a single wait                     (default 30, >= base)
    ODOO_TIMEOUT_SECONDS     per-request timeout                      (default 120, > 0)

Only read methods (READ_METHODS: search_read, read, search, search_count, fields_get) are retried,
on timeouts, connection errors, HTTP 429 and 5xx. The wait after failed attempt n is
min(max, base * 2**(n-1)) * uniform(0.5, 1.0); a 429 Retry-After hint (seconds or HTTP date) is
honoured up to the cap. Each retry logs an "odoo_retry" event on logger "odoo.client". Writes such as
create are never retried (a timed-out write may have been applied): call(..., retry=False) also
disables retries for a read, and retry=True on a write raises ValueError.

Errors (all subclasses of OdooError, itself a RuntimeError, with model, method, status and reason):
    OdooAuthError        401/403: the API key was rejected or lacks access (never retried)
    OdooRequestError     other 4xx, non-JSON 2xx, permanent transport errors, temporary failure of a non-retried call
    OdooRetryExhausted   a read failed temporarily on every attempt
    OdooConfigError      an invalid retry or timeout setting (raised before any request)
A missing API key still raises SystemExit("Set ODOO_API_KEY ..."). The key is registered with
register_secret() and masked as *** by redact() in every error message and log field.
"""
from __future__ import annotations

import logging
import math
import os
import random
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Callable

import requests

ENV_FILE = Path(__file__).with_name(".env")

# Methods that only read data and are therefore safe to send again (research R3).
READ_METHODS = frozenset({"search_read", "read", "search", "search_count", "fields_get"})

DEFAULT_ATTEMPTS = 5
DEFAULT_BASE_SECONDS = 1.0
DEFAULT_MAX_SECONDS = 30.0
DEFAULT_TIMEOUT_SECONDS = 120.0

log = logging.getLogger("odoo.client")

_SECRETS: set[str] = set()
# Stops at quotes, backslashes and separators so masking a serialised JSON line keeps it valid JSON.
_BEARER = re.compile(r"(?i)\bbearer\s+[^\s\"'\\,;]+")


def register_secret(value: str | None) -> None:
    """Remember a secret so that redact() masks it everywhere."""
    if value:
        _SECRETS.add(value)


def redact(text) -> str:
    """Replace every registered secret and any 'bearer <token>' with ***."""
    text = str(text)
    for secret in sorted(_SECRETS, key=len, reverse=True):
        text = text.replace(secret, "***")
    return _BEARER.sub("***", text)


class OdooError(RuntimeError):
    """Base class of every client error. Subclasses RuntimeError for existing callers."""

    def __init__(self, message: str, *, model: str | None = None, method: str | None = None,
                 status: int | None = None, reason: str | None = None):
        super().__init__(redact(message))
        self.model = model
        self.method = method
        self.status = status
        self.reason = redact(reason) if reason is not None else None


class OdooAuthError(OdooError):
    """401 / 403: the API key was rejected or lacks access. Never retried."""


class OdooRequestError(OdooError):
    """Permanent failure (other 4xx, non-JSON 2xx, transport error), or a temporary failure on a call that is not retried."""


class OdooRetryExhausted(OdooError):
    """A read call failed temporarily on every attempt."""


class OdooConfigError(OdooError):
    """An invalid retry or timeout setting."""


def _load_dotenv() -> None:
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def _odoo_message(resp: requests.Response) -> str:
    """Odoo's error 'message' (never 'debug'), redacted and truncated to 500 characters."""
    try:
        body = resp.json()
        detail = body.get("message") if isinstance(body, dict) else None
    except ValueError:
        detail = None
    if not isinstance(detail, str) or not detail.strip():
        return "No error message provided"
    return redact(detail)[:500]


def _parse_retry_after(value) -> float | None:
    """Seconds to wait from a Retry-After header: non-negative seconds or an HTTP date (research R5).

    Returns None for a missing, malformed, negative or past value.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except ValueError:
        try:
            when = parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        seconds = (when - datetime.now(timezone.utc)).total_seconds()
        return seconds if seconds > 0 else None
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return seconds


def _setting(arg, arg_name: str, env_name: str, default, kind: type, ok: Callable[[float], bool], rule: str):
    """Resolve one retry/timeout setting: constructor argument, then environment, then default."""
    if arg is not None:
        raw, name = arg, f"{arg_name} ({env_name})"
    else:
        raw, name = os.environ.get(env_name), env_name
        if raw is None or str(raw).strip() == "":
            raw = default
    try:
        if isinstance(raw, bool):
            raise ValueError
        if kind is int:
            if isinstance(raw, float) and not raw.is_integer():
                raise ValueError
            value = int(raw) if not isinstance(raw, str) else int(raw.strip())
        else:
            value = float(raw)
        if not math.isfinite(value) or not ok(value):
            raise ValueError
    except (TypeError, ValueError):
        raise OdooConfigError(f"{name} must be {rule}, got {raw!r}", reason="invalid_config") from None
    return value


def _classify_exception(exc: requests.RequestException) -> tuple[str, bool]:
    """(reason, temporary) for a requests exception (research R2)."""
    if isinstance(exc, requests.Timeout):
        return "timeout", True
    if isinstance(exc, requests.exceptions.SSLError):
        return "ssl_error", False
    if isinstance(exc, (requests.ConnectionError, requests.exceptions.ChunkedEncodingError)):
        return "connection_error", True
    if isinstance(exc, (requests.exceptions.InvalidURL, requests.exceptions.MissingSchema,
                        requests.exceptions.InvalidSchema)):
        return "invalid_url", False
    return "request_error", False


class OdooClient:
    def __init__(self, url: str | None = None, db: str | None = None, api_key: str | None = None,
                 timeout: float | None = None, *, retry_attempts: int | None = None,
                 retry_base_seconds: float | None = None, retry_max_seconds: float | None = None,
                 sleep: Callable[[float], None] = time.sleep, rng: random.Random | None = None):
        _load_dotenv()
        self.url = (url or os.environ.get("ODOO_URL", "http://localhost:8069")).rstrip("/")
        self.db = db or os.environ.get("ODOO_DB", "retail_crm")
        key = api_key or os.environ.get("ODOO_API_KEY")
        if not key:
            raise SystemExit("Set ODOO_API_KEY (environment variable or odoo/.env)")
        register_secret(key)
        attempts = _setting(retry_attempts, "retry_attempts", "ODOO_RETRY_ATTEMPTS", DEFAULT_ATTEMPTS, int,
                            lambda v: v >= 1, "an integer >= 1")
        base = _setting(retry_base_seconds, "retry_base_seconds", "ODOO_RETRY_BASE_SECONDS", DEFAULT_BASE_SECONDS, float,
                        lambda v: v >= 0, "a number >= 0")
        cap = _setting(retry_max_seconds, "retry_max_seconds", "ODOO_RETRY_MAX_SECONDS", DEFAULT_MAX_SECONDS, float,
                       lambda v: v >= base, f"a number >= {base:g} (ODOO_RETRY_BASE_SECONDS)")
        self.timeout = _setting(timeout, "timeout", "ODOO_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS, float,
                                lambda v: v > 0, "a number > 0")
        self.retry_policy = {"attempts": attempts, "base_seconds": base, "max_seconds": cap,
                             "timeout_seconds": self.timeout}
        self._sleep = sleep
        self._rng = rng or random.Random()
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"bearer {key}",
            "X-Odoo-Database": self.db,
            "Content-Type": "application/json",
            "User-Agent": "retail-demo/1.0",
        })

    def _backoff(self, attempt: int) -> float:
        p = self.retry_policy
        return min(p["max_seconds"], p["base_seconds"] * 2 ** (attempt - 1)) * self._rng.uniform(0.5, 1.0)

    def call(self, model: str, method: str, *, retry: bool | None = None, **kwargs):
        """POST {url}/json/2/{model}/{method}; read methods are retried on temporary failures.

        retry=None: retried when method is in READ_METHODS. retry=False: never retried.
        retry=True: only allowed for read methods (same as None); ValueError otherwise (FR-012).
        """
        if retry is True and method not in READ_METHODS:
            raise ValueError(f"retry=True is only allowed for read methods {sorted(READ_METHODS)}; "
                             f"{method} is not retried (FR-012)")
        retryable = method in READ_METHODS and retry is not False
        attempts = self.retry_policy["attempts"] if retryable else 1
        where = f"{model}.{method}"
        url = f"{self.url}/json/2/{model}/{method}"

        attempt = 0
        while True:
            attempt += 1
            hint = None
            try:
                resp = self.session.post(url, json=kwargs, timeout=self.timeout)
            except requests.RequestException as exc:
                reason, temporary = _classify_exception(exc)
                status = None
                if not temporary:
                    raise OdooRequestError(f"{where} failed ({reason}): {redact(exc)[:500]}",
                                           model=model, method=method, reason=reason) from None
            else:
                status = resp.status_code
                if status in (401, 403):
                    raise OdooAuthError(
                        f"{where} failed ({status}): the API key was rejected or lacks access to {model}",
                        model=model, method=method, status=status, reason=f"http_{status}")
                if status == 429 or 500 <= status <= 599:
                    reason = f"http_{status}"
                    if status == 429:
                        hint = _parse_retry_after(resp.headers.get("Retry-After"))
                elif status >= 400:
                    raise OdooRequestError(f"{where} failed ({status}): {_odoo_message(resp)}",
                                           model=model, method=method, status=status, reason=f"http_{status}")
                else:
                    try:
                        return resp.json()
                    except ValueError:
                        raise OdooRequestError(f"{where} failed ({status}): response body is not JSON (non-JSON)",
                                               model=model, method=method, status=status,
                                               reason="non_json_response") from None

            # Temporary failure.
            label = f"{status}" if status is not None else reason
            if not retryable:
                raise OdooRequestError(f"{where} failed ({label}): {reason}; {method} is not retried",
                                       model=model, method=method, status=status, reason=reason)
            if attempt == attempts:
                raise OdooRetryExhausted(f"{where} failed after {attempts} attempts; last error: {reason}",
                                         model=model, method=method, status=status, reason=reason)
            wait = self._backoff(attempt)
            if hint is not None:
                wait = min(self.retry_policy["max_seconds"], max(hint, wait))
            log.warning("odoo_retry", extra={"fields": {
                "model": redact(model), "operation": redact(method), "attempt": attempt,
                "max_attempts": attempts, "reason": redact(reason), "wait_s": round(wait, 3),
                "retry_after_s": round(hint, 3) if hint is not None else None,
            }})
            self._sleep(wait)

    # Convenience wrappers
    def search_read(self, model: str, domain=None, fields=None, **kw):
        return self.call(model, "search_read", domain=domain or [], fields=fields or [], **kw)

    def create(self, model: str, vals_list: list[dict]) -> list[int]:
        return self.call(model, "create", vals_list=vals_list)

    def fields_get(self, model: str) -> dict:
        return self.call(model, "fields_get", attributes=["type", "store", "relation"])
