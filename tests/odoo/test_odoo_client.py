"""Tests for odoo/odoo_client.py retries, fail-fast and configuration (US2; data-model.md §5).

Test names carry the quickstart.md §2 keywords so `pytest -k <keyword>` finds them.
"""
from __future__ import annotations

import logging
import random
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import pytest
import requests

import odoo_client
from odoo_client import OdooAuthError, OdooConfigError, OdooRequestError, OdooRetryExhausted


def retry_records(caplog):
    return [r for r in caplog.records if r.name == "odoo.client" and r.getMessage() == "odoo_retry"]


def expected_waits(n, base=1.0, cap=30.0, seed=1234):
    r = random.Random(seed)
    return [min(cap, base * 2 ** (i - 1)) * r.uniform(0.5, 1.0) for i in range(1, n + 1)]


# --- US2-1 -----------------------------------------------------------------------------------------


def test_two_503_then_success(odoo, make_client, sleeps, caplog):
    odoo.records["crm.tag"] = [{"id": 1, "name": "a"}]
    odoo.queue("crm.tag", "search_read", 503, 503)
    with caplog.at_level(logging.WARNING, logger="odoo.client"):
        result = make_client().search_read("crm.tag", [], ["name"], limit=10, offset=0)
    assert result == [{"id": 1, "name": "a"}]
    assert len(odoo.calls("crm.tag", "search_read")) == 3
    recs = retry_records(caplog)
    assert [r.fields["attempt"] for r in recs] == [1, 2]
    for r in recs:
        assert r.levelname == "WARNING"
        assert r.fields["model"] == "crm.tag"
        assert r.fields["operation"] == "search_read"
        assert r.fields["reason"] == "http_503"
        assert r.fields["max_attempts"] == 5
        assert r.fields["retry_after_s"] is None
    assert [r.fields["wait_s"] for r in recs] == [round(w, 3) for w in sleeps.waits]
    assert len(sleeps.waits) == 2


# --- US2-2 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("outcome,reason", [
    (requests.Timeout("read timed out"), "timeout"),
    (requests.ConnectTimeout("connect timed out"), "timeout"),
    (requests.ConnectionError("refused"), "connection_error"),
    (requests.exceptions.ChunkedEncodingError("broken"), "connection_error"),
    (429, "http_429"),
    (500, "http_500"),
    (502, "http_502"),
    (503, "http_503"),
])
def test_retried_reasons(odoo, make_client, sleeps, caplog, outcome, reason):
    odoo.queue("crm.tag", "search_read", outcome)
    with caplog.at_level(logging.WARNING, logger="odoo.client"):
        assert make_client().search_read("crm.tag") == []
    assert len(odoo.calls("crm.tag", "search_read")) == 2
    recs = retry_records(caplog)
    assert len(recs) == 1
    assert recs[0].fields["reason"] == reason
    assert len(sleeps.waits) == 1


def test_backoff_grows(odoo, make_client, sleeps):
    odoo.queue("crm.tag", "search_read", 503, 503, 503, 503)
    assert make_client().search_read("crm.tag") == []
    assert sleeps.waits == pytest.approx(expected_waits(4))
    for n, w in enumerate(sleeps.waits, start=1):
        nominal = 2 ** (n - 1)
        assert 0.5 * nominal <= w <= nominal
    assert sleeps.waits == sorted(sleeps.waits)


def test_backoff_grows_capped_at_max(odoo, make_client, sleeps):
    odoo.queue("crm.tag", "search_read", 503, 503, 503)
    make_client(retry_base_seconds=4, retry_max_seconds=6).search_read("crm.tag")
    assert sleeps.waits == pytest.approx(expected_waits(3, base=4, cap=6))
    assert all(w <= 6 for w in sleeps.waits)


# --- US2-3: Retry-After ----------------------------------------------------------------------------


def _retry_after(odoo, make_client, sleeps, caplog, value):
    odoo.queue("crm.tag", "search_read", (429, {"message": "slow down"}, {"Retry-After": value}))
    with caplog.at_level(logging.WARNING, logger="odoo.client"):
        make_client().search_read("crm.tag")
    (rec,) = retry_records(caplog)
    return sleeps.waits[0], rec.fields


