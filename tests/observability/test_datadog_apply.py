"""`make datadog-apply` against a fake API (F13b, FR-012): nothing is sent anywhere."""
from __future__ import annotations

import json

import pytest

import apply
from datadog_site import HttpStatusError

KEYS = "DD_API_KEY=api-secret\nDD_APP_KEY=app-secret\n"
TITLE = "Retail stream (F13b)"
NAME = "retail_stream_lag_exceeds_5m"


class FakeApi:
    def __init__(self, dashboards=(), monitors=(), fail=None):
        self.dashboards, self.monitors, self.fail = list(dashboards), list(monitors), fail
        self.calls = []

    def __call__(self, method, site, path, headers, body=None, timeout=30):
        self.calls.append((method, path.split("?")[0]))
        self.site, self.headers = site, headers
        if self.fail and self.fail[0] == method:
            raise HttpStatusError(self.fail[1])
        items = self.dashboards if "/dashboard" in path else self.monitors
        if method == "GET":
            return {"dashboards": items} if "/dashboard" in path else items
        if method == "POST":
            items.append({**body, "id": len(items) + 1})
        return {}

    def changes(self):
        return [call for call in self.calls if call[0] != "GET"]


def run(tmp_path, api, settings=KEYS) -> int:
    path = tmp_path / ".env"
    path.write_text(settings)
    return apply.main(path, api)


def test_creates_what_is_missing(tmp_path, capsys):
    api = FakeApi()

    assert run(tmp_path, api) == 0
    assert api.changes() == [("POST", "/api/v1/dashboard"), ("POST", "/api/v1/monitor")]
    assert api.site == "datadoghq.com"


def test_updates_in_place_and_twice_leaves_one_of_each(tmp_path):
    api = FakeApi()

    assert run(tmp_path, api) == 0
    assert run(tmp_path, api) == 0
    assert api.changes()[2:] == [("PUT", "/api/v1/dashboard/1"), ("PUT", "/api/v1/monitor/1")]
    assert (len(api.dashboards), len(api.monitors)) == (1, 1)


def test_other_objects_are_not_touched(tmp_path):
    api = FakeApi([{"id": "a", "title": TITLE + " copy"}], [{"id": 9, "name": NAME, "tags": ["someone:else"]}])

    assert run(tmp_path, api) == 0
    assert api.changes() == [("POST", "/api/v1/dashboard"), ("POST", "/api/v1/monitor")]


@pytest.mark.parametrize("api", [
    FakeApi(dashboards=[{"id": "a", "title": TITLE}, {"id": "b", "title": TITLE}]),
    FakeApi(monitors=[{"id": n, "name": NAME, "tags": ["managed_by:retail-f13b"]} for n in (1, 2)]),
])
def test_two_matches_change_nothing(tmp_path, capsys, api):
    assert run(tmp_path, api) == 1
    assert api.changes() == []
    assert "2 matches" in capsys.readouterr().err


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_an_http_error_names_the_status_and_the_object_only(tmp_path, capsys, method):
    assert run(tmp_path, FakeApi(fail=(method, 403))) == 1

    captured = capsys.readouterr()
    assert "403" in captured.err and TITLE in captured.err
    assert not any(text in captured.err + captured.out for text in ("api-secret", "app-secret", "DD-API-KEY"))


@pytest.mark.parametrize("settings, named", [
    ("DD_APP_KEY=app-secret\n", "DD_API_KEY"),
    ("DD_API_KEY=api-secret\n", "DD_APP_KEY"),
    (KEYS + "DD_SITE=datadoghq.example\n", "DD_SITE"),
])
def test_a_missing_key_or_unknown_site_sends_nothing(tmp_path, capsys, monkeypatch, settings, named):
    # Keys in the shell are ignored.
    monkeypatch.setenv("DD_API_KEY", "shell-api")
    monkeypatch.setenv("DD_APP_KEY", "shell-app")
    api = FakeApi()

    assert run(tmp_path, api, settings) == 2
    assert api.calls == []
    assert named in capsys.readouterr().err


def test_nothing_is_ever_deleted():
    assert "DELETE" not in (apply.HERE / "apply.py").read_text()
    assert json.loads((apply.HERE / "monitor.json").read_text())["name"] == NAME
