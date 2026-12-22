"""Mock webhook receiver (F13, contracts/alert.md): logs one JSON line per Alertmanager alert. Standard library only.

The password comes from WEBHOOK_PASSWORD. Neither it nor the authorization header is ever logged.
"""
from __future__ import annotations

import base64
import datetime as dt
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USER = "alertmanager"
MAX_BODY_BYTES = 1024 * 1024
PORT = 8080


def log_line(**fields) -> None:
    print(json.dumps(fields), flush=True)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def notifications(body: bytes) -> list[dict]:
    """The log lines of an Alertmanager webhook payload; ValueError when the body is not one."""
    payload = json.loads(body)
    alerts = payload.get("alerts") if isinstance(payload, dict) else None
    if not isinstance(alerts, list) or not alerts:
        raise ValueError("no alerts")
    lines = []
    for alert in alerts:
        if not isinstance(alert, dict):
            raise ValueError("not an alert")
        labels = alert.get("labels") or {}
        annotations = alert.get("annotations") or {}
        if not isinstance(labels, dict) or not isinstance(annotations, dict):
            raise ValueError("labels and annotations must be objects")
        lines.append({
            "received_at": _now(),
            "alertname": labels.get("alertname"),
            "severity": labels.get("severity"),
            "status": alert.get("status"),
            "value": annotations.get("value"),
            "starts_at": alert.get("startsAt"),
            "ends_at": alert.get("endsAt"),
        })
    return lines


def make_handler(password: str):
    expected = b"Basic " + base64.b64encode(f"{USER}:{password}".encode())

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def do_POST(self):  # noqa: N802 - name fixed by BaseHTTPRequestHandler
            if self.path != "/alerts":
                return self._answer(404, "unknown path")
            given = (self.headers.get("Authorization") or "").encode("latin-1", "replace")
            if not hmac.compare_digest(given, expected):
                return self._answer(401, "missing or wrong credentials")
            try:
                length = int(self.headers.get("Content-Length") or "")
            except ValueError:
                return self._answer(400, "no usable Content-Length")
            if length > MAX_BODY_BYTES:
                return self._answer(413, "body too large")
            if length < 0:
                return self._answer(400, "no usable Content-Length")
            try:
                lines = notifications(self.rfile.read(length))
            except (ValueError, UnicodeDecodeError, RecursionError):
                return self._answer(400, "not an Alertmanager payload")
            for line in lines:
                log_line(**line)
            self._answer(200)

        def _answer(self, status: int, reason: str | None = None) -> None:
            if reason:
                log_line(received_at=_now(), rejected=status, reason=reason)
                self.close_connection = True  # the body may be unread
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format, *args):  # noqa: A002 - the default access log is replaced by the lines above
            pass

    return Handler


def main() -> int:
    password = os.environ.get("WEBHOOK_PASSWORD") or ""
    if not password:
        print("WEBHOOK_PASSWORD is not set", file=sys.stderr)
        return 2
    ThreadingHTTPServer(("0.0.0.0", PORT), make_handler(password)).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
