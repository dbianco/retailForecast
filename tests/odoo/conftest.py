"""Offline fixtures for the Odoo extractor tests (research R11, R12; quickstart US4-6).

Every test here runs against a simulated Odoo JSON-2 API (`responses`) and a fake volume
uploader. No network, no real Odoo or Databricks, no `odoo/.env`, no real sleeps.
"""
from __future__ import annotations

import functools
import json
import logging
import os
import random
import re
import types
from pathlib import Path

import pytest
import responses

import odoo_client
import odoo_extract

ODOO_URL = "http://odoo.test"
ODOO_DB = "test_db"
FAKE_KEY = "sk-test-SECRET-7f3a9c2e5b1d4f60"
RETRY_VARS = ("ODOO_RETRY_ATTEMPTS", "ODOO_RETRY_BASE_SECONDS", "ODOO_RETRY_MAX_SECONDS", "ODOO_TIMEOUT_SECONDS")

# Field types the simulated fields_get returns; anything not listed is "char".
FIELD_TYPES = {
    "partner_id": "many2one", "team_id": "many2one", "user_id": "many2one", "stage_id": "many2one",
    "lost_reason_id": "many2one", "country_id": "many2one",
    "tag_ids": "many2many", "category_id": "many2many",
    "active": "boolean", "is_won": "boolean",
    "expected_revenue": "monetary", "probability": "float", "sequence": "integer",
}

_ENDPOINT = re.compile(rf"^{re.escape(ODOO_URL)}/json/2/(?P<model>[^/]+)/(?P<method>[^/?]+)$")


def odoo_endpoint(model: str, method: str) -> str:
    return f"{ODOO_URL}/json/2/{model}/{method}"


class FakeOdoo:
    """A simulated Odoo JSON-2 server behind `responses`.

    - `records[model]` holds raw Odoo records; `search_read` honours `limit`, `offset` and a
      `["write_date", ">=", w]` domain term.
    - `fields_get` is answered for every model in MODELS.
    - `queue(model, method, *outcomes)` makes the next requests to that endpoint return the given
      outcomes in order before the normal behaviour: an int status, a (status, body[, headers])
      tuple, a dict/list JSON body (200) or an exception instance (raised by `requests`).
    - `requests` lists every request as (model, method, json_body); the body holds `domain` and `context`.
    - F3: `search` answers ids filtered by the request `domain` (`active in [...]`, `is_company = True`),
      sorted by `order = "id asc"`, sliced by `offset` and `limit`; `search_count` answers the scoped
      count. `seed_ids(model, ids, archived=..., companies=...)` seeds such records. Queued outcomes still
      take precedence per call, so a test can fail one page or return a wrong count.
    """

    def __init__(self):
        self.records: dict[str, list[dict]] = {m: [] for m in odoo_extract.MODELS}
        self.outcomes: dict[tuple[str, str], list] = {}
        self.requests: list[tuple[str, str, dict]] = []

    def queue(self, model, method, *outcomes):
        self.outcomes.setdefault((model, method), []).extend(outcomes)

    def seed_ids(self, model, ids, archived=(), companies=None):
        """Add one minimal record per id; ids in `archived` get active=False.

        For res.partner, `companies` (default: every id) get is_company=True and the rest False.
        """
        archived = set(archived)
        companies = set(ids) if companies is None else set(companies)
        for i in ids:
            rec = {"id": i, "name": f"{model} {i}", "active": i not in archived}
            if model == "res.partner":
                rec["is_company"] = i in companies
            self.records.setdefault(model, []).append(rec)

    @staticmethod
    def _matches(record, domain):
        for term in domain or []:
            if not isinstance(term, list) or len(term) != 3:
                continue
            field, op, value = term
            if field == "write_date":
                continue  # handled by search_read only
            actual = record.get(field, True if field == "active" else False)
            if op == "in" and actual not in value:
                return False
            if op == "=" and actual != value:
                return False
        return True

    def _search(self, model, body):
        rows = [r for r in self.records.get(model, []) if self._matches(r, body.get("domain"))]
        ids = [r["id"] for r in rows]
        if body.get("order") == "id asc":
            ids.sort()
        offset, limit = body.get("offset", 0), body.get("limit")
        return ids[offset:offset + limit] if limit else ids[offset:]

    def calls(self, model=None, method=None):
        return [r for r in self.requests if (model is None or r[0] == model) and (method is None or r[1] == method)]

    def __call__(self, request):
        m = _ENDPOINT.match(request.url)
        model, method = m["model"], m["method"]
        body = json.loads(request.body) if request.body else {}
        self.requests.append((model, method, body))
        queued = self.outcomes.get((model, method))
        if queued:
            return self._render(queued.pop(0))
        if method == "fields_get":
            fields = odoo_extract.MODELS.get(model, ([], []))[1]
            return 200, {}, json.dumps({f: {"type": FIELD_TYPES.get(f, "char")} for f in fields})
        if method == "search_read":
            rows = list(self.records.get(model, []))
            for term in body.get("domain", []):
                if term[:2] == ["write_date", ">="]:
                    rows = [r for r in rows if r.get("write_date") and r["write_date"] >= term[2]]
            offset, limit = body.get("offset", 0), body.get("limit")
            rows = rows[offset:offset + limit] if limit else rows[offset:]
            return 200, {}, json.dumps(rows)
        if method == "search_count":
            if "domain" in body:
                return 200, {}, json.dumps(len(self._search(model, {"domain": body["domain"]})))
            return 200, {}, json.dumps(len(self.records.get(model, [])))
        if method == "search":
            return 200, {}, json.dumps(self._search(model, body))
        if method == "create":
            return 200, {}, json.dumps(list(range(1, len(body.get("vals_list", [])) + 1)))
        return 404, {}, json.dumps({"message": f"unknown method {method}"})

    @staticmethod
    def _render(outcome):
        if isinstance(outcome, BaseException):
            return outcome
        if isinstance(outcome, int):
            return outcome, {}, json.dumps({"message": f"simulated {outcome}"})
        if isinstance(outcome, tuple):
            status, body, *rest = outcome
            headers = rest[0] if rest else {}
            text = body if isinstance(body, str) else json.dumps(body)
            return status, headers, text
        return 200, {}, json.dumps(outcome)


