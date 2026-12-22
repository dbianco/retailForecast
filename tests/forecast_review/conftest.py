"""Postgres fixtures of the forecast review app. The tests that use them are skipped without ``REVIEW_TEST_DSN``.

Use a throwaway database: every test drops the schema ``forecast_review``.
"""
import os

import pytest

DSN = os.environ.get("REVIEW_TEST_DSN")


@pytest.fixture
def pool():
    if not DSN:
        pytest.skip("REVIEW_TEST_DSN is not set")
    psycopg = pytest.importorskip("psycopg")
    psycopg_pool = pytest.importorskip("psycopg_pool")
    with psycopg.connect(DSN, autocommit=True) as connection:
        connection.execute("DROP SCHEMA IF EXISTS forecast_review CASCADE")
    with psycopg_pool.ConnectionPool(DSN, min_size=1, max_size=6, open=True) as built:
        yield built


@pytest.fixture
def changes(pool):
    from change_store import PostgresChangeStore

    store = PostgresChangeStore(pool)
    store.ensure_schema()
    store.ensure_schema()  # the app runs it at every start
    return store
