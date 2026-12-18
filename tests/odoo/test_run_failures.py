import json

import pytest
from conftest import FAKE_API_KEY, FakeOdoo, FakeResponse, FakeUploader

import odoo_extract
from odoo_extract import run

VOLUME = "/Volumes/c/s/raw"


def rec(i, wd):
    return {"id": i, "name": f"r{i}", "write_date": wd}


@pytest.fixture
def setup(make_client, tmp_path):
    odoo = FakeOdoo(data={"crm.lead": [rec(1, "2026-01-01 00:00:00")], "res.partner": [rec(2, "2026-01-02 00:00:00")],
                          "crm.stage": [rec(3, "2026-01-03 00:00:00")]})
    client, session = make_client(responder=odoo)
    state = tmp_path / "state.json"
    return odoo, client, state, tmp_path


def go(setup, uploader=None):
    odoo, client, state, tmp = setup
    return run(client, tmp / "out", VOLUME, state, uploader=uploader or FakeUploader())


def test_auth_error_aborts_with_exit_2_and_keeps_earlier_markers(setup):
    odoo, _, state, _ = setup
    odoo.failures["res.partner"] = [FakeResponse(401, text="no")]
    assert go(setup) == 2
    assert json.loads(state.read_text()) == {"crm.lead": "2026-01-01 00:00:00"}  # committed before the auth error


def test_transient_failure_on_one_model_lets_others_run(setup):
    odoo, _, state, _ = setup
    odoo.failures["res.partner"] = [FakeResponse(503)] * 5
    assert go(setup) == 1
    saved = json.loads(state.read_text())
    assert "res.partner" not in saved and saved["crm.lead"] and saved["crm.stage"]


def test_request_error_fails_only_that_model(setup):
    odoo, _, state, _ = setup
    odoo.failures["crm.lead"] = [FakeResponse(404, {"message": "gone"})]
    assert go(setup) == 1
    assert "crm.lead" not in json.loads(state.read_text())


def test_uploader_exception_fails_only_that_model(setup):
    _, _, state, _ = setup
    assert go(setup, FakeUploader(fail_on=["res_partner"])) == 1
    saved = json.loads(state.read_text())
    assert set(saved) == {"crm.lead", "crm.stage"}


def test_missing_api_key_exits_2_with_one_line_message(monkeypatch, capsys):
    monkeypatch.setattr("odoo_client._load_dotenv", lambda: None)
    monkeypatch.delenv("ODOO_API_KEY", raising=False)
    with pytest.raises(SystemExit) as info:
        odoo_extract.main([])
    assert info.value.code == 2
    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1 and "ODOO_API_KEY" in err and FAKE_API_KEY not in err
