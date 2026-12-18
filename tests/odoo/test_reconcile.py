import io
import json
import logging
import time
from datetime import datetime, timezone

import pytest
import requests
from conftest import FakeResponse, FakeUploader

import odoo_extract
from jsonlog import setup_logging
from odoo_extract import ID_PAGE, parse_args, reconcile

NOW = datetime(2026, 12, 18, 6, 0, 0, tzinfo=timezone.utc)
STAMP = "20261218T060000Z"
ARCHIVE_DOMAIN = [["active", "in", [True, False]]]


class IdServer:
    """Serves ``search`` over in-memory ids. Archived ids are only returned when the active domain is sent."""

    def __init__(self, active=None, archived=None):
        self.active = active or {}
        self.archived = archived or {}
        self.calls = []
        self.failures = {}

    def __call__(self, url, body):
        _, _, rest = url.partition("/json/2/")
        model, method = rest.split("/")
        self.calls.append((model, method, body))
        queue = self.failures.get(model)
        if queue:
            return queue.pop(0)
        assert method == "search", f"unexpected {method}"
        ids = list(self.active.get(model, []))
        if body.get("domain") == ARCHIVE_DOMAIN:
            ids += self.archived.get(model, [])
        ids.sort()
        return FakeResponse(200, ids[body["offset"]:body["offset"] + body["limit"]])


@pytest.fixture
def stream():
    from conftest import FAKE_API_KEY
    buf = io.StringIO()
    handler = setup_logging(FAKE_API_KEY, buf)
    yield buf
    logging.getLogger("odoo").removeHandler(handler)


def events(buf, name):
    return [e for e in (json.loads(x) for x in buf.getvalue().splitlines()) if e["event"] == name]


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_snapshot_files_per_model_in_order(make_client, tmp_path):
    server = IdServer({"crm.lead": [1, 2], "res.partner": [10]})
    client, _ = make_client(responder=server)
    assert reconcile(client, tmp_path, None, now=NOW) == 0
    lead = tmp_path / "odoo" / "ids_crm_lead" / f"crm_lead_ids_{STAMP}.jsonl"
    partner = tmp_path / "odoo" / "ids_res_partner" / f"res_partner_ids_{STAMP}.jsonl"
    assert [r["id"] for r in read(lead)] == [1, 2]
    assert [r["id"] for r in read(partner)] == [10]
    assert {r["model"] for r in read(lead)} == {"crm.lead"}
    assert {r["snapshot_at"] for r in read(lead)} == {NOW.isoformat()}
    assert [c[0] for c in server.calls] == ["crm.lead", "res.partner"]


def test_paging_over_several_pages(make_client, tmp_path):
    ids = list(range(1, ID_PAGE * 2 + 6))
    client, _ = make_client(responder=IdServer({"crm.lead": ids}))
    assert reconcile(client, tmp_path, None, now=NOW) == 0
    rows = read(tmp_path / "odoo" / "ids_crm_lead" / f"crm_lead_ids_{STAMP}.jsonl")
    assert [r["id"] for r in rows] == ids


def test_uploads_when_volume_is_given(make_client, tmp_path):
    client, _ = make_client(responder=IdServer({"crm.lead": [1], "res.partner": [2]}))
    uploader = FakeUploader()
    assert reconcile(client, tmp_path, "/Volumes/c/s/raw/", uploader, now=NOW) == 0
    assert [remote for _, remote in uploader.calls] == [
        f"/Volumes/c/s/raw/odoo/ids_crm_lead/crm_lead_ids_{STAMP}.jsonl",
        f"/Volumes/c/s/raw/odoo/ids_res_partner/res_partner_ids_{STAMP}.jsonl",
    ]


def test_local_only_without_volume(make_client, tmp_path, monkeypatch):
    monkeypatch.setattr(odoo_extract, "databricks_uploader", lambda: pytest.fail("uploader must not be created"))
    client, _ = make_client(responder=IdServer({"crm.lead": [1]}))
    assert reconcile(client, tmp_path, None, now=NOW) == 0


def test_archived_ids_are_in_the_snapshot_through_the_active_domain(make_client, tmp_path):
    server = IdServer({"crm.lead": [1]}, {"crm.lead": [2], "res.partner": [11]})
    client, _ = make_client(responder=server)
    reconcile(client, tmp_path, None, now=NOW)
    assert all(c[2]["domain"] == ARCHIVE_DOMAIN for c in server.calls)
    assert [r["id"] for r in read(tmp_path / "odoo" / "ids_crm_lead" / f"crm_lead_ids_{STAMP}.jsonl")] == [1, 2]
    assert [r["id"] for r in read(tmp_path / "odoo" / "ids_res_partner" / f"res_partner_ids_{STAMP}.jsonl")] == [11]


