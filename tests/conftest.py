"""Shared fixtures: the small deterministic dataset in tests/fixtures (data-model.md §1)."""
from pathlib import Path

import pandas as pd
import pytest

import forecast_lib as f

FIXTURES = Path(__file__).resolve().parent / "fixtures"
IDS = {"store_id": str, "product_id": str, "promo_id": str}


def _read(name, dates=()):
    return pd.read_csv(FIXTURES / f"{name}.csv", dtype=IDS, parse_dates=list(dates))


@pytest.fixture(scope="session")
def fixture_tables():
    return {
        "sales": _read("sales", ["sale_date"]),
        "stores": _read("stores"),
        "products": _read("products"),
        "promotions": _read("promotions", ["start_date", "end_date"]),
    }


@pytest.fixture(scope="session")
def panel(fixture_tables):
    t = fixture_tables
    return f.build_panel(t["sales"], t["stores"], t["products"], t["promotions"])


@pytest.fixture(scope="session")
def features(panel):
    return f.add_features(panel)
