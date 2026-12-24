"""The autouse fixtures keep tests away from odoo/.env, the network and real sleeps (US4-6, FR-019)."""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
import requests

import odoo_client


def test_isolation_env_file_redirected():
    real = Path(odoo_client.__file__).with_name(".env")
    assert odoo_client.ENV_FILE != real
    assert not odoo_client.ENV_FILE.exists()


def test_isolation_dotenv_not_read(make_client, monkeypatch, tmp_path, fake_key):
    # A real .env file, standing where the unpatched ENV_FILE would point (a stand-in odoo/ folder under tmp_path).
    standin = tmp_path / "odoo" / ".env"
    standin.parent.mkdir()
    standin.write_text("ODOO_API_KEY=should-not-be-read\nODOO_RETRY_ATTEMPTS=2\n")

    # With the autouse fixture in place, the file is not read: conftest key, default attempts.
    client = make_client()
    assert client.session.headers["Authorization"] == f"bearer {fake_key}"
    assert client.retry_policy["attempts"] == 5
    assert "ODOO_RETRY_ATTEMPTS" not in os.environ

    # Only inside this test, point ENV_FILE at the stand-in to show the loader would read it,
    # and that the process environment (the conftest key) still wins over the file.
    monkeypatch.setattr(odoo_client, "ENV_FILE", standin)
    client = make_client()
    assert client.retry_policy["attempts"] == 2
    assert client.session.headers["Authorization"] == f"bearer {fake_key}"
    assert "should-not-be-read" not in str(client.session.headers)


def test_isolation_unregistered_request_fails():
    with pytest.raises(requests.ConnectionError):
        requests.get("https://example.invalid/anything", timeout=1)


def test_isolation_client_without_simulated_odoo_fails(make_client):
    # No `odoo` fixture: nothing is registered, so even the client's request cannot leave the process.
    with pytest.raises(odoo_client.OdooError):
        make_client(retry_attempts=1).search_read("crm.lead")


def test_isolation_no_real_sleep(odoo, make_client, sleeps):
    odoo.queue("crm.lead", "search_read", *[503] * 4)
    started = time.monotonic()
    make_client(retry_base_seconds=10, retry_max_seconds=60).search_read("crm.lead")
    assert time.monotonic() - started < 1
    assert len(sleeps.waits) == 4 and sum(sleeps.waits) > 30
