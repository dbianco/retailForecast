"""Odoo client: dotenv parsing and the plain-http warning (retries are covered by test_client_retry.py)."""
import pytest

from odoo_client import OdooClient, _parse_dotenv_line


@pytest.mark.parametrize("line, expected", [
    ("ODOO_URL=http://localhost:8069", ("ODOO_URL", "http://localhost:8069")),
    ('ODOO_API_KEY="abc 123"', ("ODOO_API_KEY", "abc 123")),
    ("ODOO_API_KEY='abc'", ("ODOO_API_KEY", "abc")),
    ("export ODOO_DB=retail_crm", ("ODOO_DB", "retail_crm")),
    ("  ODOO_DB = retail_crm  ", ("ODOO_DB", "retail_crm")),
    ("KEY=a=b", ("KEY", "a=b")),
    ("# comment", None),
    ("", None),
    ("no equals sign", None),
])
def test_parse_dotenv_line(line, expected):
    assert _parse_dotenv_line(line) == expected


@pytest.fixture
def no_env(monkeypatch):
    for name in ("ODOO_URL", "ODOO_DB", "ODOO_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("odoo_client._load_dotenv", lambda: None)


def test_plain_http_to_a_remote_host_warns(no_env):
    with pytest.warns(UserWarning, match="plain http"):
        OdooClient(url="http://odoo.example.com", api_key="k")


def test_localhost_and_https_do_not_warn(no_env, recwarn):
    OdooClient(url="http://localhost:8069", api_key="k")
    OdooClient(url="https://odoo.example.com", api_key="k")
    assert not [w for w in recwarn if "plain http" in str(w.message)]
