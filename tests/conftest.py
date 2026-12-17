from pathlib import Path

import pandas as pd
import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> pd.DataFrame:
    return pd.read_csv(FIXTURES / f"{name}.csv")


@pytest.fixture
def stores() -> pd.DataFrame:
    return _load("stores")


@pytest.fixture
def products() -> pd.DataFrame:
    return _load("products")


@pytest.fixture
def sales() -> pd.DataFrame:
    return _load("sales")


@pytest.fixture
def promotions() -> pd.DataFrame:
    return _load("promotions")
