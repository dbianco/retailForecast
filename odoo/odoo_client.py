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

import os
import warnings
from pathlib import Path
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Methods that only read: safe to repeat after a gateway error or timeout. Anything else (create, write...) is
# never repeated once the request may have reached Odoo, or a retry could duplicate records.
READ_METHODS = {"search_read", "read", "search", "search_count", "fields_get", "name_search"}
RETRY_STATUS = (429, 502, 503, 504)
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class OdooError(RuntimeError):
    """Configuration or API failure; scripts catch it in main() and exit with a message."""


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


def _adapter(**retry_args) -> HTTPAdapter:
    return HTTPAdapter(max_retries=Retry(backoff_factor=1.0, **retry_args))


class OdooClient:
    def __init__(self, url: str | None = None, db: str | None = None, api_key: str | None = None, timeout: int = 120):
        _load_dotenv()
        self.url = (url or os.environ.get("ODOO_URL", "http://localhost:8069")).rstrip("/")
        self.db = db or os.environ.get("ODOO_DB", "retail_crm")
        key = api_key or os.environ.get("ODOO_API_KEY")
        if not key:
            raise OdooError("Set ODOO_API_KEY (environment variable or odoo/.env)")
        parsed = urlparse(self.url)
        if parsed.scheme == "http" and parsed.hostname not in LOCAL_HOSTS:
            warnings.warn(f"{self.url} is plain http: the API key and the data travel unencrypted. Use https.", stacklevel=2)
        self.timeout = timeout
        # Writes: retry only connection failures (the request never reached Odoo). Reads: also gateway errors.
        self.session = self._new_session(key, _adapter(total=3, connect=3, read=0, status=0))
        self.read_session = self._new_session(
            key, _adapter(total=3, connect=3, read=3, status=3, status_forcelist=RETRY_STATUS, allowed_methods=None))

    def _new_session(self, key: str, adapter: HTTPAdapter) -> requests.Session:
        session = requests.Session()
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        session.headers.update({
            "Authorization": f"bearer {key}",
            "X-Odoo-Database": self.db,
            "Content-Type": "application/json",
            "User-Agent": "retail-demo/1.0",
        })
        return session

    def call(self, model: str, method: str, **kwargs):
        session = self.read_session if method in READ_METHODS else self.session
        try:
            resp = session.post(f"{self.url}/json/2/{model}/{method}", json=kwargs, timeout=self.timeout)
        except requests.RequestException as exc:
            raise OdooError(f"{model}.{method} could not reach {self.url}: {exc}") from exc
        if resp.status_code >= 400:
            try:
                body = resp.json()
            except ValueError:
                body = None
            detail = body.get("message", resp.text) if isinstance(body, dict) else resp.text
            raise OdooError(f"{model}.{method} failed ({resp.status_code}): {str(detail)[:500]}")
        try:
            return resp.json()
        except ValueError as exc:
            raise OdooError(f"{model}.{method} returned a body that is not JSON: {resp.text[:200]}") from exc

    # Convenience wrappers
    def search_read(self, model: str, domain=None, fields=None, **kw):
        return self.call(model, "search_read", domain=domain or [], fields=fields or [], **kw)

    def create(self, model: str, vals_list: list[dict]) -> list[int]:
        return self.call(model, "create", vals_list=vals_list)

    def fields_get(self, model: str) -> dict:
        return self.call(model, "fields_get", attributes=["type", "store", "relation"])
