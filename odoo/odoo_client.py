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
from pathlib import Path

import requests


def _load_dotenv() -> None:
    env = Path(__file__).with_name(".env")
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


class OdooClient:
    def __init__(self, url: str | None = None, db: str | None = None, api_key: str | None = None, timeout: int = 120):
        _load_dotenv()
        self.url = (url or os.environ.get("ODOO_URL", "http://localhost:8069")).rstrip("/")
        self.db = db or os.environ.get("ODOO_DB", "retail_crm")
        key = api_key or os.environ.get("ODOO_API_KEY")
        if not key:
            raise SystemExit("Set ODOO_API_KEY (environment variable or odoo/.env)")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"bearer {key}",
            "X-Odoo-Database": self.db,
            "Content-Type": "application/json",
            "User-Agent": "retail-demo/1.0",
        })

    def call(self, model: str, method: str, **kwargs):
        resp = self.session.post(f"{self.url}/json/2/{model}/{method}", json=kwargs, timeout=self.timeout)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("message", resp.text)
            except ValueError:
                detail = resp.text
            raise RuntimeError(f"{model}.{method} failed ({resp.status_code}): {detail[:500]}")
        return resp.json()

    # Convenience wrappers
    def search_read(self, model: str, domain=None, fields=None, **kw):
        return self.call(model, "search_read", domain=domain or [], fields=fields or [], **kw)

    def create(self, model: str, vals_list: list[dict]) -> list[int]:
        return self.call(model, "create", vals_list=vals_list)

    def fields_get(self, model: str) -> dict:
        return self.call(model, "fields_get", attributes=["type", "store", "relation"])
