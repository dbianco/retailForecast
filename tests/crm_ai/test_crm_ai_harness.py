"""F16: what ``sql_harness.adapt`` translates so that the Databricks SQL of the feature runs in DuckDB."""
import hashlib

import duckdb
import pytest
from sql_harness import adapt


@pytest.fixture
def con():
    db = duckdb.connect(":memory:")
    db.execute("SET TimeZone = 'UTC'")
    return db


def one(con, sql):
    return con.execute(adapt(sql)).fetchone()[0]


def test_sha2_is_the_hex_sha256_of_a_nested_expression(con):
    assert one(con, "SELECT sha2(concat_ws('|', 'a', CAST(0.5 AS STRING)), 256)") == hashlib.sha256(b"a|0.5").hexdigest()


def test_listagg_orders_within_the_group(con):
    sql = ("SELECT listagg(concat(name, '!'), ', ') WITHIN GROUP (ORDER BY points, name DESC) "
           "FROM (VALUES ('a', 2), ('b', 1), ('c', 2)) AS t(name, points)")
    assert one(con, sql) == "b!, c!, a!"


def test_the_timestamp_is_converted_to_cordoba_time(con):
    sql = "SELECT from_utc_timestamp(TIMESTAMP '2026-12-28 02:00:00+00', 'America/Argentina/Cordoba')"
    assert str(one(con, sql)) == "2026-12-27 23:00:00"


@pytest.mark.parametrize("instant, monday", [
    ("2026-12-28 02:00:00+00", "2026-12-21"),  # Sunday evening in Cordoba
    ("2026-12-28 04:00:00+00", "2026-12-28"),  # Monday in Cordoba
    ("2027-01-01 12:00:00+00", "2026-12-28"),  # ISO week 53 of 2026
])
def test_the_monday_of_the_iso_week(con, instant, monday):
    sql = ("SELECT CAST(DATE_TRUNC('WEEK', from_utc_timestamp(TIMESTAMP "
           f"'{instant}', 'America/Argentina/Cordoba')) AS DATE)")
    assert str(one(con, sql)) == monday


def test_regexp_replace_replaces_every_match(con):
    assert one(con, "SELECT regexp_replace(regexp_replace('<p>a</p>', '<[^>]*>', ' '), ' +', '_')") == "_a_"
