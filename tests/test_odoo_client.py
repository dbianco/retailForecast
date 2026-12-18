"""Tests for the Odoo client: dotenv parsing, error handling and retry wiring (no network)."""
import pytest
import requests

from odoo_client import OdooClient, OdooError, _parse_dotenv_line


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


def test_missing_api_key_raises_odoo_error_not_system_exit(no_env):
    with pytest.raises(OdooError):
        OdooClient()


def test_plain_http_to_a_remote_host_warns(no_env):
    with pytest.warns(UserWarning, match="plain http"):
        OdooClient(url="http://odoo.example.com", api_key="k")


def test_localhost_and_https_do_not_warn(no_env, recwarn):
    OdooClient(url="http://localhost:8069", api_key="k")
    OdooClient(url="https://odoo.example.com", api_key="k")
    assert not [w for w in recwarn if "plain http" in str(w.message)]


class FakeResponse:
    def __init__(self, status=200, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def client_with(no_env, response=None, error=None):
    client = OdooClient(url="http://localhost:8069", api_key="k")
    calls = []

    def post(url, json=None, timeout=None):
        calls.append(url)
        if error:
            raise error
        return response

    client.session.post = post
    client.read_session.post = post
    return client, calls


def test_error_body_that_is_not_a_dict_does_not_crash(no_env):
    client, _ = client_with(no_env, FakeResponse(500, body=["boom"], text="[\"boom\"]"))
    with pytest.raises(OdooError, match="500"):
        client.call("crm.lead", "search_read")


def test_error_message_is_taken_from_a_dict_body(no_env):
    client, _ = client_with(no_env, FakeResponse(403, body={"message": "Access denied"}))
    with pytest.raises(OdooError, match="Access denied"):
        client.call("crm.lead", "search_read")


def test_network_failure_becomes_odoo_error(no_env):
    client, _ = client_with(no_env, error=requests.ConnectionError("refused"))
    with pytest.raises(OdooError, match="could not reach"):
        client.call("crm.lead", "create", vals_list=[])


def test_success_returns_parsed_body(no_env):
    client, calls = client_with(no_env, FakeResponse(200, body=[{"id": 1}]))
    assert client.call("crm.lead", "search_read") == [{"id": 1}]
    assert calls == ["http://localhost:8069/json/2/crm.lead/search_read"]


def test_only_read_methods_get_status_retries(no_env):
    client = OdooClient(url="http://localhost:8069", api_key="k")
    read = client.read_session.get_adapter("http://localhost:8069").max_retries
    write = client.session.get_adapter("http://localhost:8069").max_retries
    assert 503 in read.status_forcelist and read.total == 3
    assert not write.status_forcelist and write.connect == 3
