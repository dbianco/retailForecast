from types import SimpleNamespace
from unittest.mock import Mock
import json

import pytest
import requests

import odoo_extract as ex
from odoo_client import OdooClient


def test_retry(monkeypatch, capsys):
    monkeypatch.setattr("odoo_client.time.sleep", lambda _: None)
    client = OdooClient(api_key="never-print-this")
    post = client.session.post = Mock()
    ok = Mock(status_code=200)
    ok.json.return_value = [1]
    post.side_effect = [Mock(status_code=503), Mock(status_code=503), ok]
    assert client.search_read("crm.lead") == [1]
    assert capsys.readouterr().err.count("retry") == 2
    for code in (401, 403):
        post.side_effect = [Mock(status_code=code, text="never-print-this")]
        with pytest.raises(RuntimeError) as err:
            client.fields_get("crm.lead")
        assert "never-print-this" not in str(err.value) + capsys.readouterr().err
    post.side_effect = [requests.Timeout(), Mock(status_code=429), ok]
    assert client.call("crm.lead", "search") == [1]


def test_extract(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "PAGE", 1)
    monkeypatch.setattr(ex, "MODELS", {"crm.lead": ([], [])})
    client = Mock()
    client.fields_get.return_value = {
        "m": {"type": "many2one"},
        "tags": {"type": "many2many"},
    }
    row = dict(m=[1, "name"], tags=False, empty=False, write_date="2025-01-01")
    client.search_read.side_effect = [[row], []] * 4
    assert list(ex.extract_model(client, "crm.lead", "2024")) == [
        dict(m=1, m_name="name", tags=[], empty=None, write_date="2025-01-01")
    ]
    args = SimpleNamespace(
        out=tmp_path, state=tmp_path / "state.json", full=False, volume="/raw"
    )
    state = {}
    ex.run(client, args, state, None)
    with pytest.raises(IOError):
        ex.run(client, args, state, Mock(side_effect=IOError()))
    assert not args.state.exists() and not state
    ex.run(client, args, state, Mock())
    assert json.loads(args.state.read_text()) == {"crm.lead": "2025-01-01"}
    assert client.search_read.call_args.kwargs["offset"] == 1


def test_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "MODELS", {"crm.lead": ([], [])})
    client = Mock()
    client.call.return_value = []
    ex.run(client, SimpleNamespace(out=tmp_path, reconcile=True), {}, None)
    client.call.assert_called_once_with(
        "crm.lead", "search", domain=[], context={"active_test": False}
    )
    assert json.loads(next(tmp_path.rglob("*.jsonl")).read_text())["ids"] == []
