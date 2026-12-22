import pytest
import requests
from conftest import FakeResponse

from odoo_client import OdooAuthError, OdooRequestError, OdooRetriesExhausted, RetryPolicy

OK = FakeResponse(200, [{"id": 1}])


def test_two_503_then_success_waits_1s_and_2s(make_client, sleeps):
    client, session = make_client([FakeResponse(503, text="busy"), FakeResponse(503, text="busy"), OK])
    assert client.call("crm.lead", "search_read") == [{"id": 1}]
    assert sleeps == [1.0, 2.0]
    assert len(session.requests) == 3


@pytest.mark.parametrize("failure", [
    requests.Timeout("slow"), requests.ConnectionError("down"),
    FakeResponse(429, text="slow down"), FakeResponse(500, text="oops"),
])
def test_transient_failures_are_retried(make_client, sleeps, failure):
    client, session = make_client([failure, OK])
    assert client.call("m", "x") == [{"id": 1}]
    assert sleeps == [1.0] and len(session.requests) == 2


def test_retry_after_seconds_is_used_and_capped(make_client, sleeps):
    client, _ = make_client([
        FakeResponse(429, headers={"Retry-After": "7"}), FakeResponse(503, headers={"Retry-After": "999"}), OK])
    client.call("m", "x")
    assert sleeps == [7.0, 30.0]


def test_retry_after_http_date_falls_back_to_backoff(make_client, sleeps):
    client, _ = make_client([FakeResponse(503, headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}), OK])
    client.call("m", "x")
    assert sleeps == [1.0]


def test_backoff_is_capped_at_max_delay(make_client, sleeps):
    policy = RetryPolicy(max_attempts=7, base_delay=10, max_delay=25, jitter=0)
    client, _ = make_client([FakeResponse(503)] * 6 + [OK], policy=policy)
    client.call("m", "x")
    assert sleeps == [10, 20, 25, 25, 25, 25]


def test_jitter_adds_at_most_its_share():
    policy = RetryPolicy(jitter=0.1)
    for _ in range(50):
        assert 1.0 <= policy.wait_for(1) <= 1.1


def test_jitter_never_pushes_wait_above_max_delay():
    # With jitter > 0 and an attempt whose raw backoff is at or above max_delay,
    # the cap must still hold (--max-wait is an absolute ceiling per contracts/cli.md).
    policy = RetryPolicy(base_delay=10, factor=2, max_delay=30, jitter=0.5)
    for attempt in range(1, 8):
        for _ in range(50):
            assert policy.wait_for(attempt) <= 30


def test_exhausted_retries_report_attempts_and_reason(make_client, sleeps):
    client, session = make_client([FakeResponse(503)] * 5)
    with pytest.raises(OdooRetriesExhausted) as info:
        client.call("crm.lead", "search_read")
    assert info.value.attempts == 5 and info.value.reason == "http_503"
    assert len(session.requests) == 5 and len(sleeps) == 4


def test_401_fails_at_once_as_credentials(make_client, sleeps):
    client, session = make_client([FakeResponse(401, text="denied")])
    with pytest.raises(OdooAuthError, match="credentials.*ODOO_API_KEY"):
        client.call("m", "x")
    assert len(session.requests) == 1 and sleeps == []


def test_403_fails_at_once_as_refused_with_odoo_detail(make_client, sleeps):
    client, session = make_client([FakeResponse(403, text="access rule prevents update")])
    with pytest.raises(OdooAuthError, match="refused the request.*access rule"):
        client.call("m", "x")
    assert len(session.requests) == 1 and sleeps == []


@pytest.mark.parametrize("status", [400, 404])
def test_other_4xx_fail_at_once_with_truncated_detail(make_client, status):
    client, session = make_client([FakeResponse(status, {"message": "x" * 900})])
    with pytest.raises(OdooRequestError) as info:
        client.call("m", "x")
    assert info.value.status == status and len(info.value.detail) == 500
    assert len(session.requests) == 1


def test_request_error_without_json_body_uses_text(make_client):
    client, _ = make_client([FakeResponse(400, text="plain text")])
    with pytest.raises(OdooRequestError, match="plain text"):
        client.call("m", "x")


def test_200_with_non_json_body_raises_request_error(make_client):
    client, _ = make_client([FakeResponse(200, text="<html>upstream</html>")])
    with pytest.raises(OdooRequestError) as info:
        client.call("m", "x")
    assert "non-JSON response" in str(info.value)
    assert info.value.status == 200


def test_create_is_never_retried(make_client, sleeps):
    client, session = make_client([FakeResponse(503), OK])
    with pytest.raises(OdooRetriesExhausted) as info:
        client.create("crm.lead", [{"name": "x"}])
    assert info.value.attempts == 1 and len(session.requests) == 1 and sleeps == []


def test_search_read_and_fields_get_use_the_call_path(make_client):
    client, session = make_client([OK, OK])
    client.search_read("crm.lead", [["a", "=", 1]], ["name"], limit=5)
    client.fields_get("crm.lead")
    assert session.requests[0]["json"] == {"domain": [["a", "=", 1]], "fields": ["name"], "limit": 5}
    assert session.requests[1]["url"].endswith("/json/2/crm.lead/fields_get")


def test_repr_hides_the_key(make_client):
    client, _ = make_client()
    assert "LEAKCHECK" not in repr(client)


def test_write_sends_ids_and_vals_and_is_retried(make_client, sleeps):
    client, session = make_client([FakeResponse(503), FakeResponse(200, True)])
    assert client.write("res.partner", [7], {"category_id": [[4, 2]]}) is True
    assert sleeps == [1.0]
    assert session.requests[-1]["url"].endswith("/json/2/res.partner/write")
    assert session.requests[-1]["json"] == {"ids": [7], "vals": {"category_id": [[4, 2]]}}


@pytest.mark.parametrize("status", [401, 403])
def test_auth_errors_carry_the_status(make_client, status):
    client, _ = make_client([FakeResponse(status, text="denied")])
    with pytest.raises(OdooAuthError) as info:
        client.write("res.partner", [7], {})
    assert info.value.status == status
