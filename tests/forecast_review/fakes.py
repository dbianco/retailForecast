"""In-memory repositories of the forecast review service. ``FakeChangeStore`` follows the rules of ``schema.sql``."""
from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from review_service import (
    AdjustRequest,
    AlreadyApproved,
    ApproveRequest,
    CategoryForecast,
    ChangeRecord,
    LineChanged,
    ReviewService,
    Store,
    Unavailable,
)

WEEK = date(2026, 1, 5)
NEXT_WEEK = WEEK + timedelta(days=7)
PALERMO = Store("S01", "Palermo", "AMBA")
CORDOBA = Store("S04", "Nueva Cordoba", "Centro")


def forecast(category="Bebidas", value="120.4", low="90.0", high="160.0", b2b="12.0", run_id="run-1"):
    return CategoryForecast(category, Decimal(value), Decimal(low), Decimal(high), Decimal(b2b), run_id)


class FakeLakehouse:
    def __init__(self, user="planner@example.com", stores=(CORDOBA,), weeks=(WEEK, NEXT_WEEK), lines=None, error=None):
        self.user, self.stores, self.weeks, self.error = user, list(stores), list(weeks), error
        self.lines = lines if lines is not None else [forecast(), forecast("Almacen", "200.0", "150.0", "260.0", "0.0")]
        self.calls = []

    def _call(self, name):
        if self.error:
            raise self.error
        self.calls.append(name)

    def current_user(self):
        self._call("current_user")
        return self.user

    def visible_stores(self):
        self._call("visible_stores")
        return list(self.stores)

    def reviewable_weeks(self, store_id):
        self._call("reviewable_weeks")
        return list(self.weeks)

    def week_forecast(self, store_id, week_start):
        self._call("week_forecast")
        return list(self.lines)


class FakeChangeStore:
    def __init__(self):
        self.stored, self.error = [], None

    def _check(self):
        if self.error:
            raise Unavailable("down")

    def records(self, store_id, week_start):
        self._check()
        return [r for r in self.stored if r.store_id == store_id and r.week_start == week_start]

    def find_request(self, request_id, user_name):
        self._check()
        return next((r for r in self.stored if r.request_id == request_id and r.created_by == user_name), None)

    def append(self, record):
        self._check()
        line = [r for r in self.records(record.store_id, record.week_start) if r.category == record.category]
        if any(r.action == "approve" for r in line):
            raise AlreadyApproved("approved")
        if record.version != len(line) + 1:
            raise LineChanged("changed")
        created = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=len(self.stored))
        self.stored.append(ChangeRecord(**asdict(record), created_at=created))
        return self.stored[-1]


def service(lakehouse=None, changes=None):
    lakehouse, changes = lakehouse or FakeLakehouse(), changes or FakeChangeStore()
    built = ReviewService(lakehouse, changes)
    return built, built.resolve_user() if not lakehouse.error else None, lakehouse, changes


def approve_request(**changed):
    values = dict(request_id=str(uuid.uuid4()), store_id="S04", category="Bebidas", week_start=WEEK, shown_version=0,
                  shown_run_id="run-1")
    return ApproveRequest(**{**values, **changed})


def adjust_request(**changed):
    values = dict(new_value=130, reason="Local festival", **asdict(approve_request()))
    return AdjustRequest(**{**values, **changed})
