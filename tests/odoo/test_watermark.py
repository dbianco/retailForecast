import json
import os

import pytest
from conftest import FakeOdoo, FakeResponse, FakeUploader

import odoo_extract
from odoo_extract import MODELS, load_state, run, save_state

VOLUME = "/Volumes/c/s/raw"


def lead(i, wd):
    return {"id": i, "name": f"L{i}", "write_date": wd, "partner_id": False}


@pytest.fixture
def world(make_client, tmp_path):
    odoo = FakeOdoo(
        data={"crm.lead": [lead(1, "2026-01-01 10:00:00"), lead(2, "2026-01-02 09:00:00")],
              "crm.tag": [{"id": 1, "name": "t", "write_date": "2026-01-03 08:00:00"}]},
        types={"crm.lead": {"partner_id": "many2one"}})
    client, session = make_client(responder=odoo)
    return {"client": client, "odoo": odoo, "state": tmp_path / "state.json", "out": tmp_path / "out", "session": session}


def go(w, uploader=None, volume=VOLUME, **kw):
    return run(w["client"], w["out"], volume, w["state"], uploader=uploader, **kw)


def lead_queries(w):
    return [r["json"] for r in w["session"].requests if r["url"].endswith("crm.lead/search_read")]


def read_state(w):
    return json.loads(w["state"].read_text())


def test_marker_is_max_write_date_of_delivered_file(world):
    assert go(world, FakeUploader()) == 0
    assert read_state(world) == {"crm.lead": "2026-01-02 09:00:00", "crm.tag": "2026-01-03 08:00:00"}


def test_upload_goes_to_the_volume_path(world):
    up = FakeUploader()
    go(world, up)
    remote = [r for _, r in up.calls]
    assert any(r.startswith(f"{VOLUME}/odoo/crm_lead/crm_lead_") and r.endswith(".jsonl") for r in remote)


def test_failed_upload_leaves_state_untouched(world):
    world["state"].write_text('{"crm.lead": "2025-12-31 00:00:00"}')
    before = world["state"].read_bytes()
    assert go(world, FakeUploader(fail_on=["crm_lead", "crm_tag"])) == 1
    assert world["state"].read_bytes() == before


def test_no_volume_leaves_state_byte_identical(world):
    world["state"].write_text('{"crm.lead": "2025-12-31 00:00:00"}')
    before = world["state"].read_bytes()
    assert go(world, volume=None) == 0
    assert world["state"].read_bytes() == before


def test_no_volume_and_no_state_file_creates_none(world):
    go(world, volume=None)
    assert not world["state"].exists()


def test_first_delivered_second_failing_only_first_advances(world):
    # crm.lead is first in MODELS, crm.tag later
    assert go(world, FakeUploader(fail_on=["crm_tag"])) == 1
    assert read_state(world) == {"crm.lead": "2026-01-02 09:00:00"}


def test_model_without_changes_delivers_nothing_and_keeps_marker(world):
    world["state"].write_text(json.dumps({"crm.lead": "2026-01-02 09:00:00", "crm.tag": "2026-01-03 08:00:00"}))
    up = FakeUploader()
    # >= semantics: the boundary records come back again, nothing newer exists
    world["odoo"].data["crm.lead"] = [lead(1, "2026-01-01 10:00:00")]
    world["odoo"].data["crm.tag"] = []
    assert go(world, up) == 0
    assert up.calls == []
    assert read_state(world) == {"crm.lead": "2026-01-02 09:00:00", "crm.tag": "2026-01-03 08:00:00"}


def test_rerun_after_failed_upload_extracts_the_same_records(world):
    go(world, FakeUploader(fail_on=["crm_lead"]))
    first = lead_queries(world)
    world["session"].requests.clear()
    go(world, FakeUploader())
    second = lead_queries(world)
    assert first == second
    assert not any(c[0] == "write_date" for c in first[0]["domain"])


