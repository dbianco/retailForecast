"""The API key never appears in a log line, an exception or its args (US4-5, FR-017, SC-006; research R7)."""
from __future__ import annotations

import json
import logging

import pytest
import requests

import odoo_client
import odoo_extract
from odoo_client import OdooError

VOLUME = "/Volumes/test/raw"


def echo_body(key):
    return (400, {"message": f"Bad request; headers were Authorization: bearer {key} and key {key}",
                  "debug": f"Traceback ... {key}"})


def scenarios(key):
    return {
        "success": [],
        "retry": [503],
        "fail_fast": [401],
        "exhausted": [503] * 5,
        "echo": [echo_body(key)],
        "transport_echo": [requests.exceptions.SSLError(f"handshake failed for bearer {key} ({key})")],
    }


def all_strings(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from all_strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from all_strings(v)
    else:
        yield str(value)


# --- Client half (T045) ----------------------------------------------------------------------------


@pytest.mark.parametrize("name", list(scenarios("k")))
def test_secrets_client(odoo, make_client, caplog, fake_key, name):
    odoo.records["crm.lead"] = [{"id": 1, "name": "L"}]
    odoo.queue("crm.lead", "search_read", *scenarios(fake_key)[name])
    exc = None
    with caplog.at_level(logging.DEBUG, logger="odoo"):
        try:
            make_client().search_read("crm.lead")
        except OdooError as e:
            exc = e
    assert (exc is None) == (name in ("success", "retry"))
    for record in caplog.records:
        assert fake_key not in record.getMessage()
        for text in all_strings(getattr(record, "fields", {})):
            assert fake_key not in text
    if exc is not None:
        assert fake_key not in str(exc)
        assert fake_key not in repr(exc)
        assert all(fake_key not in str(a) for a in exc.args)
        assert fake_key not in str(exc.reason)
        assert exc.__cause__ is None
        assert "Traceback" not in str(exc)


def test_secrets_client_request_exception_chain_suppressed(odoo, make_client, fake_key):
    odoo.queue("crm.lead", "search_read", requests.exceptions.InvalidURL(f"bad {fake_key}"))
    with pytest.raises(OdooError) as ei:
        make_client().search_read("crm.lead")
    assert ei.value.__cause__ is None and ei.value.__suppress_context__ is True
    assert fake_key not in str(ei.value)


def test_secrets_redact_rules(fake_key):
    odoo_client.register_secret(fake_key)
    odoo_client.register_secret("")
    odoo_client.register_secret(None)
    assert odoo_client.redact(f"x {fake_key} y") == "x *** y"
    assert odoo_client.redact("Authorization: Bearer abc.def-123") == "Authorization: ***"
    assert odoo_client.redact("BEARER zzz and bearer yyy") == "*** and ***"
    assert odoo_client.redact("nothing secret") == "nothing secret"


# --- Extractor half (T046) -------------------------------------------------------------------------


@pytest.mark.parametrize("name", list(scenarios("k")))
def test_secrets_extract(odoo, uploader, run_extract, capsys, fake_key, name):
    odoo.records["crm.lead"] = [{"id": 1, "name": "L", "write_date": "2026-12-20 00:00:00"}]
    odoo.queue("crm.lead", "search_read", *scenarios(fake_key)[name])
    code = run_extract("--volume", VOLUME)
    assert code == (0 if name in ("success", "retry") else 1)
    captured = capsys.readouterr()
    assert captured.err.strip()
    assert fake_key not in captured.err
    assert fake_key not in captured.out


def test_secrets_formatter_masks_at_sink(capsys, fake_key):
    odoo_client.register_secret(fake_key)
    odoo_extract.configure_logging()
    logging.getLogger("odoo.extract").info("custom", extra={"fields": {"oops": fake_key,
                                                                     "header": "bearer abc123"}})
    err = capsys.readouterr().err
    assert fake_key not in err and "abc123" not in err
    line = json.loads(err)
    assert line["oops"] == "***" and line["header"] == "***"


def test_formatter_masks_before_json_escaping():
    secret = 'sample"key\\with\nnewline'
    odoo_client.register_secret(secret)
    record = logging.LogRecord("odoo", logging.ERROR, "", 1, "model_result", (), None)
    record.fields = {"error": secret, "nested": {"items": [secret, "Bearer dummy", 7]}}
    event = json.loads(odoo_extract.JsonLinesFormatter().format(record))
    assert event["error"] == "***"
    assert event["nested"]["items"] == ["***", "***", 7]
