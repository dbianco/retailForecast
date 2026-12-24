"""Tests for odoo/odoo_extract.py against a simulated Odoo and a fake volume uploader.

Test names carry the quickstart.md §2 keywords so `pytest -k <keyword>` finds them.
"""
from __future__ import annotations

import json
from datetime import datetime

import pytest

import odoo_extract
from odoo_extract import MODELS, PAGE

W_OLD = "2026-12-01 00:00:00"


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def extract_files(out, model):
    folder = model.replace(".", "_")
    return sorted((out / "odoo" / folder).glob(f"{folder}_*.jsonl"))


# --- Characterisation (Phase 2, T011) -------------------------------------------------------------


@pytest.mark.parametrize("n,expected_pages", [(0, 1), (499, 1), (500, 2), (1000, 3), (1001, 3)])
def test_pagination(odoo, run_extract, paths, make_rows, n, expected_pages):
    odoo.records["crm.tag"] = make_rows(n)
    assert run_extract() == 0
    calls = odoo.calls("crm.tag", "search_read")
    assert len(calls) == expected_pages
    for page, (_, _, body) in enumerate(calls):
        assert body["limit"] == PAGE
        assert body["offset"] == page * PAGE
        assert body["order"] == "write_date asc, id asc"
        assert body["fields"] == MODELS["crm.tag"][1]
    files = extract_files(paths.out, "crm.tag")
    if n == 0:
        assert files == []
    else:
        rows = read_jsonl(files[0])
        assert [r["id"] for r in rows] == list(range(n))


def test_incremental_uses_saved_watermark(odoo, run_extract, paths):
    paths.state.write_text(json.dumps({"crm.tag": W_OLD}))
    assert run_extract() == 0
    domain = odoo.calls("crm.tag", "search_read")[0][2]["domain"]
    assert ["write_date", ">=", W_OLD] in domain
    other = odoo.calls("crm.stage", "search_read")[0][2]["domain"]
    assert not any(t[0] == "write_date" for t in other)


def test_incremental_full_ignores_watermark(odoo, run_extract, paths):
    paths.state.write_text(json.dumps({"crm.tag": W_OLD}))
    assert run_extract("--full") == 0
    domain = odoo.calls("crm.tag", "search_read")[0][2]["domain"]
    assert not any(t[0] == "write_date" for t in domain)
    assert domain == MODELS["crm.tag"][0]


def test_incremental_keeps_model_domain(odoo, run_extract, paths):
    paths.state.write_text(json.dumps({"crm.lead": W_OLD}))
    assert run_extract() == 0
    domain = odoo.calls("crm.lead", "search_read")[0][2]["domain"]
    assert domain == MODELS["crm.lead"][0] + [["write_date", ">=", W_OLD]]


def test_file_layout_and_extracted_at(odoo, run_extract, paths, make_rows):
    odoo.records["crm.lost.reason"] = make_rows(3)
    odoo.records["crm.lead"] = [{"id": 1, "name": "Città", "partner_id": [4, "Acme"], "tag_ids": [],
                                 "active": False, "city": False, "write_date": "2026-12-20 10:00:00"}]
    assert run_extract() == 0
    files = extract_files(paths.out, "crm.lost.reason")
    assert len(files) == 1
    name = files[0].name
    stamp = name[len("crm_lost_reason_"):-len(".jsonl")]
    datetime.strptime(stamp, "%Y%m%dT%H%M%SZ")
    rows = read_jsonl(files[0])
    lead = read_jsonl(extract_files(paths.out, "crm.lead")[0])[0]
    stamps = {r["_extracted_at"] for r in rows} | {lead["_extracted_at"]}
    assert len(stamps) == 1
    ts = datetime.fromisoformat(stamps.pop())
    assert ts.utcoffset().total_seconds() == 0
    assert lead["name"] == "Città"
    assert lead["partner_id"] == 4 and lead["partner_id_name"] == "Acme"
    assert lead["active"] is False and lead["city"] is None
    raw = extract_files(paths.out, "crm.lead")[0].read_bytes()
    assert "Città".encode("utf-8") in raw
    assert extract_files(paths.out, "crm.stage") == []