class FakeUploader:
    """Records (local_path, relative_path); can fail on a named model.

    `fail_on` matches F2 extract paths (`odoo/<model_folder>/...`), F3 snapshot paths
    (`odoo_reconcile/snapshots/<model_folder>/...`) and, with `fail_on = "approvals"`, approval files.
    `odoo_requests_at_upload` holds the number of Odoo requests made before each upload.
    """

    def __init__(self):
        self.uploads: list[tuple[Path, str]] = []
        self.volumes: list[str] = []
        self.overwrite: list[bool] = []  # the overwrite flag of each make_uploader call
        self.fail_on: str | None = None
        self.exception: BaseException = RuntimeError("simulated upload failure")
        self.odoo_requests_at_creation: int | None = None
        self.odoo_requests_at_upload: list[int] = []
        self._odoo: FakeOdoo | None = None

    def factory(self, odoo: FakeOdoo):
        self._odoo = odoo

        def make_uploader(volume, overwrite=True):
            self.volumes.append(volume)
            self.overwrite.append(overwrite)
            self.odoo_requests_at_creation = len(odoo.requests)
            return self.upload
        return make_uploader

    def upload(self, local, rel):
        if self.fail_on:
            folder = self.fail_on.replace(".", "_")
            if rel.startswith((f"odoo/{folder}/", f"odoo_reconcile/snapshots/{folder}/", f"odoo_reconcile/{folder}/")):
                raise self.exception
        if self._odoo is not None:
            self.odoo_requests_at_upload.append(len(self._odoo.requests))
        self.uploads.append((Path(local), rel))

    def models(self):
        return [rel.split("/")[1] for _, rel in self.uploads]


class FakeClock:
    """Stands in for time.monotonic: advances `step` seconds per Odoo request seen (research R13)."""

    def __init__(self, odoo: FakeOdoo, step: float = 2.0):
        self.odoo, self.step, self.start = odoo, step, 1000.0

    def __call__(self):
        return self.start + self.step * len(self.odoo.requests)


class SleepRecorder:
    """Stands in for time.sleep: records each wait, never sleeps."""

    def __init__(self):
        self.waits: list[float] = []

    def __call__(self, seconds):
        self.waits.append(seconds)


