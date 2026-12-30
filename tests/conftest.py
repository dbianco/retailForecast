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


@pytest.fixture(scope="session")
def backtest_split(features):
    """(train, test, cutoff) of the fixture backtest, as the notebook splits it."""
    return f.split_backtest(features)


@pytest.fixture(scope="session")
def point_model(backtest_split):
    """Point model fitted once on the fixture backtest training rows."""
    train, _, _ = backtest_split
    return f.train_model(train)


@pytest.fixture(scope="session")
def quantile_models(backtest_split):
    """Low and high quantile models fitted once on the fixture backtest training rows."""
    train, _, _ = backtest_split
    return {
        "p10": f.train_quantile_model(train, f.QUANTILE_LOW),
        "p90": f.train_quantile_model(train, f.QUANTILE_HIGH),
    }
