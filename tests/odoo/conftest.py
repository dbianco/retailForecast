"""Test doubles for the Odoo extractor: no network, no Databricks, no real sleeping."""
from __future__ import annotations

import json

import pytest

from odoo_client import OdooClient, RetryPolicy

FAKE_API_KEY = "sk-test-LEAKCHECK-123"


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None, text=None):
        self.status_code = status
        self._body = body
        self.headers = headers or {}
        self.text = text if text is not None else json.dumps(body)

    def json(self):
        if self._body is None:
            raise ValueError("no JSON body")
        return self._body


class FakeSession:
    """Scripted ``requests.Session``: queued items are returned or raised in order; then ``responder`` takes over."""

    def __init__(self, script=None, responder=None):
        self.headers = {}
        self.script = list(script or [])
        self.responder = responder
        self.requests = []

    def post(self, url, json=None, timeout=None):
        self.requests.append({"url": url, "json": json, "timeout": timeout})
        if self.script:
            item = self.script.pop(0)
        elif self.responder:
            item = self.responder(url, json)
        else:
            raise AssertionError("FakeSession ran out of scripted responses")
        if isinstance(item, BaseException):
            raise item
        return item


class FakeUploader:
    def __init__(self, fail_on=()):
        self.calls = []
        self.fail_on = set(fail_on)  # substrings of the remote path

    def __call__(self, local_path, remote_path):
        if any(token in remote_path for token in self.fail_on):
            raise RuntimeError("upload refused")
        self.calls.append((str(local_path), remote_path))


def _matches(record, domain):
    """Evaluate the Odoo domain subset the extractor sends: leaves on write_date and id, | and &, implicit AND.
    Leaves on other fields (such as active) are ignored: the fake data has no such columns."""
    ops = {"=": lambda a, b: a == b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}

    def parse(i):
        tok = domain[i]
        if tok in ("|", "&"):
            left, i = parse(i + 1)
            right, i = parse(i)
            return (lambda r: left(r) or right(r)) if tok == "|" else (lambda r: left(r) and right(r)), i
        field, op, value = tok
        if field not in ("write_date", "id"):
            return (lambda r: True), i + 1
        return (lambda r: ops[op](r[field], value)), i + 1

    i, checks = 0, []
    while i < len(domain):
        check, i = parse(i)
        checks.append(check)
    return all(c(record) for c in checks)


class FakeOdoo:
    """Routes JSON-2 calls to in-memory records. ``failures[model]`` holds responses/exceptions to serve first."""

    def __init__(self, data=None, types=None):
        self.data = data or {}
        self.types = types or {}
        self.failures = {}

    def __call__(self, url, body):
        _, _, rest = url.partition("/json/2/")
        model, method = rest.split("/")
        queue = self.failures.get(model)
        if queue:
            return queue.pop(0)
        if method == "fields_get":
            return FakeResponse(200, {f: {"type": t} for f, t in self.types.get(model, {}).items()})
        domain = body.get("domain", [])
        rows = [r for r in self.data.get(model, []) if _matches(r, domain)]
        rows.sort(key=lambda r: (r["write_date"], r["id"]))
        offset, limit = body.get("offset", 0), body.get("limit", len(rows))
        return FakeResponse(200, rows[offset:offset + limit])


@pytest.fixture
def sleeps():
    return []


@pytest.fixture
def make_client(sleeps, monkeypatch):
    """Build an OdooClient over a FakeSession; sleeping is recorded, jitter is off, ``odoo/.env`` is not read."""
    monkeypatch.setattr("odoo_client._load_dotenv", lambda: None)

    def build(script=None, responder=None, policy=None):
        session = FakeSession(script, responder)
        client = OdooClient("http://odoo.test", "db", FAKE_API_KEY, session=session,
                            policy=policy or RetryPolicy(jitter=0), sleep=sleeps.append)
        return client, session

    return build
