import requests
from conftest import FakeResponse


def test_search_ids_uses_search_with_order_and_paging(make_client):
    client, session = make_client([FakeResponse(200, [1, 2, 3])])
    assert client.search_ids("crm.lead", [["active", "in", [True, False]]], limit=3, offset=6) == [1, 2, 3]
    req = session.requests[0]
    assert req["url"].endswith("/json/2/crm.lead/search")
    assert req["json"] == {"domain": [["active", "in", [True, False]]], "order": "id", "limit": 3, "offset": 6}


def test_search_ids_requests_no_record_payload(make_client):
    client, session = make_client([FakeResponse(200, [])])
    client.search_ids("res.partner")
    assert "fields" not in session.requests[0]["json"]
    assert session.requests[0]["json"]["domain"] == []


def test_search_ids_retries_a_temporary_error(make_client, sleeps):
    client, session = make_client([requests.Timeout(), FakeResponse(503, None, text="busy"), FakeResponse(200, [7])])
    assert client.search_ids("crm.lead") == [7]
    assert len(session.requests) == 3 and len(sleeps) == 2
