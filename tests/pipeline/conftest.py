"""Fixtures for the F3 pipeline tests; the DuckDB harness itself is in pipeline_harness.py (research R12).

The harness lives in its own module so test files can import its helpers: several conftest.py files share
the module name "conftest", so importing from one of them is ambiguous.
"""
from __future__ import annotations

import pytest

from pipeline_harness import Pipeline, load_baseline


@pytest.fixture
def pipeline():
    """A fresh in-memory DuckDB with empty fixture tables (no baseline rows)."""
    p = Pipeline()
    yield p
    p.close()


@pytest.fixture
def baseline(pipeline):
    """`pipeline` loaded with the quickstart §3 baseline."""
    load_baseline(pipeline)
    return pipeline
