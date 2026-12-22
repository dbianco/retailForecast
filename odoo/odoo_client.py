"""Minimal client for the Odoo JSON-2 external API (Odoo 19 and later, Community or Enterprise).

    POST {url}/json/2/{model}/{method}
    Authorization: bearer {api_key}
    X-Odoo-Database: {db}
    body: the method's named arguments as JSON ("ids" and "context" are special)

Configuration comes from environment variables (or a .env file next to this script):
    ODOO_URL      e.g. http://localhost:8069
    ODOO_DB       e.g. retail_crm
    ODOO_API_KEY  created in Odoo: avatar > My Preferences > Account Security > New API Key
"""
from __future__ import annotations

import logging
import os
import random
import sys
import time
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import requests

from jsonlog import emit

logger = logging.getLogger("odoo.client")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class OdooError(Exception):
    """Base class. Messages never contain the API key."""


class OdooAuthError(OdooError):
    """The server rejected the credentials (401) or refused the action (403). Never retried."""

    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.status = status


class OdooRequestError(OdooError):
    """Any other 4xx. Never retried."""

    def __init__(self, message: str, status: Optional[int] = None, detail: str = ""):
        super().__init__(message)
        self.status = status
        self.detail = detail


class OdooTransientError(OdooError):
    """Internal signal for a retryable failure (timeout, connection error, 429, 5xx)."""

    def __init__(self, reason: str, retry_after: Optional[float] = None):
        super().__init__(reason)
        self.reason = reason
        self.retry_after = retry_after


class OdooRetriesExhausted(OdooError):
    def __init__(self, message: str, attempts: int, reason: str):
        super().__init__(message)
        self.attempts = attempts
        self.reason = reason


@dataclass
class RetryPolicy:
    max_attempts: int = 5
    base_delay: float = 1.0
    factor: float = 2.0
    max_delay: float = 30.0
    jitter: float = 0.1

    def wait_for(self, attempt: int, retry_after: Optional[float] = None) -> float:
        """Seconds to wait after failed attempt number ``attempt`` (1-based)."""
        if retry_after is not None:
            return min(self.max_delay, retry_after)
        wait = self.base_delay * self.factor ** (attempt - 1)
        if self.jitter:
            wait += random.uniform(0, self.jitter * wait)
        return min(self.max_delay, wait)


def _parse_retry_after(value: Optional[str]) -> Optional[float]:
    """Numeric seconds only; an HTTP-date (or anything else) falls back to backoff."""
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    return seconds if seconds >= 0 else None


def _parse_dotenv_line(line: str):
    """KEY=VALUE -> (key, value); accepts `export KEY=...` and single or double quotes around the value."""
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    key, value = line.split("=", 1)
    key = key.strip()
    if key.startswith("export "):
        key = key[len("export "):].strip()
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return (key, value) if key else None


def _load_dotenv() -> None:
    env = Path(__file__).with_name(".env")
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            parsed = _parse_dotenv_line(line)
            if parsed:
                os.environ.setdefault(*parsed)


