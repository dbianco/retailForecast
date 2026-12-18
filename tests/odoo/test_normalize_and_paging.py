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
    odoo = FakeOdoo(data={"crm.stage": rows})
    client, session = make_client(responder=odoo)
    return client, session


def test_paging_returns_every_record_once(make_client, monkeypatch):
    monkeypatch.setattr(odoo_extract, "PAGE", 10)
    client, session = make_odoo(make_client, 25)
    ids = [r["id"] for r in extract_model(client, "crm.stage", None)]
    assert ids == list(range(1, 26))
    pages = [r["json"]["offset"] for r in session.requests if r["url"].endswith("search_read")]
    assert pages == [0, 10, 20]


def test_exact_multiple_of_page_size_needs_one_extra_empty_page(make_client, monkeypatch):
    monkeypatch.setattr(odoo_extract, "PAGE", 10)
    client, session = make_odoo(make_client, 20)
    assert len(list(extract_model(client, "crm.stage", None))) == 20
    assert len([r for r in session.requests if r["url"].endswith("search_read")]) == 3


def test_default_page_size_spans_several_pages(make_client):
    client, _ = make_odoo(make_client, 1203)
    assert len(list(extract_model(client, "crm.stage", None))) == 1203


def test_archived_records_are_included_in_the_domain(make_client):
    client, session = make_odoo(make_client, 1)
    list(extract_model(client, "crm.lead", None))
    domain = next(r["json"]["domain"] for r in session.requests if r["url"].endswith("search_read"))
    assert ["active", "in", [True, False]] in domain


def test_since_adds_a_write_date_filter(make_client):
    client, session = make_odoo(make_client, 1)
    list(extract_model(client, "crm.stage", "2026-01-01 00:00:00"))
    domain = next(r["json"]["domain"] for r in session.requests if r["url"].endswith("search_read"))
    assert ["write_date", ">=", "2026-01-01 00:00:00"] in domain