# --- User Story 1: watermark safety and exit codes (T012-T018) ------------------------------------

VOLUME = "/Volumes/test/raw"
W_NEW = "2026-12-20 09:00:00"


def stage_rows():
    return [{"id": 1, "name": "New", "sequence": 1, "is_won": False, "write_date": "2026-12-20 08:00:00"},
            {"id": 2, "name": "Won", "sequence": 2, "is_won": True, "write_date": W_NEW}]


def load(paths):
    return json.loads(paths.state.read_text())


def test_upload_fails_keeps_watermark(odoo, uploader, run_extract, paths):
    paths.state.write_text(json.dumps({"crm.stage": W_OLD}))
    odoo.records["crm.stage"] = stage_rows()
    uploader.fail_on = "crm.stage"
    assert run_extract("--volume", VOLUME) == 1
    assert load(paths)["crm.stage"] == W_OLD
    first_file = extract_files(paths.out, "crm.stage")[0]

    odoo.requests.clear()
    uploader.fail_on = None
    assert run_extract("--volume", VOLUME) == 0
    domain = odoo.calls("crm.stage", "search_read")[0][2]["domain"]
    assert ["write_date", ">=", W_OLD] in domain
    uploaded = [p for p, rel in uploader.uploads if rel.startswith("odoo/crm_stage/")]
    assert len(uploaded) == 1
    ids = lambda p: [r["id"] for r in read_jsonl(p)]  # noqa: E731
    assert ids(uploaded[0]) == ids(first_file) == [1, 2]
    assert load(paths)["crm.stage"] == W_NEW


@pytest.mark.parametrize("full", [False, True])
def test_no_volume_state_bytes_identical(odoo, run_extract, paths, full):
    original = json.dumps({"crm.stage": W_OLD, "other.model": "x"}).encode() + b"\r\n"
    paths.state.write_bytes(original)
    odoo.records["crm.stage"] = stage_rows()
    assert run_extract(*(["--full"] if full else [])) == 0
    assert extract_files(paths.out, "crm.stage")
    assert paths.state.read_bytes() == original


@pytest.mark.parametrize("full", [False, True])
def test_no_volume_state_not_created(odoo, run_extract, paths, full):
    odoo.records["crm.stage"] = stage_rows()
    assert run_extract(*(["--full"] if full else [])) == 0
    assert extract_files(paths.out, "crm.stage")
    assert not paths.state.exists()
    assert list(paths.state.parent.iterdir()) == []


def test_saved_per_model(odoo, uploader, run_extract, paths, make_rows):
    third = list(MODELS)[2]
    before = {m: W_OLD for m in MODELS}
    paths.state.write_text(json.dumps(before))
    for i, m in enumerate(MODELS):
        odoo.records[m] = [{"id": 1, "name": m, "write_date": f"2026-12-2{i} 10:00:00"}]
    uploader.fail_on = third
    assert run_extract("--volume", VOLUME) == 1
    state = load(paths)
    models = list(MODELS)
    assert state[models[0]] == "2026-12-20 10:00:00"
    assert state[models[1]] == "2026-12-21 10:00:00"
    for m in models[2:]:
        assert state[m] == W_OLD
    assert uploader.models() == [models[0].replace(".", "_"), models[1].replace(".", "_")]


@pytest.mark.parametrize("full", [False, True])
def test_no_rows_keeps_watermark(odoo, uploader, run_extract, paths, full):
    paths.state.write_text(json.dumps({"crm.tag": W_OLD, "crm.stage": W_OLD}))
    odoo.records["crm.stage"] = stage_rows()
    assert run_extract("--volume", VOLUME, *(["--full"] if full else [])) == 0
    state = load(paths)
    assert state["crm.tag"] == W_OLD
    assert state["crm.stage"] == W_NEW