class OdooClient:
    def __init__(self, url: Optional[str] = None, db: Optional[str] = None, api_key: Optional[str] = None, timeout: int = 120,
                 session=None, policy: Optional[RetryPolicy] = None, sleep=time.sleep):
        _load_dotenv()
        self.url = (url or os.environ.get("ODOO_URL", "http://localhost:8069")).rstrip("/")
        self.db = db or os.environ.get("ODOO_DB", "retail_crm")
        key = api_key or os.environ.get("ODOO_API_KEY")
        if not key:
            print("Set ODOO_API_KEY to your Odoo API key (environment variable or odoo/.env)", file=sys.stderr)
            raise SystemExit(2)
        if urlparse(self.url).scheme == "http" and urlparse(self.url).hostname not in LOCAL_HOSTS:
            warnings.warn(f"{self.url} is plain http: the API key and the data travel unencrypted. Use https.", stacklevel=2)
        self.api_key = key  # exposed so the entry point can configure log redaction; never log it
        self.timeout = timeout
        self.policy = policy or RetryPolicy()
        self.sleep = sleep
        self.session = session if session is not None else requests.Session()
        self.session.headers.update({
            "Authorization": f"bearer {key}",
            "X-Odoo-Database": self.db,
            "Content-Type": "application/json",
            "User-Agent": "retail-demo/1.0",
        })

    def __repr__(self) -> str:
        return f"OdooClient(url={self.url!r}, db={self.db!r})"

    def _scrub(self, text: str) -> str:
        return text.replace(self.api_key, "***")

    def _once(self, model: str, method: str, kwargs: dict):
        """One HTTP attempt: returns the JSON body or raises a typed error."""
        try:
            resp = self.session.post(f"{self.url}/json/2/{model}/{method}", json=kwargs, timeout=self.timeout)
        except requests.Timeout:  # also covers ConnectTimeout; the exception text can echo the URL, so use a fixed reason
            raise OdooTransientError("timeout") from None
        except requests.ConnectionError:
            raise OdooTransientError("connection_error") from None
        status = resp.status_code
        if status == 401:
            raise OdooAuthError(
                f"{model}.{method}: Odoo rejected the credentials (HTTP 401); check ODOO_API_KEY "
                "(ODOO_WRITEBACK_API_KEY for the write-back)", status=401)
        if status == 403:
            # 403 is a per-record permission problem, not a credentials problem: carry Odoo's own reason so
            # a failed-record log event names the cause rather than blaming the key (write-back FR-014).
            try:
                detail = str(resp.json().get("message", resp.text))
            except (ValueError, AttributeError):
                detail = resp.text
            detail = self._scrub(detail)[:500]
            raise OdooAuthError(
                f"{model}.{method}: Odoo refused the request (HTTP 403): {detail}", status=403)
        if status == 429 or status >= 500:
            raise OdooTransientError(f"http_{status}", _parse_retry_after(resp.headers.get("Retry-After")))
        if status >= 400:
            try:
                detail = str(resp.json().get("message", resp.text))
            except (ValueError, AttributeError):
                detail = resp.text
            detail = self._scrub(detail)[:500]
            raise OdooRequestError(f"{model}.{method} failed ({status}): {detail}", status=status, detail=detail)
        try:
            return resp.json()
        except ValueError as err:
            raise OdooRequestError(
                f"{model}.{method}: non-JSON response (HTTP {status})",
                status=status,
                detail=self._scrub(resp.text)[:500],
            ) from err

    def call(self, model: str, method: str, retry: bool = True, **kwargs):
        max_attempts = self.policy.max_attempts if retry else 1
        attempt = 1
        while True:
            try:
                return self._once(model, method, kwargs)
            except OdooTransientError as err:
                if attempt >= max_attempts:
                    raise OdooRetriesExhausted(
                        f"{model}.{method} failed after {attempt} attempt(s): {err.reason}", attempt, err.reason) from None
                wait = self.policy.wait_for(attempt, err.retry_after)
                emit(logger, "retry", level=logging.WARNING, model=model, method=method, attempt=attempt,
                     reason=err.reason, wait_s=round(wait, 3))
                self.sleep(wait)
                attempt += 1

    # Convenience wrappers
    def search_read(self, model: str, domain=None, fields=None, **kw):
        return self.call(model, "search_read", domain=domain or [], fields=fields or [], **kw)

    def search_ids(self, model: str, domain=None, limit: int = 1000, offset: int = 0) -> list[int]:
        """Ids only, ordered by id so pages are stable. Uses ``search`` (no record payload) and inherits the retry."""
        return self.call(model, "search", domain=domain or [], order="id", limit=limit, offset=offset)

    def create(self, model: str, vals_list: list[dict]) -> list[int]:
        # Writes are not idempotent: never retry them.
        return self.call(model, "create", retry=False, vals_list=vals_list)

    def write(self, model: str, ids: list[int], vals: dict) -> bool:
        # Retried like a read: only use it with idempotent values (the health tag link and unlink commands are).
        return self.call(model, "write", ids=ids, vals=vals)

    def fields_get(self, model: str) -> dict:
        return self.call(model, "fields_get", attributes=["type", "store", "relation"])