def test_empty_kind_writes_a_marker_row(make_client, tmp_path):
    client, _ = make_client(responder=IdServer({"res.partner": [3]}))
    assert reconcile(client, tmp_path, None, now=NOW) == 0
    rows = read(tmp_path / "odoo" / "ids_crm_lead" / f"crm_lead_ids_{STAMP}.jsonl")
    assert rows == [{"id": None, "model": "crm.lead", "snapshot_at": NOW.isoformat()}]


def test_failed_page_publishes_nothing_for_that_model_and_the_other_runs(make_client, tmp_path, stream, sleeps):
    server = IdServer({"crm.lead": list(range(1, ID_PAGE + 5)), "res.partner": [10]})
    server.failures["crm.lead"] = [FakeResponse(200, list(range(1, ID_PAGE + 1)))] + [requests.Timeout()] * 5
    client, _ = make_client(responder=server)
    uploader = FakeUploader()
    assert reconcile(client, tmp_path, "/Volumes/v", uploader, now=NOW) == 1
    assert not (tmp_path / "odoo" / "ids_crm_lead").exists()
    assert [r for _, r in uploader.calls] == [f"/Volumes/v/odoo/ids_res_partner/res_partner_ids_{STAMP}.jsonl"]
    err = stream.getvalue()
    failed = events(stream, "reconcile_model_failed")
    assert failed and failed[0]["model"] == "crm.lead" and failed[0]["error_class"] == "OdooRetriesExhausted"
    done = events(stream, "reconcile_done")
    assert done and done[0]["models_ok"] == 1 and done[0]["models_failed"] == 1
    assert "sk-test-LEAKCHECK-123" not in err


def test_upload_failure_leaves_no_local_file_and_the_other_model_runs(make_client, tmp_path, stream):
    client, _ = make_client(responder=IdServer({"crm.lead": [1], "res.partner": [2]}))
    uploader = FakeUploader(fail_on=["ids_crm_lead"])
    assert reconcile(client, tmp_path, "/Volumes/v", uploader, now=NOW) == 1
    assert not list((tmp_path / "odoo" / "ids_crm_lead").glob("*"))
    assert len(uploader.calls) == 1 and "res_partner" in uploader.calls[0][1]
    done = events(stream, "reconcile_done")
    assert done and done[0]["models_ok"] == 1 and done[0]["models_failed"] == 1


def test_rejected_credentials_exit_2(make_client, tmp_path):
    client, _ = make_client([FakeResponse(401, None, text="no")])
    assert reconcile(client, tmp_path, None, now=NOW) == 2


def test_done_event_reports_models(make_client, tmp_path, stream):
    client, _ = make_client(responder=IdServer({"crm.lead": [1]}))
    reconcile(client, tmp_path, None, now=NOW)
    done = events(stream, "reconcile_done")
    assert done and done[0]["models_ok"] == 2 and done[0]["models_failed"] == 0


def test_never_touches_the_state_file(make_client, tmp_path, monkeypatch):
    state = tmp_path / "extract_state.json"
    state.write_text('{"crm.lead": "2026-01-01 00:00:00"}')
    before = state.stat().st_mtime_ns
    monkeypatch.setattr(odoo_extract, "save_state", lambda *a: pytest.fail("state written"))
    monkeypatch.setattr(odoo_extract, "load_state", lambda *a: pytest.fail("state read"))
    client, _ = make_client(responder=IdServer({"crm.lead": [1]}))
    reconcile(client, tmp_path / "out", None, now=NOW)
    assert state.stat().st_mtime_ns == before


@pytest.mark.parametrize("extra", [["--full"], ["--state", "x.json"]])
def test_reconcile_with_full_or_state_exits_2(extra, capsys):
    with pytest.raises(SystemExit) as info:
        parse_args(["--reconcile"] + extra)
    assert info.value.code == 2
    assert "--reconcile cannot be combined" in capsys.readouterr().err


def test_main_reconcile_missing_credentials_exits_2(monkeypatch, tmp_path):
    monkeypatch.setattr("odoo_client._load_dotenv", lambda: None)
    monkeypatch.delenv("ODOO_API_KEY", raising=False)
    with pytest.raises(SystemExit) as info:
        odoo_extract.main(["--reconcile", "--out", str(tmp_path)])
    assert info.value.code == 2


def test_main_dispatches_reconcile(monkeypatch, tmp_path, make_client):
    client, _ = make_client(responder=IdServer({"crm.lead": [1]}))
    monkeypatch.setattr(odoo_extract, "OdooClient", lambda policy=None: client)
    assert odoo_extract.main(["--reconcile", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "odoo" / "ids_crm_lead").exists()


def test_performance_700_opportunities_150_companies(make_client, tmp_path):
    server = IdServer({"crm.lead": list(range(1, 701)), "res.partner": list(range(1, 151))})
    client, _ = make_client(responder=server)
    t0 = time.monotonic()
    assert reconcile(client, tmp_path, None, now=NOW) == 0
    assert time.monotonic() - t0 < 30
    assert {m for _, m, _ in server.calls} == {"search"}