def test_retry_after_seconds(odoo, make_client, sleeps, caplog):
    wait, fields = _retry_after(odoo, make_client, sleeps, caplog, "7")
    assert wait >= 7 and wait == pytest.approx(7)
    assert fields["retry_after_s"] == 7
    assert fields["reason"] == "http_429"


def test_retry_after_http_date(odoo, make_client, sleeps, caplog):
    when = datetime.now(timezone.utc) + timedelta(seconds=20)
    wait, fields = _retry_after(odoo, make_client, sleeps, caplog, format_datetime(when, usegmt=True))
    assert 17 <= wait <= 20.5
    assert 17 <= fields["retry_after_s"] <= 20.5


@pytest.mark.parametrize("value", ["abc", "-5", "", format_datetime(datetime(2000, 1, 1, tzinfo=timezone.utc), usegmt=True)])
def test_retry_after_invalid_falls_back(odoo, make_client, sleeps, caplog, value):
    wait, fields = _retry_after(odoo, make_client, sleeps, caplog, value)
    assert wait == pytest.approx(expected_waits(1)[0])
    assert fields["retry_after_s"] is None


def test_retry_after_capped_at_max(odoo, make_client, sleeps, caplog):
    wait, fields = _retry_after(odoo, make_client, sleeps, caplog, "9999")
    assert wait == 30
    assert fields["retry_after_s"] == 9999
    assert fields["wait_s"] == 30


def test_retry_after_parse_helper():
    parse = odoo_client._parse_retry_after
    assert parse(None) is None
    assert parse("1.5") == 1.5
    assert parse("0") == 0
    assert parse("nan") is None
    assert parse("inf") is None
    assert parse("Mon, 32 Foo 2026") is None


# --- US2-4 / US2-5 / US2-6 -------------------------------------------------------------------------


@pytest.mark.parametrize("status", [401, 403])
def test_auth_fails_fast(odoo, make_client, sleeps, status):
    odoo.queue("crm.lead", "fields_get", status)
    with pytest.raises(OdooAuthError) as ei:
        make_client().fields_get("crm.lead")
    assert len(odoo.requests) == 1
    assert sleeps.waits == []
    msg = str(ei.value)
    assert "API key was rejected or lacks access" in msg
    assert "crm.lead.fields_get" in msg and str(status) in msg
    assert ei.value.status == status and ei.value.model == "crm.lead" and ei.value.method == "fields_get"
    assert isinstance(ei.value, RuntimeError)


@pytest.mark.parametrize("outcome,needle", [
    ((400, {"message": "Invalid field 'foo'", "debug": "Traceback SECRET-DEBUG"}), "(400)"),
    ((404, {"message": "not found"}), "(404)"),
    ((200, "<html>not json</html>"), "non-JSON"),
    (requests.exceptions.SSLError("bad cert"), "ssl_error"),
    (requests.exceptions.InvalidURL("bad url"), "invalid_url"),
    (requests.exceptions.TooManyRedirects("loop"), "request_error"),
])
def test_permanent_not_retried(odoo, make_client, sleeps, outcome, needle):
    odoo.queue("crm.lead", "search_read", outcome)
    with pytest.raises(OdooRequestError) as ei:
        make_client().search_read("crm.lead")
    assert len(odoo.requests) == 1
    assert sleeps.waits == []
    msg = str(ei.value)
    assert "crm.lead.search_read" in msg and needle in msg
    assert "SECRET-DEBUG" not in msg
    assert type(ei.value) is OdooRequestError


def test_permanent_message_truncated(odoo, make_client):
    odoo.queue("crm.lead", "search_read", (400, {"message": "x" * 2000}))
    with pytest.raises(OdooRequestError) as ei:
        make_client().search_read("crm.lead")
    assert "x" * 500 in str(ei.value) and "x" * 501 not in str(ei.value)


