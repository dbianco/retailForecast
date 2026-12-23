"""The two HTTP calls and the warehouse read of the demo, with fakes."""
import sys
from types import ModuleType, SimpleNamespace

import pytest
import requests

import demo_settings
import demo_sources
from demo_service import Key, NotReachable, RowRead, TimedOut

KEY = Key("S04", "P001", "2026-12-05")
LOCAL = demo_settings.load({})
WORKSPACE = demo_settings.load({"FORECAST_ENDPOINT_URL": "https://example.com/invocations", "FORECAST_ENDPOINT_TOKEN": "tok",
                                "DATABRICKS_HOST": "https://adb.example.com/", "DATABRICKS_PROFILE": "walker",
                                "WAREHOUSE_ID": "w1"})


class Response:
    def __init__(self, status=200, text="", body=None):
        self.status_code, self.text, self.body = status, text, body

    def json(self):
        if self.body is None:
            raise ValueError("no json")
        return self.body


def test_one_post_with_a_timeout_and_no_redirects(monkeypatch):
    calls = []
    monkeypatch.setattr(requests, "post", lambda url, **kwargs: calls.append((url, kwargs)) or Response(200, "ok"))
    assert demo_sources.invoke(WORKSPACE, KEY) == (200, "ok")
    url, kwargs = calls[0]
    assert len(calls) == 1 and url == "https://example.com/invocations"
    assert kwargs["timeout"] == 60 and kwargs["allow_redirects"] is False
    assert kwargs["headers"] == {"Authorization": "Bearer tok"}
    assert kwargs["json"] == {"dataframe_records": [{"store_id": "S04", "product_id": "P001", "sale_date": "2026-12-05"}]}


@pytest.mark.parametrize("error, expected", [
    (requests.exceptions.ReadTimeout(), TimedOut),
    (requests.exceptions.ConnectTimeout(), NotReachable),
    (requests.exceptions.ConnectionError(), NotReachable),
    (requests.exceptions.ChunkedEncodingError(), NotReachable),
])
def test_maps_transport_errors(monkeypatch, error, expected):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(requests, "post", fail)
    with pytest.raises(expected):
        demo_sources.invoke(LOCAL, KEY)


@pytest.mark.parametrize("response, expected", [
    (Response(200, body={"store_id": "S04"}), RowRead({"store_id": "S04"})),
    (Response(404), RowRead(None, "no row")),
    (Response(500), RowRead(None, "read failed")),
    (Response(200), RowRead(None, "read failed")),
])
def test_the_standin_row(monkeypatch, response, expected):
    monkeypatch.setitem(sys.modules, "databricks", None)  # any Databricks import on this path would fail
    calls = []
    monkeypatch.setattr(requests, "get", lambda url, **kwargs: calls.append((url, kwargs)) or response)
    assert demo_sources.read_row(LOCAL, KEY) == expected
    assert calls[0][0] == "http://127.0.0.1:8077/feature-row"
    assert calls[0][1]["params"] == {"store_id": "S04", "product_id": "P001", "sale_date": "2026-12-05"}


class Cursor:
    description = [("store_id",), ("lag_28",)]

    def __init__(self, rows, log):
        self.rows, self.log = rows, log

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return self

    def execute(self, sql, parameters):
        self.log.append((sql, parameters))

    def fetchall(self):
        return self.rows


def test_the_workspace_row_is_a_parameterized_select(monkeypatch):
    log = []
    monkeypatch.setattr(demo_sources, "connect", lambda settings: Cursor([("S04", None)], log))
    assert demo_sources.read_row(WORKSPACE, KEY) == RowRead({"store_id": "S04", "lag_28": None})
    sql, parameters = log[0]
    assert sql == ("SELECT * FROM workspace.retail_demo.pos_forecast_features "
                   "WHERE store_id = :store_id AND product_id = :product_id AND feature_date = :feature_date")
    assert parameters == {"store_id": "S04", "product_id": "P001", "feature_date": "2026-12-05"}
    monkeypatch.setattr(demo_sources, "connect", lambda settings: Cursor([], log))
    assert demo_sources.read_row(WORKSPACE, KEY) == RowRead(None, "no row")


