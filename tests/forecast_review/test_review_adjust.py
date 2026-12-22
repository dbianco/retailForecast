"""``adjust``: validation, the order of the checks and what is stored."""
from decimal import Decimal

import pytest
from fakes import CORDOBA, NEXT_WEEK, PALERMO, WEEK, FakeLakehouse, adjust_request, approve_request, forecast, service

from review_service import AlreadyApproved, InvalidInput, LineChanged, NotAllowed, NotSignedIn, Unavailable, UserContext


def test_the_record_is_built_from_server_data():
    built, user, _, _ = service()
    record = built.adjust(user, adjust_request(new_value="130", reason="  Local festival  "))
    assert (record.store_id, record.region, record.category, record.week_start) == ("S04", "Centro", "Bebidas", WEEK)
    assert (record.version, record.action, record.new_value, record.reason) == (1, "adjust", 130, "Local festival")
    assert (record.original_value, record.model_value) == (Decimal("120.4"), Decimal("120.4"))
    assert (record.model_low, record.model_high, record.forecast_run_id) == (90, 160, "run-1")
    assert record.created_by == "planner@example.com"
    second = built.adjust(user, adjust_request(new_value=140, shown_version=1))
    assert (second.original_value, second.version) == (130, 2)


@pytest.mark.parametrize("value", [-1, 1.5, "1.5", 100001, "100001", "-1", "", "  ", None, True, "ten", "1e3"])
def test_invalid_values_store_nothing(value):
    built, user, _, changes = service()
    with pytest.raises(InvalidInput):
        built.adjust(user, adjust_request(new_value=value))
    assert changes.stored == []


@pytest.mark.parametrize("reason", ["", "   ", None, "x" * 501, "a\x00b"])
def test_invalid_reasons_store_nothing(reason):
    built, user, _, changes = service()
    with pytest.raises(InvalidInput):
        built.adjust(user, adjust_request(reason=reason))
    assert changes.stored == []


@pytest.mark.parametrize("changed", [
    dict(new_value=0), dict(new_value=100000), dict(new_value=" 7 "), dict(new_value=7.0), dict(reason="x" * 500),
])
def test_the_limits_are_accepted(changed):
    built, user, _, changes = service()
    built.adjust(user, adjust_request(**changed))
    assert len(changes.stored) == 1


@pytest.mark.parametrize("changed", [dict(shown_version=1), dict(shown_run_id="run-0")])
def test_a_stale_line_is_refused(changed):
    built, user, _, changes = service()
    with pytest.raises(LineChanged):
        built.adjust(user, adjust_request(**changed))
    assert changes.stored == []


@pytest.mark.parametrize("changed, expected", [
    # each request also has the faults of the later checks, so the first failing check decides
    (dict(store_id="S01", request_id="bad", category="Nope", new_value=-1), NotAllowed),
    (dict(request_id="bad", category="Nope", new_value=-1), InvalidInput),
    (dict(category="Nope", new_value=-1, shown_version=9), InvalidInput),
    (dict(week_start=WEEK.replace(day=6), new_value=-1, shown_version=9), InvalidInput),
])
def test_order_of_the_first_checks(changed, expected):
    built, user, _, changes = service()
    with pytest.raises(expected):
        built.adjust(user, adjust_request(**changed))
    assert changes.stored == []


def test_values_are_checked_before_the_lock_and_the_lock_before_the_version():
    built, user, _, _ = service()
    built.approve(user, approve_request())
    with pytest.raises(InvalidInput):
        built.adjust(user, adjust_request(new_value=-1, shown_version=9))
    with pytest.raises(AlreadyApproved):
        built.adjust(user, adjust_request(shown_version=9))


def test_a_repeated_request_returns_one_record_also_after_a_new_run():
    built, user, lakehouse, changes = service()
    request = adjust_request()
    first = built.adjust(user, request)
    assert built.adjust(user, request) == first
    lakehouse.lines, lakehouse.weeks = [forecast(run_id="run-2")], [NEXT_WEEK]
    assert built.adjust(user, request) == first
    assert changes.stored == [first]


def test_user_and_stores_are_read_again_on_every_write():
    built, user, lakehouse, changes = service()
    lakehouse.stores = [PALERMO]  # the planner lost the region after the screen was drawn
    with pytest.raises(NotAllowed):
        built.adjust(user, adjust_request())
    lakehouse.stores, lakehouse.user = [CORDOBA], "someone.else@example.com"
    with pytest.raises(NotSignedIn):
        built.adjust(user, adjust_request())
    assert changes.stored == []


def test_a_forged_user_context_does_not_widen_access():
    built, _, _, changes = service()
    forged = UserContext("planner@example.com", {"S01": PALERMO})
    with pytest.raises(NotAllowed):
        built.adjust(forged, adjust_request(store_id="S01"))
    with pytest.raises(NotSignedIn):
        built.adjust(None, adjust_request())
    assert changes.stored == []


def test_a_store_failure_is_unavailable():
    built, user, _, changes = service(FakeLakehouse())
    changes.error = True
    with pytest.raises(Unavailable):
        built.adjust(user, adjust_request())
    assert changes.stored == []
