"""The committed Odoo sample (data/odoo/) carries structured category and start date for every won B2B contract (SC-003)."""
import glob
import json
import re
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "data" / "odoo"


def read(model):
    return [json.loads(line) for f in sorted(glob.glob(str(DATA / model / "*.jsonl"))) for line in open(f, encoding="utf-8")]


@pytest.fixture(scope="module")
def category_tags():
    return {t["id"]: t["name"][len("Cat: "):] for t in read("crm_tag") if t["name"].startswith("Cat: ")}


@pytest.fixture(scope="module")
def won_contracts():
    return [r for r in read("crm_lead") if r["type"] == "opportunity" and r["won_status"] == "won" and r["active"]]


def test_the_five_category_tags_exist(category_tags):
    assert sorted(category_tags.values()) == ["Beverages", "Dairy", "Household", "Personal Care", "Snacks"]


def test_every_won_contract_has_exactly_one_category_tag_and_a_start_date(won_contracts, category_tags):
    assert won_contracts
    for r in won_contracts:
        assert len([t for t in r["tag_ids"] if t in category_tags]) == 1, r["id"]
        assert r["x_contract_start"], r["id"]


def test_category_tag_agrees_with_the_name_only_in_this_sample_not_by_parsing(won_contracts, category_tags):
    """The pipeline reads the tag. The sample was built so that tag and name agree, which this test pins."""
    for r in won_contracts:
        tag = next(category_tags[t] for t in r["tag_ids"] if t in category_tags)
        assert re.search(rf": {tag} monthly supply$", r["name"]), r["id"]


def test_sample_has_a_contract_starting_inside_the_forecast_window_and_one_mid_month(won_contracts):
    starts = sorted(r["x_contract_start"] for r in won_contracts)
    assert any("2026-12-01" < s <= "2026-12-28" for s in starts)
    assert any(s.split("-")[2] not in ("01",) and s.startswith("2026-12") for s in starts)