@pytest.fixture(autouse=True)
def odoo_env(monkeypatch, tmp_path):
    """Known fake configuration; the real odoo/.env is never read; secret registry is clean.

    The whole environment is restored afterwards, because the client's dotenv loader writes
    into os.environ directly.
    """
    saved_env = dict(os.environ)
    monkeypatch.setenv("ODOO_URL", ODOO_URL)
    monkeypatch.setenv("ODOO_DB", ODOO_DB)
    monkeypatch.setenv("ODOO_API_KEY", FAKE_KEY)
    for var in RETRY_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(odoo_client, "ENV_FILE", tmp_path / "no-such-dir" / ".env")
    odoo_client._SECRETS.clear()
    yield
    odoo_client._SECRETS.clear()
    os.environ.clear()
    os.environ.update(saved_env)


@pytest.fixture(autouse=True)
def mocked_http():
    """Activate `responses`: any request that is not registered raises requests.ConnectionError."""
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps


@pytest.fixture
def odoo(mocked_http):
    fake = FakeOdoo()
    mocked_http.add_callback(responses.POST, _ENDPOINT, callback=fake)
    return fake


@pytest.fixture
def fake_clock(monkeypatch, odoo):
    """odoo_extract's time.monotonic advances 2 s per Odoo request (SC-003 budget test, research R13)."""
    clock = FakeClock(odoo)
    monkeypatch.setattr(odoo_extract, "time", types.SimpleNamespace(monotonic=clock))
    return clock


@pytest.fixture
def register_odoo(odoo):
    """register_odoo(model, method, *responses_or_exceptions): ordered outcomes for one endpoint."""
    return odoo.queue


class RecordList(logging.Handler):
    """Collects every record that reaches the "odoo" logger, whatever its propagate setting."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record):
        self.records.append(record)

    def events(self, name=None):
        return [r for r in self.records if name is None or r.getMessage() == name]


@pytest.fixture(autouse=True)
def reset_odoo_logger():
    """Undo configure_logging() after each test so caplog and other tests see a clean "odoo" logger."""
    logger = logging.getLogger("odoo")
    saved = (list(logger.handlers), logger.propagate, logger.level)
    yield
    logger.handlers[:] = saved[0]
    logger.propagate, logger.level = saved[1], saved[2]


@pytest.fixture
def odoo_log():
    """Records of the "odoo" logger namespace (odoo.client and odoo.extract), at DEBUG level."""
    handler = RecordList()
    logger = logging.getLogger("odoo")
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    yield handler
    logger.removeHandler(handler)
    logger.setLevel(level)


@pytest.fixture
def sleeps():
    """Recording replacement for time.sleep: a list of waits, no real sleep."""
    return SleepRecorder()


@pytest.fixture
def rng():
    """Seeded jitter source."""
    return random.Random(1234)


@pytest.fixture(autouse=True)
def client_seams(monkeypatch, sleeps, rng):
    """Every OdooClient built inside odoo_extract.main gets the recording sleep and seeded rng."""
    monkeypatch.setattr(odoo_extract, "OdooClient", functools.partial(odoo_client.OdooClient, sleep=sleeps, rng=rng))


@pytest.fixture
def make_client(sleeps, rng):
    """make_client(**kw): an OdooClient with the recording sleep and seeded rng."""
    def make(**kw):
        kw.setdefault("sleep", sleeps)
        kw.setdefault("rng", rng)
        return odoo_client.OdooClient(**kw)
    return make


@pytest.fixture
def uploader(monkeypatch, odoo):
    fake = FakeUploader()
    monkeypatch.setattr(odoo_extract, "make_uploader", fake.factory(odoo))
    return fake


@pytest.fixture
def paths(tmp_path):
    class P:
        out = tmp_path / "out"
        state = tmp_path / "state" / "extract_state.json"
    P.state.parent.mkdir()
    return P


@pytest.fixture
def run_extract(paths, odoo):
    """Call odoo_extract.main with --out and --state under tmp_path; returns the exit code."""
    def run(*args):
        return odoo_extract.main(["--out", str(paths.out), "--state", str(paths.state), *args])
    return run


def _make_rows(n, start=0, day="2026-12-20"):
    return [{"id": i, "name": f"r{i}", "write_date": f"{day} {i // 3600 % 24:02d}:{i // 60 % 60:02d}:{i % 60:02d}"}
            for i in range(start, start + n)]


@pytest.fixture
def make_rows():
    """make_rows(n, start=0, day=...): n crm.tag-like rows with increasing write_date values."""
    return _make_rows


@pytest.fixture
def fake_key():
    return FAKE_KEY


@pytest.fixture
def endpoint():
    """endpoint(model, method) -> the simulated JSON-2 URL."""
    return odoo_endpoint