def test_no_write_date_keeps_watermark(odoo, uploader, run_extract, paths):
    paths.state.write_text(json.dumps({"crm.tag": W_OLD}))
    odoo.records["crm.tag"] = [{"id": 1, "name": "a"}, {"id": 2, "name": "b", "write_date": False}]
    # The simulated Odoo filters on write_date, so serve these rows regardless of the domain.
    odoo.queue("crm.tag", "search_read", odoo.records["crm.tag"])
    assert run_extract("--volume", VOLUME) == 0
    assert "crm_tag" in uploader.models()
    assert load(paths)["crm.tag"] == W_OLD


def test_watermark_is_max_write_date_of_uploaded_rows(odoo, uploader, run_extract, paths):
    odoo.records["crm.tag"] = [{"id": 1, "name": "a", "write_date": "2026-12-20 10:00:00"},
                               {"id": 2, "name": "b", "write_date": "2026-12-22 01:00:00"},
                               {"id": 3, "name": "c"},
                               {"id": 4, "name": "d", "write_date": "2026-12-21 23:59:59"}]
    odoo.queue("crm.tag", "search_read", odoo.records["crm.tag"])
    assert run_extract("--volume", VOLUME) == 0
    assert load(paths)["crm.tag"] == "2026-12-22 01:00:00"


def test_atomic_save_failure_keeps_state(odoo, uploader, run_extract, paths, monkeypatch):
    original = json.dumps({"crm.stage": W_OLD}, indent=2)
    paths.state.write_text(original)
    odoo.records["crm.stage"] = stage_rows()

    def boom(*_a, **_k):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(odoo_extract.os, "replace", boom)
    assert run_extract("--volume", VOLUME) == 1
    monkeypatch.undo()
    assert paths.state.read_text() == original
    assert list(paths.state.parent.iterdir()) == [paths.state]


def test_atomic_save_writes_whole_object(odoo, uploader, run_extract, paths):
    paths.state.write_text(json.dumps({"gone.model": "keep-me", "crm.tag": W_OLD}))
    odoo.records["crm.stage"] = stage_rows()
    assert run_extract("--volume", VOLUME) == 0
    text = paths.state.read_text()
    assert json.loads(text) == {"gone.model": "keep-me", "crm.tag": W_OLD, "crm.stage": W_NEW}
    assert text == json.dumps(json.loads(text), indent=2)
    assert list(paths.state.parent.iterdir()) == [paths.state]


@pytest.mark.parametrize("content", ["{not json", json.dumps(["a", "b"]), json.dumps({"crm.tag": 5})])
def test_corrupt_state_stops_without_full(odoo, uploader, run_extract, paths, content):
    paths.state.write_text(content)
    assert run_extract("--volume", VOLUME) == 1
    assert odoo.requests == []
    assert paths.state.read_text() == content


@pytest.mark.parametrize("content", ["{not json", json.dumps(["a", "b"]), json.dumps({"crm.tag": 5})])
def test_corrupt_state_full_warns_and_continues(odoo, uploader, run_extract, paths, odoo_log, content):
    paths.state.write_text(content)
    odoo.records["crm.stage"] = stage_rows()
    assert run_extract("--volume", VOLUME, "--full") == 0
    warnings = odoo_log.events("state_unreadable")
    assert len(warnings) == 1 and warnings[0].levelname == "WARNING"
    assert warnings[0].fields["state_path"] == str(paths.state)
    assert str(paths.state) in warnings[0].fields["error"]
    assert load(paths) == {"crm.stage": W_NEW}


def test_corrupt_state_missing_file_is_empty(odoo, uploader, run_extract, paths):
    odoo.records["crm.stage"] = stage_rows()
    assert run_extract("--volume", VOLUME) == 0
    assert load(paths) == {"crm.stage": W_NEW}
    assert not any(t[0] == "write_date" for t in odoo.calls("crm.stage", "search_read")[0][2]["domain"])