@pytest.mark.parametrize("body", ["private trace", ["private trace"], {"debug": "private trace"},
                                  {"message": {"debug": "private trace"}}])
def test_permanent_error_without_safe_message(odoo, make_client, body):
    odoo.queue("crm.lead", "search_read", (400, body))
    with pytest.raises(OdooRequestError, match="No error message provided") as exc:
        make_client().search_read("crm.lead")
    assert "private trace" not in str(exc.value)


def test_default_cap_respects_configured_base(make_client):
    with pytest.raises(OdooConfigError, match="ODOO_RETRY_MAX_SECONDS"):
        make_client(retry_base_seconds=31)


def test_exhausted(odoo, make_client, sleeps):
    odoo.queue("crm.lead", "search_read", *[503] * 5)
    with pytest.raises(OdooRetryExhausted) as ei:
        make_client().search_read("crm.lead")
    assert len(odoo.requests) == 5
    assert len(sleeps.waits) == 4
    msg = str(ei.value)
    assert "after 5 attempts" in msg and "http_503" in msg and "crm.lead.search_read" in msg
    assert ei.value.reason == "http_503" and ei.value.status == 503


def test_exhausted_on_timeouts(odoo, make_client):
    odoo.queue("crm.lead", "search_read", *[requests.Timeout("t")] * 5)
    with pytest.raises(OdooRetryExhausted, match="last error: timeout"):
        make_client().search_read("crm.lead")
    assert len(odoo.requests) == 5


# --- FR-012 and the retry flag ---------------------------------------------------------------------


def test_write_not_retried(odoo, make_client, sleeps):
    odoo.queue("crm.lead", "create", 503)
    with pytest.raises(OdooRequestError) as ei:
        make_client().create("crm.lead", [{"name": "x"}])
    assert type(ei.value) is OdooRequestError
    assert len(odoo.requests) == 1
    assert sleeps.waits == []


def test_write_not_retried_on_timeout(odoo, make_client):
    odoo.queue("crm.lead", "create", requests.Timeout("t"))
    with pytest.raises(OdooRequestError, match="timeout"):
        make_client().create("crm.lead", [{"name": "x"}])
    assert len(odoo.requests) == 1


def test_retry_false_on_read_not_retried(odoo, make_client):
    odoo.queue("crm.lead", "search_read", 503)
    with pytest.raises(OdooRequestError):
        make_client().call("crm.lead", "search_read", retry=False, domain=[])
    assert len(odoo.requests) == 1


def test_retry_true_on_write_raises_before_request(odoo, make_client):
    with pytest.raises(ValueError, match="retry=True is only allowed for read methods"):
        make_client().call("crm.lead", "create", retry=True, vals_list=[])
    assert odoo.requests == []


def test_retry_true_on_read_same_as_none(odoo, make_client):
    odoo.queue("crm.lead", "search_read", 503)
    assert make_client().call("crm.lead", "search_read", retry=True, domain=[]) == []
    assert len(odoo.requests) == 2


def test_retry_policy_defaults(make_client):
    assert make_client().retry_policy == {"attempts": 5, "base_seconds": 1.0, "max_seconds": 30.0,
                                          "timeout_seconds": 120.0}


# --- FR-008: configuration -------------------------------------------------------------------------


def test_env_override_attempts(odoo, make_client, monkeypatch):
    monkeypatch.setenv("ODOO_RETRY_ATTEMPTS", "2")
    odoo.queue("crm.lead", "search_read", *[503] * 5)
    with pytest.raises(OdooRetryExhausted, match="after 2 attempts"):
        make_client().search_read("crm.lead")
    assert len(odoo.requests) == 2


def test_env_override_all_values(make_client, monkeypatch):
    monkeypatch.setenv("ODOO_RETRY_ATTEMPTS", "3")
    monkeypatch.setenv("ODOO_RETRY_BASE_SECONDS", "0")
    monkeypatch.setenv("ODOO_RETRY_MAX_SECONDS", "2.5")
    monkeypatch.setenv("ODOO_TIMEOUT_SECONDS", "7.5")
    client = make_client()
    assert client.retry_policy == {"attempts": 3, "base_seconds": 0.0, "max_seconds": 2.5, "timeout_seconds": 7.5}
    assert client.timeout == 7.5


