"""Constraints and triggers of ``schema.sql``, checked with direct SQL on a real Postgres."""
import uuid

import pytest

psycopg = pytest.importorskip("psycopg")


def row(**changed):
    values = dict(request_id=str(uuid.uuid4()), store_id="S04", region="Centro", category="Bebidas", week_start="2026-01-05",
                  version=1, action="adjust", original_value=120.4, new_value=130, model_value=120.4, model_low=90,
                  model_high=160, reason="Local festival", forecast_run_id="run-1", created_by="planner@example.com")
    return {**values, **changed}


def approval(**changed):
    return row(**{"action": "approve", "reason": None, **changed})


def insert(pool, values):
    columns = ", ".join(values)
    placeholders = ", ".join(f"%({c})s" for c in values)
    with pool.connection() as connection:
        connection.execute(f"INSERT INTO forecast_review.change_record ({columns}) VALUES ({placeholders})", values)


def count(pool):
    with pool.connection() as connection:
        return connection.execute("SELECT count(*) FROM forecast_review.change_record").fetchone()[0]


@pytest.mark.parametrize("changed", [
    dict(new_value=-1), dict(new_value=100001), dict(reason=None), dict(reason="  \n "), dict(reason="x" * 501),
    dict(week_start="2026-01-06"), dict(action="delete"), dict(version=0), dict(version=2),
    dict(store_id=None), dict(region=None), dict(category=None), dict(original_value=None), dict(model_value=None),
    dict(model_low=None), dict(model_high=None), dict(forecast_run_id=None), dict(created_by=None),
])
def test_invalid_rows_are_rejected(changes, pool, changed):
    with pytest.raises(psycopg.Error):
        insert(pool, row(**changed))
    assert count(pool) == 0


@pytest.mark.parametrize("values", [
    row(new_value=0), row(new_value=100000), row(reason="x" * 500), approval(new_value=150000), approval(new_value=0),
])
def test_limits_are_accepted(changes, pool, values):
    insert(pool, values)
    assert count(pool) == 1


@pytest.mark.parametrize("changed", [dict(reason="why"), dict(new_value=-1)])
def test_invalid_approvals_are_rejected(changes, pool, changed):
    with pytest.raises(psycopg.errors.CheckViolation):
        insert(pool, approval(**changed))


def test_versions_are_consecutive_per_line(changes, pool):
    insert(pool, row())
    for version in (1, 3):
        with pytest.raises(psycopg.Error):
            insert(pool, row(version=version))
    insert(pool, row(version=2))
    insert(pool, row(category="Almacen"))
    insert(pool, row(week_start="2026-01-12"))
    assert count(pool) == 4


def test_request_id_is_unique(changes, pool):
    request_id = str(uuid.uuid4())
    insert(pool, row(request_id=request_id))
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(pool, row(request_id=request_id, version=2))


@pytest.mark.parametrize("after", [row(version=2), approval(version=2)])
def test_nothing_follows_an_approval(changes, pool, after):
    insert(pool, approval())
    with pytest.raises(psycopg.Error) as error:
        insert(pool, after)
    assert error.value.sqlstate == "FR001"
    assert count(pool) == 1


@pytest.mark.parametrize("statement", [
    "UPDATE forecast_review.change_record SET new_value = 1",
    "DELETE FROM forecast_review.change_record",
    "TRUNCATE forecast_review.change_record",
])
def test_records_cannot_be_changed_or_removed(changes, pool, statement):
    insert(pool, approval())
    with pytest.raises(psycopg.Error, match="append-only"):
        with pool.connection() as connection:
            connection.execute(statement)
    assert count(pool) == 1


def test_the_one_approval_index_exists(changes, pool):
    # The trigger rejects a second approval first; the index is what holds it if two transactions race past the trigger
    with pool.connection() as connection:
        definition = connection.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'change_record_one_approval'").fetchone()[0]
    assert "UNIQUE" in definition and "approve" in definition
