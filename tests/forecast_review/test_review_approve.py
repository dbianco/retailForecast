"""``approve``: the approved value and the lock."""
from decimal import Decimal

import pytest
from fakes import FakeLakehouse, adjust_request, approve_request, forecast, service

from review_service import AlreadyApproved, LineChanged


@pytest.mark.parametrize("model, approved", [
    ("120.4", 120), ("120.5", 121), ("121.5", 122), ("0.0", 0), ("0.5", 1), ("150000.5", 150001),
])
def test_an_open_line_is_approved_at_the_rounded_model_value(model, approved):
    built, user, _, _ = service(FakeLakehouse(lines=[forecast(value=model)]))
    record = built.approve(user, approve_request())
    assert (record.action, record.new_value, record.reason, record.version) == ("approve", approved, None, 1)
    assert record.original_value == record.model_value == Decimal(model)


def test_an_adjusted_line_is_approved_at_the_adjusted_value():
    built, user, _, _ = service()
    built.adjust(user, adjust_request(new_value=135))
    record = built.approve(user, approve_request(shown_version=1))
    assert (record.new_value, record.original_value, record.model_value, record.version) == (135, 135, Decimal("120.4"), 2)


def test_nothing_changes_an_approved_line():
    built, user, _, changes = service()
    built.approve(user, approve_request())
    stored = list(changes.stored)
    with pytest.raises(AlreadyApproved):
        built.approve(user, approve_request(shown_version=1))
    with pytest.raises(AlreadyApproved):
        built.adjust(user, adjust_request(shown_version=1))
    assert changes.stored == stored


def test_a_new_forecast_run_leaves_the_recorded_values():
    built, user, lakehouse, _ = service()
    built.approve(user, approve_request())
    lakehouse.lines = [forecast(value="300.0", run_id="run-2")]
    [line] = built.get_lines(user, "S04", approve_request().week_start)
    assert (line.status, line.current_value, line.model_value) == ("approved", 120, 300)
    assert (line.history[0].model_value, line.history[0].forecast_run_id) == (Decimal("120.4"), "run-1")


@pytest.mark.parametrize("changed", [dict(shown_version=1), dict(shown_run_id="run-0")])
def test_a_stale_line_is_not_approved(changed):
    built, user, _, changes = service()
    with pytest.raises(LineChanged):
        built.approve(user, approve_request(**changed))
    assert changes.stored == []


def test_a_repeated_approval_returns_the_first_record():
    built, user, _, changes = service()
    request = approve_request()
    assert built.approve(user, request) == built.approve(user, request)
    assert len(changes.stored) == 1
