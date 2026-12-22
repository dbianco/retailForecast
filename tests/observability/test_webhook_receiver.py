"""The mock receiver (F13, contracts/alert.md): answers, one log line per alert, no credential in any output."""
from __future__ import annotations

import base64
import http.client
import json
import threading
from http.server import ThreadingHTTPServer

import pytest

import webhook_receiver as receiver

PASSWORD = "pa55-secret"
AUTH = "Basic " + base64.b64encode(f"alertmanager:{PASSWORD}".encode()).decode()


def payload(*statuses) -> bytes:
    return json.dumps({"alerts": [{
        "status": status, "labels": {"alertname": "retail_stream_lag_exceeds_5m", "severity": "warning"},
        "annotations": {"value": "304.5"}, "startsAt": "2026-12-22T12:00:00Z", "endsAt": "2026-12-22T12:01:00Z",
    } for status in statuses]}).encode()


@pytest.fixture
def post(capsys):
    server = ThreadingHTTPServer(("127.0.0.1", 0), receiver.make_handler(PASSWORD))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def send(body=b"", authorization=AUTH, length=None, path="/alerts"):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        connection.putrequest("POST", path)
        if authorization:
            connection.putheader("Authorization", authorization)
        connection.putheader("Content-Length", str(len(body) if length is None else length))
        connection.endheaders()
        connection.send(body)
        status = connection.getresponse().status
        connection.close()
        out = capsys.readouterr()
        text = out.out + out.err
        assert PASSWORD not in text and AUTH.split()[1] not in text
        return status, [json.loads(line) for line in out.out.splitlines()]

    yield send
    server.shutdown()
    server.server_close()


def test_each_alert_is_one_log_line_with_the_fields(post):
    status, lines = post(payload("firing", "resolved"))

    assert status == 200
    assert [line.pop("status") for line in lines] == ["firing", "resolved"]
    assert lines[0].pop("received_at")
    assert lines[0] == {
        "alertname": "retail_stream_lag_exceeds_5m", "severity": "warning", "value": "304.5",
        "starts_at": "2026-12-22T12:00:00Z", "ends_at": "2026-12-22T12:01:00Z",
    }


@pytest.mark.parametrize("authorization", [None, "Basic " + base64.b64encode(b"alertmanager:wrong").decode(), "Bearer x"])
def test_missing_or_wrong_credentials_are_401_and_the_header_is_not_logged(post, authorization):
    status, lines = post(payload("firing"), authorization=authorization)

    assert status == 401
    assert [line["rejected"] for line in lines] == [401]
    assert not authorization or authorization.split()[-1] not in json.dumps(lines)


def test_a_body_over_1_mib_is_413_without_being_read(post):
    assert post(b"", length=1024 * 1024 + 1)[0] == 413


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"alerts": []}', b'{"alerts": [1]}', b'{"alerts": [{"labels": 1}]}'])
def test_anything_but_an_alertmanager_payload_is_400(post, body):
    assert post(body)[0] == 400


def test_another_path_is_404(post):
    assert post(payload("firing"), path="/other")[0] == 404


def test_it_refuses_to_start_without_a_password(monkeypatch, capsys):
    monkeypatch.delenv("WEBHOOK_PASSWORD", raising=False)

    assert receiver.main() == 2
    assert "WEBHOOK_PASSWORD" in capsys.readouterr().err