def test_env_override_constructor_wins(odoo, make_client, monkeypatch):
    monkeypatch.setenv("ODOO_RETRY_ATTEMPTS", "2")
    monkeypatch.setenv("ODOO_TIMEOUT_SECONDS", "9")
    odoo.queue("crm.lead", "search_read", *[503] * 5)
    client = make_client(retry_attempts=3, timeout=4)
    assert client.retry_policy["attempts"] == 3 and client.retry_policy["timeout_seconds"] == 4
    with pytest.raises(OdooRetryExhausted, match="after 3 attempts"):
        client.search_read("crm.lead")
    assert len(odoo.requests) == 3


def test_env_override_from_dotenv(make_client, monkeypatch, tmp_path):
    env = tmp_path / "dot.env"
    env.write_text("# comment\nODOO_RETRY_ATTEMPTS=4\n\n")
    monkeypatch.setattr(odoo_client, "ENV_FILE", env)
    assert make_client().retry_policy["attempts"] == 4


@pytest.mark.parametrize("var,value", [
    ("ODOO_RETRY_ATTEMPTS", "0"), ("ODOO_RETRY_ATTEMPTS", "-1"), ("ODOO_RETRY_ATTEMPTS", "abc"),
    ("ODOO_RETRY_ATTEMPTS", "1.5"),
    ("ODOO_RETRY_BASE_SECONDS", "-0.1"), ("ODOO_RETRY_BASE_SECONDS", "x"), ("ODOO_RETRY_BASE_SECONDS", "nan"),
    ("ODOO_RETRY_MAX_SECONDS", "0.5"), ("ODOO_RETRY_MAX_SECONDS", "x"),
    ("ODOO_TIMEOUT_SECONDS", "0"), ("ODOO_TIMEOUT_SECONDS", "-3"), ("ODOO_TIMEOUT_SECONDS", "x"),
    ("ODOO_TIMEOUT_SECONDS", "inf"),
])
def test_invalid_config(odoo, make_client, monkeypatch, var, value):
    monkeypatch.setenv(var, value)
    with pytest.raises(OdooConfigError) as ei:
        make_client()
    assert var in str(ei.value)
    assert repr(value) in str(ei.value)
    assert odoo.requests == []


def test_invalid_config_max_below_base(make_client, monkeypatch):
    monkeypatch.setenv("ODOO_RETRY_BASE_SECONDS", "5")
    monkeypatch.setenv("ODOO_RETRY_MAX_SECONDS", "2")
    with pytest.raises(OdooConfigError, match="ODOO_RETRY_MAX_SECONDS must be a number >= 5"):
        make_client()


@pytest.mark.parametrize("kw", [{"retry_attempts": 0}, {"retry_base_seconds": -1}, {"timeout": 0},
                                {"retry_attempts": True}])
def test_invalid_config_constructor(make_client, kw):
    with pytest.raises(OdooConfigError):
        make_client(**kw)


def test_missing_key_exits(make_client, monkeypatch):
    monkeypatch.delenv("ODOO_API_KEY")
    with pytest.raises(SystemExit, match="Set ODOO_API_KEY"):
        make_client()


# --- Extra branches (T048) -------------------------------------------------------------------------


def test_retry_after_naive_http_date_is_utc():
    future = datetime.now(timezone.utc) + timedelta(seconds=60)
    naive = future.strftime("%a, %d %b %Y %H:%M:%S -0000")  # "-0000" parses to a naive datetime
    assert 55 <= odoo_client._parse_retry_after(naive) <= 61


def test_invalid_config_constructor_float_attempts(make_client):
    with pytest.raises(OdooConfigError, match=r"retry_attempts \(ODOO_RETRY_ATTEMPTS\) must be an integer >= 1"):
        make_client(retry_attempts=2.5)
    assert make_client(retry_attempts=3.0).retry_policy["attempts"] == 3