@pytest.mark.parametrize("error, reason", [
    (RuntimeError("[INSUFFICIENT_PERMISSIONS] no SELECT"), "no permission"),
    (RuntimeError("warehouse stopped"), "read failed"),
])
def test_workspace_read_errors(monkeypatch, error, reason):
    def fail(settings):
        raise error

    monkeypatch.setattr(demo_sources, "connect", fail)
    assert demo_sources.read_row(WORKSPACE, KEY) == RowRead(None, reason)


def test_a_workspace_row_needs_host_profile_and_warehouse(monkeypatch):
    monkeypatch.setitem(sys.modules, "databricks", None)
    settings = demo_settings.load({"FORECAST_ENDPOINT_URL": "https://example.com/x", "FORECAST_ENDPOINT_TOKEN": "tok"})
    assert demo_sources.read_row(settings, KEY) == RowRead(None, "not configured")


@pytest.fixture
def sdk(monkeypatch, tmp_path):
    """Fake Databricks libraries over a throwaway profile file; the user's own file is never read."""
    config = tmp_path / "databrickscfg"
    config.write_text("[DEFAULT]\nhost = https://default.example.com\n\n"
                      "[walker]\nhost = https://adb.example.com/?o=1\n\n[hostless]\ntoken = x\n", encoding="utf-8")
    monkeypatch.setenv("DATABRICKS_CONFIG_FILE", str(config))
    calls = SimpleNamespace(clients=[], connections=[])

    class WorkspaceClient:
        def __init__(self, **kwargs):
            calls.clients.append(kwargs)
            self.config = SimpleNamespace(authenticate=lambda: {"Authorization": "Bearer profile-token"})

    databricks = ModuleType("databricks")
    databricks.sql = SimpleNamespace(connect=lambda **kwargs: calls.connections.append(kwargs) or Cursor([], []))
    module = ModuleType("databricks.sdk")
    module.WorkspaceClient = WorkspaceClient
    monkeypatch.setitem(sys.modules, "databricks", databricks)
    monkeypatch.setitem(sys.modules, "databricks.sdk", module)
    return calls


def workspace(host, profile="walker"):
    return demo_settings.load({"FORECAST_ENDPOINT_URL": "https://example.com/x", "FORECAST_ENDPOINT_TOKEN": "tok",
                               "DATABRICKS_HOST": host, "DATABRICKS_PROFILE": profile, "WAREHOUSE_ID": "w1"})


@pytest.mark.parametrize("host", ["https://adb.example.com/", "adb.example.com", "https://ADB.example.com"])
def test_the_profile_token_goes_to_the_host_of_the_profile(sdk, monkeypatch, host):
    # The SDK lets this variable win over the profile unless the host is passed to it.
    monkeypatch.setenv("DATABRICKS_HOST", "https://other.example.com")
    assert demo_sources.read_row(workspace(host), KEY) == RowRead(None, "no row")
    assert sdk.clients == [{"profile": "walker", "host": "https://adb.example.com"}]
    assert sdk.connections[0]["server_hostname"] == "adb.example.com"
    assert sdk.connections[0]["access_token"] == "profile-token"


@pytest.mark.parametrize("host, profile", [
    ("https://other.example.com", "walker"),
    ("https://adb.example.com@other.example.com", "walker"),
    ("https://default.example.com", "hostless"),
    ("https://adb.example.com", "missing"),
])
def test_no_credential_is_asked_for_when_the_hosts_differ(sdk, host, profile):
    assert demo_sources.read_row(workspace(host, profile), KEY) == RowRead(None, demo_sources.HOST_MISMATCH)
    assert sdk.clients == [] and sdk.connections == []