def test_exit_status_odoo_request_error(odoo, run_extract, paths):
    odoo.queue("crm.lead", "search_read", 400)
    assert run_extract() == 1


def test_exit_status_upload_exception(odoo, uploader, run_extract, paths):
    odoo.records["crm.stage"] = stage_rows()
    uploader.fail_on = "crm.stage"
    assert run_extract("--volume", VOLUME) == 1


def test_exit_status_state_save_failure(odoo, uploader, run_extract, paths, monkeypatch):
    odoo.records["crm.stage"] = stage_rows()
    monkeypatch.setattr(odoo_extract.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    assert run_extract("--volume", VOLUME) == 1


def test_exit_status_missing_key(odoo, run_extract, paths, monkeypatch, capsys):
    monkeypatch.delenv("ODOO_API_KEY")
    assert run_extract("--volume", VOLUME) == 1
    assert capsys.readouterr().out == ""
    assert odoo.requests == []
    assert not paths.state.exists()


def test_exit_status_uploader_created_once_before_odoo(odoo, uploader, run_extract, paths, make_rows):
    for m in MODELS:
        odoo.records[m] = make_rows(2)
    assert run_extract("--volume", VOLUME) == 0
    assert uploader.volumes == [VOLUME]
    assert uploader.odoo_requests_at_creation == 0
    assert len(uploader.uploads) == len(MODELS)
    for path, rel in uploader.uploads:
        folder = rel.split("/")[1]
        assert rel == f"odoo/{folder}/{path.name}"


def test_exit_status_no_uploader_without_volume(odoo, uploader, run_extract, paths, make_rows):
    odoo.records["crm.tag"] = make_rows(2)
    assert run_extract() == 0
    assert uploader.volumes == []
    assert uploader.uploads == []


# --- User Story 2 at extractor level (T029) --------------------------------------------------------


def test_two_503_extract_succeeds(odoo, uploader, run_extract, paths, odoo_log, sleeps):
    odoo.records["crm.lead"] = [{"id": 1, "name": "L", "write_date": W_NEW}]
    odoo.queue("crm.lead", "search_read", 503, 503)
    assert run_extract("--volume", VOLUME) == 0
    retries = odoo_log.events("odoo_retry")
    assert len(retries) == 2
    assert [r.fields["attempt"] for r in retries] == [1, 2]
    assert {(r.fields["model"], r.fields["operation"]) for r in retries} == {("crm.lead", "search_read")}
    assert len(sleeps.waits) == 2
    assert load(paths)["crm.lead"] == W_NEW


def test_exhausted_extract_fails(odoo, uploader, run_extract, paths):
    paths.state.write_text(json.dumps({"res.partner": W_OLD}))
    odoo.queue("res.partner", "search_read", *[503] * 5)
    assert run_extract("--volume", VOLUME) == 1
    assert len(odoo.calls("res.partner", "search_read")) == 5
    assert load(paths)["res.partner"] == W_OLD


def test_auth_fails_fast_extract(odoo, uploader, run_extract, paths, sleeps):
    import time as _time
    odoo.queue("crm.lead", "fields_get", 401)
    started = _time.monotonic()
    assert run_extract("--volume", VOLUME) == 1
    assert _time.monotonic() - started < 5
    assert len(odoo.requests) == 1
    assert sleeps.waits == []
    assert not paths.state.exists()


# --- User Story 3: JSON-lines trace (T037-T040, T044) ----------------------------------------------

import re  # noqa: E402

TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
MODEL_RESULT_FIELDS = {"model", "records", "file", "upload", "watermark_saved", "watermark", "duration_s", "status"}


def stderr_events(capsys):
    captured = capsys.readouterr()
    assert captured.out == ""
    lines = captured.err.splitlines()
    events = [json.loads(line) for line in lines]
    return events


def by_event(events, name):
    return [e for e in events if e["event"] == name]


def test_log_shape(odoo, uploader, run_extract, capsys, make_rows):
    odoo.records["crm.tag"] = make_rows(3)
    odoo.queue("crm.stage", "search_read", 503)
    assert run_extract("--volume", VOLUME) == 0
    events = stderr_events(capsys)
    assert events
    for e in events:
        assert TS.match(e["ts"]), e["ts"]
        assert e["level"] in {"DEBUG", "INFO", "WARNING", "ERROR"}
        assert e["logger"] in {"odoo.extract", "odoo.client"}
        assert isinstance(e["event"], str)


def test_log_model_result_success_values(odoo, uploader, run_extract, paths, capsys, make_rows):
    paths.state.write_text(json.dumps({"crm.stage": W_OLD}))
    odoo.records["crm.tag"] = make_rows(3)
    assert run_extract("--volume", VOLUME) == 0
    results = by_event(stderr_events(capsys), "model_result")
    assert [r["model"] for r in results] == list(MODELS)
    for r in results:
        assert MODEL_RESULT_FIELDS <= set(r)
        assert "error" not in r
        assert r["status"] == "ok" and r["level"] == "INFO"
        assert isinstance(r["duration_s"], (int, float))
    tag = next(r for r in results if r["model"] == "crm.tag")
    assert tag["upload"] == "uploaded" and tag["records"] == 3 and tag["watermark_saved"] is True
    assert tag["file"].endswith(".jsonl") and tag["watermark"] == make_rows(3)[-1]["write_date"]
    stage = next(r for r in results if r["model"] == "crm.stage")
    assert stage["upload"] == "not_needed" and stage["records"] == 0 and stage["file"] is None
    assert stage["watermark_saved"] is False and stage["watermark"] == W_OLD


def test_log_model_result_skipped_no_volume(odoo, run_extract, capsys, make_rows):
    odoo.records["crm.tag"] = make_rows(2)
    assert run_extract() == 0
    tag = next(r for r in by_event(stderr_events(capsys), "model_result") if r["model"] == "crm.tag")
    assert tag["upload"] == "skipped_no_volume" and tag["watermark_saved"] is False and tag["watermark"] is None


def test_log_model_result_upload_failed(odoo, uploader, run_extract, capsys):
    odoo.records["crm.stage"] = stage_rows()
    uploader.fail_on = "crm.stage"
    assert run_extract("--volume", VOLUME) == 1
    results = by_event(stderr_events(capsys), "model_result")
    assert [r["model"] for r in results] == list(MODELS)[:3]
    failed = results[-1]
    assert failed["upload"] == "failed" and failed["status"] == "failed" and failed["level"] == "ERROR"
    assert failed["records"] == 2 and failed["file"] and failed["watermark_saved"] is False
    assert "RuntimeError" in failed["error"]


def test_log_model_result_not_attempted(odoo, uploader, run_extract, capsys):
    odoo.queue("res.partner", "search_read", 400)
    assert run_extract("--volume", VOLUME) == 1
    results = by_event(stderr_events(capsys), "model_result")
    assert [r["model"] for r in results] == ["crm.lead", "res.partner"]
    failed = results[-1]
    assert failed["upload"] == "not_attempted" and failed["status"] == "failed" and failed["level"] == "ERROR"
    assert failed["file"] is None and failed["records"] == 0
    assert "OdooRequestError" in failed["error"]


def test_log_run_summary_success(odoo, uploader, run_extract, paths, capsys, make_rows):
    odoo.records["crm.tag"] = make_rows(3)
    odoo.records["crm.stage"] = stage_rows()
    assert run_extract("--volume", VOLUME) == 0
    events = stderr_events(capsys)
    start, summary = events[0], events[-1]
    assert start["event"] == "run_start" and start["level"] == "INFO"
    assert start["mode"] == "incremental" and start["volume"] == VOLUME
    assert start["state_path"] == str(paths.state) and start["models"] == len(MODELS)
    assert start["retry"] == {"attempts": 5, "base_seconds": 1.0, "max_seconds": 30.0, "timeout_seconds": 120.0}
    assert summary["event"] == "run_summary" and summary["level"] == "INFO"
    assert summary["result"] == "succeeded"
    assert summary["models_processed"] == summary["models_total"] == len(MODELS)
    assert summary["records_total"] == 5 and summary["files_uploaded"] == 2
    assert isinstance(summary["duration_s"], (int, float)) and "error" not in summary


def test_log_run_summary_full_mode(odoo, run_extract, capsys):
    assert run_extract("--full") == 0
    start = stderr_events(capsys)[0]
    assert start["mode"] == "full" and start["volume"] is None


def test_log_run_summary_failure(odoo, uploader, run_extract, capsys):
    odoo.queue("crm.stage", "search_read", *[503] * 5)
    assert run_extract("--volume", VOLUME) == 1
    events = stderr_events(capsys)
    summary = events[-1]
    assert summary["event"] == "run_summary" and summary["level"] == "ERROR"
    assert summary["result"] == "failed" and summary["models_processed"] == 3
    assert "OdooRetryExhausted" in summary["error"]


def test_log_run_summary_missing_key(odoo, run_extract, capsys, monkeypatch):
    monkeypatch.delenv("ODOO_API_KEY")
    assert run_extract() == 1
    events = stderr_events(capsys)
    assert [e["event"] for e in events] == ["run_summary"]
    assert events[0]["result"] == "failed" and "Set ODOO_API_KEY" in events[0]["error"]
    assert events[0]["models_processed"] == 0


def test_log_run_summary_invalid_config(odoo, run_extract, capsys, monkeypatch):
    monkeypatch.setenv("ODOO_RETRY_ATTEMPTS", "zero")
    assert run_extract() == 1
    events = stderr_events(capsys)
    assert [e["event"] for e in events] == ["run_summary"]
    assert "OdooConfigError" in events[0]["error"] and "ODOO_RETRY_ATTEMPTS" in events[0]["error"]
    assert odoo.requests == []


def test_log_run_summary_corrupt_state(odoo, uploader, run_extract, paths, capsys):
    paths.state.write_text("{oops")
    assert run_extract("--volume", VOLUME) == 1
    events = stderr_events(capsys)
    assert events[0]["event"] == "run_start" and events[-1]["event"] == "run_summary"
    assert "StateError" in events[-1]["error"]


def test_log_run_summary_interrupted(odoo, uploader, run_extract, capsys):
    odoo.records["crm.lead"] = [{"id": 1, "name": "L", "write_date": W_NEW}]
    uploader.fail_on = "crm.lead"
    uploader.exception = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        run_extract("--volume", VOLUME)
    events = stderr_events(capsys)
    assert events[-1]["event"] == "run_summary" and events[-1]["result"] == "interrupted"
    assert "KeyboardInterrupt" in events[-1]["error"]
    result = next(e for e in events if e["event"] == "model_result" and e["model"] == "crm.lead")
    assert result["upload"] == "failed" and not result["watermark_saved"]


def test_log_state_unreadable_line(odoo, uploader, run_extract, paths, capsys):
    paths.state.write_text("[1]")
    assert run_extract("--volume", VOLUME, "--full") == 0
    (warn,) = by_event(stderr_events(capsys), "state_unreadable")
    assert warn["level"] == "WARNING" and warn["state_path"] == str(paths.state) and warn["error"]


def test_log_retry_line(odoo, uploader, run_extract, capsys):
    odoo.queue("crm.team", "search_read", 503)
    assert run_extract("--volume", VOLUME) == 0
    (line,) = by_event(stderr_events(capsys), "odoo_retry")
    assert line["logger"] == "odoo.client" and line["level"] == "WARNING"
    assert {k: line[k] for k in ("model", "operation", "attempt", "max_attempts", "reason", "retry_after_s")} == {
        "model": "crm.team", "operation": "search_read", "attempt": 1, "max_attempts": 5,
        "reason": "http_503", "retry_after_s": None}
    assert isinstance(line["wait_s"], float) and 0.5 <= line["wait_s"] <= 1.0


def test_log_configure_logging_idempotent(odoo, run_extract, capsys):
    odoo_extract.configure_logging()
    odoo_extract.configure_logging()
    assert run_extract() == 0
    events = stderr_events(capsys)
    assert len(by_event(events, "run_start")) == 1


def test_help_text(capsys):
    with pytest.raises(SystemExit) as ei:
        odoo_extract.main(["--help"])
    assert ei.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    for needle in ("upload", "--volume", "JSON lines", "--out", "--state", "--full", "atomically",
                   "ODOO_RETRY_ATTEMPTS", "ODOO_TIMEOUT_SECONDS"):
        assert needle in text, needle


def test_bad_argument_exits_2(capsys):
    with pytest.raises(SystemExit) as ei:
        odoo_extract.main(["--no-such-option"])
    assert ei.value.code == 2


# --- Extra branches (T048) -------------------------------------------------------------------------


def test_make_uploader_wraps_workspace_files_upload(monkeypatch, tmp_path):
    """make_uploader against a stand-in databricks.sdk module (no Databricks SDK, auth or network)."""
    import sys
    import types

    calls = []

    class FakeFiles:
        def upload(self, path, fh, overwrite):
            calls.append((path, fh.read(), overwrite))

    class FakeWorkspaceClient:
        instances = 0

        def __init__(self):
            FakeWorkspaceClient.instances += 1
            self.files = FakeFiles()

    sdk = types.ModuleType("databricks.sdk")
    sdk.WorkspaceClient = FakeWorkspaceClient
    monkeypatch.setitem(sys.modules, "databricks", types.ModuleType("databricks"))
    monkeypatch.setitem(sys.modules, "databricks.sdk", sdk)

    local = tmp_path / "f.jsonl"
    local.write_bytes(b'{"id": 1}\n')
    upload = odoo_extract.make_uploader("/Volumes/a/b/raw/")
    upload(local, "odoo/crm_tag/f.jsonl")
    upload(local, "odoo/crm_tag/g.jsonl")
    assert FakeWorkspaceClient.instances == 1
    assert calls == [("/Volumes/a/b/raw/odoo/crm_tag/f.jsonl", b'{"id": 1}\n', True),
                     ("/Volumes/a/b/raw/odoo/crm_tag/g.jsonl", b'{"id": 1}\n', True)]


def test_atomic_save_temp_cleanup_failure_still_raises_state_error(tmp_path, monkeypatch):
    target = tmp_path / "state.json"

    def boom(*_a, **_k):
        raise OSError("no")

    monkeypatch.setattr(odoo_extract.os, "replace", boom)
    monkeypatch.setattr(odoo_extract.os, "unlink", boom)
    with pytest.raises(odoo_extract.StateError, match="cannot save state file"):
        odoo_extract.save_state(target, {"a": "b"})
    monkeypatch.undo()
    for leftover in tmp_path.iterdir():  # the simulated unlink failure leaves the temp file; clean it here
        leftover.unlink()


def test_corrupt_state_unreadable_bytes(odoo, uploader, run_extract, paths):
    paths.state.write_bytes(b"\xff\xfe\x00bad")
    assert run_extract("--volume", VOLUME) == 1
    assert odoo.requests == []


def test_partial_page_counts_and_hides_debug(odoo, run_extract, paths, make_rows, capsys):
    odoo.queue("crm.tag", "search_read", make_rows(PAGE), (400, {"debug": "private trace"}))
    assert run_extract() == 1
    stderr = capsys.readouterr().err
    assert "private trace" not in stderr
    events = [json.loads(line) for line in stderr.splitlines()]
    failed = next(e for e in events if e.get("model") == "crm.tag")
    assert failed["records"] == events[-1]["records_total"] == PAGE
    assert failed["upload"] == "not_attempted"
    assert not extract_files(paths.out, "crm.tag") and not paths.state.exists()
