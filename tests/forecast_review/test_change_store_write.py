"""Writes of the change store on a real Postgres."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from fakes import WEEK, FakeLakehouse, adjust_request, approve_request

pytest.importorskip("psycopg")

from change_store import PostgresChangeStore  # noqa: E402
from review_service import AlreadyApproved, InvalidInput, LineChanged, NewRecord, ReviewService, Unavailable  # noqa: E402

USER = "planner@example.com"


def record(**changed):
    values = dict(request_id=str(uuid.uuid4()), store_id="S04", region="Centro", category="Bebidas", week_start=WEEK,
                  version=1, action="adjust", original_value=Decimal("120.4"), new_value=130, model_value=Decimal("120.4"),
                  model_low=Decimal("90.0"), model_high=Decimal("160.0"), reason="Local festival", forecast_run_id="run-1",
                  created_by=USER)
    return NewRecord(**{**values, **changed})


def race(changes, records):
    def append(item):
        try:
            return changes.append(item)
        except (LineChanged, AlreadyApproved) as error:
            return error

    with ThreadPoolExecutor(len(records)) as threads:
        return list(threads.map(append, records))


def test_insert_and_read_back(changes):
    new = record(reason='It\'s the "fair"; DROP TABLE change_record; --')
    stored = changes.append(new)
    assert stored.created_at is not None and stored.reason == new.reason
    assert changes.records("S04", WEEK) == [stored]
    assert changes.find_request(new.request_id, USER) == stored
    assert changes.find_request(new.request_id, "someone.else@example.com") is None
    assert changes.records("S01", WEEK) == []


@pytest.mark.parametrize("attempt", range(5))
def test_concurrent_writers_of_one_version_give_one_record(changes, attempt):
    results = race(changes, [record(new_value=value) for value in (1, 2, 3, 4)])
    assert sum(isinstance(r, LineChanged) for r in results) == 3
    assert len(changes.records("S04", WEEK)) == 1


@pytest.mark.parametrize("attempt", range(5))
def test_concurrent_identical_requests_return_the_stored_record(changes, attempt):
    new = record()
    first, second = race(changes, [new, new])
    assert first == second and changes.records("S04", WEEK) == [first]


def test_a_replay_after_the_line_moved_on_returns_the_stored_record(changes):
    new = record()
    stored = changes.append(new)
    changes.append(record(version=2, action="approve", reason=None))
    assert changes.append(new) == stored


def test_conflicts_are_mapped(changes):
    changes.append(record())
    with pytest.raises(LineChanged):
        changes.append(record(version=3))
    with pytest.raises(InvalidInput):
        changes.append(record(request_id=changes.records("S04", WEEK)[0].request_id, version=2, created_by="other@example.com"))
    changes.append(record(version=2, action="approve", reason=None))
    with pytest.raises(AlreadyApproved):
        changes.append(record(version=3))


def test_a_failed_transaction_is_unavailable_and_stores_nothing(changes):
    with pytest.raises(Unavailable):
        changes.append(record(new_value=-1))  # a check violation is not a conflict
    assert changes.records("S04", WEEK) == []


def test_an_unreachable_database_is_unavailable():
    psycopg_pool = pytest.importorskip("psycopg_pool")
    with psycopg_pool.ConnectionPool("host=127.0.0.1 port=1 dbname=x", min_size=0, max_size=1, timeout=0.2, open=True) as pool:
        with pytest.raises(Unavailable):
            PostgresChangeStore(pool).records("S04", WEEK)


def test_the_service_adjusts_and_approves_on_postgres(changes):
    service = ReviewService(FakeLakehouse(), changes)
    user = service.resolve_user()
    service.adjust(user, adjust_request(new_value=135))
    service.approve(user, approve_request(shown_version=1))
    line = service.get_lines(user, "S04", WEEK)[1]
    assert (line.status, line.current_value, line.version) == ("approved", 135, 2)
