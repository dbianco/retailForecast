"""Setup of the write-back tags, group and access rows (F10) against a fake session."""
from __future__ import annotations

import pytest
from conftest import FAKE_API_KEY, FakeResponse

import setup_writeback


class FakeAdmin:
    """``search_read`` with ``=`` and ``in`` leaves and ``create`` over in-memory models."""

    def __init__(self):
        self.data = {"ir.model": [{"id": 70, "model": "res.partner"}, {"id": 71, "model": "res.partner.category"}]}
        self.creates = []
        self.failure = None

    def __call__(self, url, body):
        model, method = url.partition("/json/2/")[2].split("/")
        if self.failure:
            return self.failure
        records = self.data.setdefault(model, [])
        if method == "create":
            ids = []
            for vals in body["vals_list"]:
                ids.append(100 + len(self.creates))
                records.append({"id": ids[-1], **vals})
                self.creates.append((model, vals))
            return FakeResponse(200, ids)
        assert method == "search_read", method
        found = [r for r in records
                 if all(r.get(f) == v if op == "=" else r.get(f) in v for f, op, v in body["domain"])]
        return FakeResponse(200, found)


@pytest.fixture
def run(make_client, monkeypatch):
    monkeypatch.setattr("odoo_client._load_dotenv", lambda: None)
    monkeypatch.setenv("ODOO_API_KEY", FAKE_API_KEY)

    def invoke(server):
        client, _ = make_client(responder=server)
        return setup_writeback.main([], client=client)

    return invoke


def created(server, model):
    return [vals for m, vals in server.creates if m == model]


def test_creates_the_tags_the_group_and_two_access_rows(run, capsys):
    server = FakeAdmin()
    assert run(server) == 0
    assert [v["name"] for v in created(server, "res.partner.category")] == ["Health: high", "Health: medium", "Health: low"]
    assert created(server, "res.groups") == [{"name": "Health write-back"}]
    group_id = server.data["res.groups"][0]["id"]
    rights = {v["model_id"]: (v["group_id"], v["perm_read"], v["perm_write"], v["perm_create"], v["perm_unlink"])
              for v in created(server, "ir.model.access")}
    assert rights == {70: (group_id, True, True, False, False), 71: (group_id, True, False, False, False)}
    assert {m for m, _ in server.creates} == {"res.partner.category", "res.groups", "ir.model.access"}  # no user, no key
    assert FAKE_API_KEY not in capsys.readouterr().err


def test_a_second_run_creates_nothing(run):
    server = FakeAdmin()
    run(server)
    server.creates.clear()
    assert run(server) == 0 and server.creates == []


def test_an_odoo_error_exits_1(run):
    server = FakeAdmin()
    server.failure = FakeResponse(400, {"message": "bad field"})
    assert run(server) == 1


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_credentials_exit_2(run, status):
    server = FakeAdmin()
    server.failure = FakeResponse(status, text="denied")
    assert run(server) == 2


def test_missing_credentials_exit_2(monkeypatch, capsys):
    monkeypatch.setattr("odoo_client._load_dotenv", lambda: None)
    monkeypatch.delenv("ODOO_API_KEY", raising=False)
    assert setup_writeback.main([]) == 2
    assert "ODOO_API_KEY" in capsys.readouterr().err


def test_the_database_option_reaches_the_client(monkeypatch):
    monkeypatch.setattr("odoo_client._load_dotenv", lambda: None)
    monkeypatch.setenv("ODOO_API_KEY", FAKE_API_KEY)
    built = {}

    def build(**kwargs):
        built.update(kwargs)
        raise SystemExit(0)

    monkeypatch.setattr(setup_writeback, "OdooClient", build)
    with pytest.raises(SystemExit):
        setup_writeback.main(["--db", "retail_crm_test"])
    assert built == {"api_key": FAKE_API_KEY, "db": "retail_crm_test"}
