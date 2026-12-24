"""Characterisation tests for odoo_extract.normalize (US4-1, FR-018; data-model.md §2 flattening table)."""
import pytest

from odoo_extract import normalize

TYPES = {"partner_id": "many2one", "tag_ids": "many2many", "child_ids": "one2many",
         "city": "char", "active": "boolean", "probability": "float"}


def test_normalize_many2one_pair():
    assert normalize({"partner_id": [7, "Team North"]}, TYPES) == {"partner_id": 7, "partner_id_name": "Team North"}


def test_normalize_many2one_false():
    assert normalize({"partner_id": False}, TYPES) == {"partner_id": None, "partner_id_name": None}


@pytest.mark.parametrize("field", ["tag_ids", "child_ids"])
def test_normalize_x2many_list(field):
    assert normalize({field: [3, 5]}, TYPES) == {field: [3, 5]}


@pytest.mark.parametrize("field", ["tag_ids", "child_ids"])
@pytest.mark.parametrize("empty", [False, []])
def test_normalize_x2many_empty(field, empty):
    assert normalize({field: empty}, TYPES) == {field: []}


def test_normalize_false_on_char_is_null():
    assert normalize({"city": False}, TYPES) == {"city": None}


def test_normalize_false_on_boolean_stays_false():
    assert normalize({"active": False}, TYPES) == {"active": False}


def test_normalize_false_on_unknown_type_is_null():
    assert normalize({"mystery": False}, TYPES) == {"mystery": None}


@pytest.mark.parametrize("field,value", [("city", "Rome"), ("active", True), ("probability", 0.0),
                                         ("probability", 42.5), ("id", 12), ("mystery", None)])
def test_normalize_other_values_unchanged(field, value):
    assert normalize({field: value}, TYPES) == {field: value}


def test_normalize_whole_record():
    record = {"id": 1, "name": "Lead", "partner_id": [3, "Acme"], "tag_ids": [1], "city": False,
              "active": False, "probability": 10.0}
    assert normalize(record, TYPES) == {
        "id": 1, "name": "Lead", "partner_id": 3, "partner_id_name": "Acme", "tag_ids": [1],
        "city": None, "active": False, "probability": 10.0,
    }