def test_incremental_run_reads_since_marker(world):
    world["state"].write_text('{"crm.lead": "2026-01-02 09:00:00"}')
    go(world, FakeUploader())
    req = next(r for r in world["session"].requests if r["url"].endswith("crm.lead/search_read"))
    assert ["write_date", ">=", "2026-01-02 09:00:00"] in req["json"]["domain"]


@pytest.mark.parametrize("content", [None, "", "{not json", "[1, 2]", '{"crm.lead": 5}'])
def test_missing_empty_or_corrupt_state_is_a_first_run(world, content):
    if content is not None:
        world["state"].write_text(content)
    assert go(world, FakeUploader()) == 0
    req = next(r for r in world["session"].requests if r["url"].endswith("crm.lead/search_read"))
    assert not any(c[0] == "write_date" for c in req["json"]["domain"])
    assert read_state(world)["crm.lead"] == "2026-01-02 09:00:00"


def test_full_ignores_entries_for_reading_but_keeps_them_in_saved_state(world):
    world["state"].write_text(json.dumps({"crm.lead": "2026-01-02 09:00:00", "crm.stage": "2025-05-05 05:05:05"}))
    world["odoo"].data["crm.tag"] = []
    assert go(world, FakeUploader(fail_on=["crm_lead"]), full=True) == 1
    req = next(r for r in world["session"].requests if r["url"].endswith("crm.lead/search_read"))
    assert not any(c[0] == "write_date" for c in req["json"]["domain"])
    assert read_state(world) == {"crm.lead": "2026-01-02 09:00:00", "crm.stage": "2025-05-05 05:05:05"}


def test_save_state_writes_temp_then_replaces(tmp_path, monkeypatch):
    path = tmp_path / "s.json"
    path.write_text('{"a": "old"}')
    calls = []
    real = os.replace
    monkeypatch.setattr(odoo_extract.os, "replace", lambda a, b: (calls.append((str(a), str(b))), real(a, b))[1])
    save_state(path, {"a": "new"})
    assert calls == [(str(path) + ".tmp", str(path))]
    assert json.loads(path.read_text()) == {"a": "new"} and not (tmp_path / "s.json.tmp").exists()


def test_crash_before_replace_keeps_the_old_state(tmp_path, monkeypatch):
    path = tmp_path / "s.json"
    path.write_text('{"a": "old"}')

    def boom(a, b):
        raise OSError("crash")

    monkeypatch.setattr(odoo_extract.os, "replace", boom)
    with pytest.raises(OSError):
        save_state(path, {"a": "new"})
    assert json.loads(path.read_text()) == {"a": "old"}


def test_load_state_reports_reason(tmp_path):
    assert load_state(tmp_path / "nope.json") == ({}, "missing")
    (tmp_path / "e.json").write_text("")
    assert load_state(tmp_path / "e.json") == ({}, "corrupt")
    (tmp_path / "ok.json").write_text('{"a": "b"}')
    assert load_state(tmp_path / "ok.json") == ({"a": "b"}, None)


def test_every_model_is_requested(world):
    go(world, FakeUploader())
    urls = {r["url"].split("/json/2/")[1].split("/")[0] for r in world["session"].requests}
    assert urls == set(MODELS)


def test_reconcile_does_not_move_watermarks(make_client, tmp_path):
    """FR-011: a reconcile run before the incremental run leaves the incremental behaviour unchanged."""
    from datetime import datetime, timezone

    from odoo_extract import reconcile
    state = tmp_path / "state.json"
    state.write_text('{"crm.lead": "2026-01-01 00:00:00"}')
    client, _ = make_client(responder=lambda url, body: FakeResponse(200, [1]))
    reconcile(client, tmp_path / "out", None, now=datetime(2026, 12, 18, tzinfo=timezone.utc))
    assert state.read_text() == '{"crm.lead": "2026-01-01 00:00:00"}'
