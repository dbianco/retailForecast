"""``list_stores``, ``list_weeks`` and ``get_lines`` of the review service."""
from decimal import Decimal

import pytest
from fakes import NEXT_WEEK, PALERMO, WEEK, FakeChangeStore, FakeLakehouse, adjust_request, approve_request, service

from review_service import InvalidInput, NotAllowed, NotSignedIn, ReviewService, Unavailable


def test_a_user_with_no_stores_gets_none():
    built, user, lakehouse, _ = service(FakeLakehouse(stores=()))
    assert built.list_stores(user) == []
    assert lakehouse.calls == ["current_user", "visible_stores"]


@pytest.mark.parametrize("store_id", ["S01", "S99", "S04' OR 1=1 --", None])
def test_forbidden_and_unknown_stores_give_the_same_answer(store_id):
    built, user, lakehouse, _ = service()
    for read in (lambda: built.list_weeks(user, store_id), lambda: built.get_lines(user, store_id, WEEK)):
        with pytest.raises(NotAllowed) as error:
            read()
        assert str(error.value) == "You do not have access to this store."
    assert "week_forecast" not in lakehouse.calls and "reviewable_weeks" not in lakehouse.calls


def test_weeks_are_listed_earliest_first_and_may_be_empty():
    built, user, _, _ = service(FakeLakehouse(weeks=(NEXT_WEEK, WEEK)))
    assert built.list_weeks(user, "S04") == [WEEK, NEXT_WEEK]
    built, user, _, _ = service(FakeLakehouse(weeks=()))
    assert built.list_weeks(user, "S04") == []
    with pytest.raises(InvalidInput):
        built.get_lines(user, "S04", WEEK)


def test_an_open_line_shows_the_model_value():
    built, user, _, _ = service()
    almacen, bebidas = built.get_lines(user, "S04", WEEK)
    assert (almacen.category, bebidas.category) == ("Almacen", "Bebidas")
    assert (bebidas.status, bebidas.version, bebidas.history) == ("open", 0, ())
    assert bebidas.current_value == bebidas.model_value == Decimal("120.4")
    assert (bebidas.low, bebidas.high, bebidas.b2b_units, bebidas.region) == (90, 160, 12, "Centro")


def test_status_value_version_and_history_come_from_the_records():
    built, user, _, _ = service()
    built.adjust(user, adjust_request(new_value=130))
    built.adjust(user, adjust_request(new_value=140, shown_version=1))
    line = built.get_lines(user, "S04", WEEK)[1]
    assert (line.status, line.version, line.current_value) == ("adjusted", 2, 140)
    assert [r.new_value for r in line.history] == [130, 140]
    built.approve(user, approve_request(shown_version=2))
    line = built.get_lines(user, "S04", WEEK)[1]
    assert (line.status, line.version, line.current_value) == ("approved", 3, 140)
    assert built.get_lines(user, "S04", WEEK)[0].status == "open"


def test_another_store_of_the_user_has_its_own_records():
    lakehouse = FakeLakehouse(stores=(PALERMO,))
    changes = FakeChangeStore()
    built, user, _, _ = service(lakehouse, changes)
    assert [line.history for line in built.get_lines(user, "S01", WEEK)] == [(), ()]


def test_a_user_that_cannot_be_resolved_is_not_signed_in():
    with pytest.raises(NotSignedIn):
        service(FakeLakehouse(user=""))
    with pytest.raises(NotSignedIn):
        ReviewService(FakeLakehouse(), FakeChangeStore()).list_stores(None)


def test_database_errors_are_reported_as_unavailable():
    built, user, lakehouse, changes = service()
    changes.error = True
    with pytest.raises(Unavailable):
        built.get_lines(user, "S04", WEEK)
    lakehouse.error = Unavailable("down")
    with pytest.raises(Unavailable):
        built.list_weeks(user, "S04")
