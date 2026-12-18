from conftest import FakeOdoo

import odoo_extract
from odoo_extract import extract_model, normalize

TYPES = {"partner_id": "many2one", "tag_ids": "many2many", "line_ids": "one2many", "active": "boolean", "city": "char"}


def test_many2one_becomes_id_and_name_columns():
    out = normalize({"partner_id": [7, "ACME"]}, TYPES)
    assert out == {"partner_id": 7, "partner_id_name": "ACME"}


def test_empty_many2one_becomes_nulls():
    assert normalize({"partner_id": False}, TYPES) == {"partner_id": None, "partner_id_name": None}


def test_x2many_stay_lists_of_ids():
    out = normalize({"tag_ids": [1, 2], "line_ids": False}, TYPES)
    assert out == {"tag_ids": [1, 2], "line_ids": []}


def test_false_becomes_null_except_for_booleans():
    out = normalize({"city": False, "active": False, "unknown": False}, TYPES)
    assert out == {"city": None, "active": False, "unknown": None}


def test_other_values_pass_through():
    assert normalize({"city": "Cordoba", "n": 3}, TYPES) == {"city": "Cordoba", "n": 3}


def make_odoo(make_client, n):
    rows = [{"id": i, "write_date": f"2026-01-01 00:{i // 60:02d}:{i % 60:02d}"} for i in range(1, n + 1)]
    odoo = FakeOdoo(data={"crm.tag": rows})
    client, session = make_client(responder=odoo)
    return client, session


def test_paging_returns_every_record_once(make_client, monkeypatch):
    monkeypatch.setattr(odoo_extract, "PAGE", 10)
    client, session = make_odoo(make_client, 25)
    ids = [r["id"] for r in extract_model(client, "crm.tag", None)]
    assert ids == list(range(1, 26))
    requests = [r["json"] for r in session.requests if r["url"].endswith("search_read")]
    assert len(requests) == 3
    assert all("offset" not in r for r in requests)  # keyset paging: every page after the first filters on the last row
    assert ["id", ">", 10] in requests[1]["domain"] and ["id", ">", 20] in requests[2]["domain"]


def test_rows_rewritten_between_pages_are_not_skipped(make_client, monkeypatch):
    """Offset paging would lose id 3 here: id 1 is rewritten after page 1 and moves to the end of the order."""
    monkeypatch.setattr(odoo_extract, "PAGE", 2)
    rows = [{"id": i, "write_date": f"2026-01-01 00:00:0{i}"} for i in range(1, 5)]
    odoo = FakeOdoo(data={"crm.tag": rows})
    client, _ = make_client(responder=odoo)
    pages = extract_model(client, "crm.tag", None)
    seen = [next(pages)["id"], next(pages)["id"]]  # page 1 is read
    rows[0]["write_date"] = "2026-01-01 00:00:09"  # live table: id 1 is rewritten
    seen += [r["id"] for r in pages]
    assert seen == [1, 2, 3, 4, 1]  # 3 and 4 are not lost; 1 comes again with its new write_date (the pipeline dedupes)


def test_exact_multiple_of_page_size_needs_one_extra_empty_page(make_client, monkeypatch):
    monkeypatch.setattr(odoo_extract, "PAGE", 10)
    client, session = make_odoo(make_client, 20)
    assert len(list(extract_model(client, "crm.tag", None))) == 20
    assert len([r for r in session.requests if r["url"].endswith("search_read")]) == 3


def test_default_page_size_spans_several_pages(make_client):
    client, _ = make_odoo(make_client, 1203)
    assert len(list(extract_model(client, "crm.tag", None))) == 1203


def test_archived_records_are_included_in_the_domain(make_client):
    client, session = make_odoo(make_client, 1)
    list(extract_model(client, "crm.lead", None))
    domain = next(r["json"]["domain"] for r in session.requests if r["url"].endswith("search_read"))
    assert ["active", "in", [True, False]] in domain


def test_since_adds_a_write_date_filter(make_client):
    client, session = make_odoo(make_client, 1)
    list(extract_model(client, "crm.tag", "2026-01-01 00:00:00"))
    domain = next(r["json"]["domain"] for r in session.requests if r["url"].endswith("search_read"))
    assert ["write_date", ">=", "2026-01-01 00:00:00"] in domain
