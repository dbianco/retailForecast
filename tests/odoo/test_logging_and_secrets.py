import io
import json
import logging

import pytest
import requests
from conftest import FAKE_API_KEY, FakeOdoo, FakeResponse, FakeUploader

from jsonlog import setup_logging
from odoo_client import OdooAuthError, OdooRetriesExhausted
from odoo_extract import MODELS, run

VOLUME = "/Volumes/c/s/raw"


@pytest.fixture
def stream():
    buf = io.StringIO()
    handler = setup_logging(FAKE_API_KEY, buf)
    yield buf
    logging.getLogger("odoo").removeHandler(handler)


def events(buf):
    return [json.loads(line) for line in buf.getvalue().splitlines()]


def of(buf, name):
    return [e for e in events(buf) if e["event"] == name]


@pytest.fixture
def env(make_client, tmp_path):
    odoo = FakeOdoo(data={"crm.lead": [{"id": 1, "write_date": "2026-01-01 00:00:00"}]})
    client, session = make_client(responder=odoo)
    return odoo, client, tmp_path


def go(env, volume=VOLUME, uploader=None, full=False, state=None):
    odoo, client, tmp = env
    return run(client, tmp / "out", volume, state or tmp / "state.json", full=full, uploader=uploader or FakeUploader())


def test_every_line_is_json_with_common_fields(env, stream):
    go(env)
    assert all({"ts", "level", "event"} <= set(e) for e in events(stream))
    assert stream.getvalue().strip()


def test_run_started_and_finished_fields(env, stream):
    assert go(env) == 0
    (start,) = of(stream, "run_started")
    assert (start["full"], start["delivery"], start["models"]) == (False, True, len(MODELS))
    (end,) = of(stream, "run_finished")
    assert (end["models_ok"], end["models_failed"], end["exit_code"]) == (len(MODELS), 0, 0) and "duration_s" in end


def test_model_done_for_every_model_including_zero_records(env, stream):
    go(env)
    done = {e["model"]: e for e in of(stream, "model_done")}
    assert len(done) == len(MODELS)
    lead, tag = done["crm.lead"], done["crm.tag"]
    assert set(lead) == {"ts", "level", "event", "model", "records_read", "file", "delivery", "marker", "duration_s"}
    assert (lead["records_read"], lead["delivery"], lead["marker"]) == (1, "delivered", "2026-01-01 00:00:00")
    assert lead["file"].endswith(".jsonl")
    assert (tag["records_read"], tag["file"], tag["delivery"], tag["marker"]) == (0, None, "none", None)


def test_no_volume_reports_skipped(env, stream):
    go(env, volume=None)
    assert of(stream, "run_started")[0]["delivery"] is False
    lead = next(e for e in of(stream, "model_done") if e["model"] == "crm.lead")
    assert lead["delivery"] == "skipped" and lead["marker"] is None


def test_upload_failure_is_model_done_failed_without_model_failed(env, stream):
    assert go(env, uploader=FakeUploader(fail_on=["crm_lead"])) == 1
    lead = next(e for e in of(stream, "model_done") if e["model"] == "crm.lead")
    assert lead["delivery"] == "failed" and lead["marker"] is None
    assert of(stream, "model_failed") == []
    assert of(stream, "run_finished")[0]["exit_code"] == 1


def test_retry_events(make_client, stream):
    client, _ = make_client([FakeResponse(503), FakeResponse(503), FakeResponse(200, [])])
    client.call("crm.lead", "search_read")
    retries = of(stream, "retry")
    assert len(retries) == 2
    assert set(retries[0]) == {"ts", "level", "event", "model", "method", "attempt", "reason", "wait_s"}
    assert [(r["attempt"], r["wait_s"], r["reason"]) for r in retries] == [(1, 1.0, "http_503"), (2, 2.0, "http_503")]


@pytest.mark.parametrize("reason,setup", [("missing", None), ("corrupt", "{bad")])
def test_state_reset_for_missing_and_corrupt(env, stream, reason, setup):
    state = env[2] / "state.json"
    if setup:
        state.write_text(setup)
    go(env, state=state)
    assert [e["reason"] for e in of(stream, "state_reset")] == [reason]


def test_state_reset_full_flag_on_readable_state(env, stream):
    state = env[2] / "state.json"
    state.write_text("{}")
    go(env, full=True, state=state)
    assert [e["reason"] for e in of(stream, "state_reset")] == ["full_flag"]


def test_no_state_reset_on_readable_state(env, stream):
    state = env[2] / "state.json"
    state.write_text("{}")
    go(env, state=state)
    assert of(stream, "state_reset") == []


def test_model_failed_event_has_exactly_the_contract_fields(env, stream):
    env[0].failures["crm.lead"] = [FakeResponse(503)] * 5
    assert go(env) == 1
    (failed,) = of(stream, "model_failed")
    assert set(failed) == {"ts", "level", "event", "model", "error", "attempts"}
    assert failed["model"] == "crm.lead" and failed["attempts"] == 5


def test_auth_failed_event_has_only_the_error_field(env, stream):
    env[0].failures["crm.lead"] = [FakeResponse(401)]
    assert go(env) == 2
    (auth,) = of(stream, "auth_failed")
    assert set(auth) == {"ts", "level", "event", "error"} and "credentials" in auth["error"]


# --- secrets (SC-006) -------------------------------------------------------------------------


def test_key_never_appears_in_any_scenario(env, stream, make_client):
    go(env)
    env[0].failures["crm.lead"] = [FakeResponse(503)] * 5
    go(env)
    env[0].failures["crm.lead"] = [FakeResponse(401, text=f"key {FAKE_API_KEY} rejected")]
    go(env)
    assert FAKE_API_KEY not in stream.getvalue()


def test_exception_text_never_contains_the_key(make_client):
    echo = requests.ConnectionError(f"http://odoo.test/?k={FAKE_API_KEY} Authorization: bearer {FAKE_API_KEY}")
    client, _ = make_client([echo] * 5)
    with pytest.raises(OdooRetriesExhausted) as info:
        client.call("m", "x")
    assert FAKE_API_KEY not in str(info.value) and FAKE_API_KEY not in repr(info.value)
    assert info.value.__cause__ is None

    client, _ = make_client([FakeResponse(401, text=f"bad {FAKE_API_KEY}")])
    with pytest.raises(OdooAuthError) as info:
        client.call("m", "x")
    assert FAKE_API_KEY not in str(info.value) and FAKE_API_KEY not in repr(info.value)


def test_error_detail_is_scrubbed(make_client):
    from odoo_client import OdooRequestError

    client, _ = make_client([FakeResponse(400, {"message": f"oops {FAKE_API_KEY}"})])
    with pytest.raises(OdooRequestError) as info:
        client.call("m", "x")
    assert FAKE_API_KEY not in str(info.value) and FAKE_API_KEY not in info.value.detail


def test_redacting_filter_catches_a_leak_in_a_logged_exception(stream):
    logger = logging.getLogger("odoo.extract")
    try:
        raise requests.ConnectionError(f"url?key={FAKE_API_KEY}")
    except requests.ConnectionError:
        logger.exception("unexpected")
    assert FAKE_API_KEY not in stream.getvalue() and "***" in stream.getvalue()
