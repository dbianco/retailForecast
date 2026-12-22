"""Rules and validation of the forecast review app (F9). No screen and no SQL here.

The service works against two repositories (see ``Lakehouse`` and ``ChangeStore``). The lakehouse one reads with the signed-in
user's token, so the stores it returns are the ones the F7 row filters let that user see. The service never takes a user name,
a region or a model value from the screen: it reads them again on every write.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

MAX_VALUE = 100_000
MAX_REASON_LENGTH = 500
ADJUST = "adjust"
APPROVE = "approve"
OPEN = "open"
ADJUSTED = "adjusted"
APPROVED = "approved"


class ReviewError(Exception):
    """Base of the errors the screen turns into a message."""


class NotSignedIn(ReviewError):
    pass


class NotAllowed(ReviewError):
    pass


class InvalidInput(ReviewError):
    pass


class AlreadyApproved(ReviewError):
    pass


class LineChanged(ReviewError):
    pass


class Unavailable(ReviewError):
    pass


@dataclass(frozen=True)
class Store:
    store_id: str
    store_name: str
    region: str


@dataclass(frozen=True)
class UserContext:
    user_name: str
    stores: dict  # store_id -> Store


@dataclass(frozen=True)
class CategoryForecast:
    """Weekly totals of one category of one store, from the latest forecast run."""

    category: str
    model_value: Decimal
    low: Decimal
    high: Decimal
    b2b_units: Decimal
    run_id: str


@dataclass(frozen=True)
class NewRecord:
    request_id: str
    store_id: str
    region: str
    category: str
    week_start: date
    version: int
    action: str
    original_value: Decimal
    new_value: int
    model_value: Decimal
    model_low: Decimal
    model_high: Decimal
    reason: str | None
    forecast_run_id: str
    created_by: str


@dataclass(frozen=True)
class ChangeRecord(NewRecord):
    created_at: datetime = field(default=None)


@dataclass(frozen=True)
class ReviewLine:
    store_id: str
    category: str
    week_start: date
    region: str
    model_value: Decimal
    low: Decimal
    high: Decimal
    b2b_units: Decimal
    forecast_run_id: str
    current_value: Decimal
    version: int
    status: str
    history: tuple  # ChangeRecord, oldest first


@dataclass(frozen=True)
class ApproveRequest:
    request_id: str
    store_id: str
    category: str
    week_start: date
    shown_version: int
    shown_run_id: str


@dataclass(frozen=True)
class AdjustRequest(ApproveRequest):
    new_value: object = None  # validated by the service
    reason: str = ""


class Lakehouse(Protocol):
    """Reads with the signed-in user's permissions."""

    def current_user(self) -> str: ...

    def visible_stores(self) -> list[Store]: ...

    def reviewable_weeks(self, store_id: str) -> list[date]: ...

    def week_forecast(self, store_id: str, week_start: date) -> list[CategoryForecast]: ...


class ChangeStore(Protocol):
    """The append-only change records. ``append`` raises ``LineChanged``, ``AlreadyApproved`` or ``Unavailable``, and returns
    the stored record when the same user already stored this ``request_id``."""

    def records(self, store_id: str, week_start: date) -> list[ChangeRecord]: ...

    def find_request(self, request_id: str, user_name: str) -> ChangeRecord | None: ...

    def append(self, record: NewRecord) -> ChangeRecord: ...


def round_half_up(value: Decimal) -> int:
    return int(Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_value(value: object) -> int:
    """A whole number from 0 to 100,000, typed as an integer or as text."""
    number = None
    if isinstance(value, str):
        text = value.strip()
        if text.isascii() and text.isdigit() and len(text) <= 12:
            number = int(text)
    elif isinstance(value, int) and not isinstance(value, bool):
        number = value
    elif isinstance(value, float) and value.is_integer():
        number = int(value)
    if number is None or not 0 <= number <= MAX_VALUE:
        raise InvalidInput(f"The value must be a whole number from 0 to {MAX_VALUE:,}.")
    return number


def parse_reason(reason: object) -> str:
    text = reason.strip() if isinstance(reason, str) else ""
    if not text or len(text) > MAX_REASON_LENGTH or "\x00" in text:
        raise InvalidInput(f"A reason of 1 to {MAX_REASON_LENGTH} characters is required.")
    return text


def _build_line(store: Store, week_start: date, forecast: CategoryForecast, records: list) -> ReviewLine:
    history = tuple(sorted((r for r in records if r.category == forecast.category), key=lambda r: r.version))
    latest = history[-1] if history else None
    status = OPEN
    if latest:
        status = APPROVED if any(r.action == APPROVE for r in history) else ADJUSTED
    return ReviewLine(
        store_id=store.store_id,
        category=forecast.category,
        week_start=week_start,
        region=store.region,
        model_value=forecast.model_value,
        low=forecast.low,
        high=forecast.high,
        b2b_units=forecast.b2b_units,
        forecast_run_id=forecast.run_id,
        current_value=Decimal(latest.new_value) if latest else forecast.model_value,
        version=latest.version if latest else 0,
        status=status,
        history=history,
    )


class ReviewService:
    def __init__(self, lakehouse: Lakehouse, changes: ChangeStore):
        self._lakehouse = lakehouse
        self._changes = changes

    # ---- reads ----

    def resolve_user(self) -> UserContext:
        """The user and the stores of the token the lakehouse repository holds."""
        user_name = self._lakehouse.current_user()
        if not user_name:
            raise NotSignedIn("Sign in to use the app.")
        stores = {s.store_id: s for s in self._lakehouse.visible_stores()}
        return UserContext(user_name, stores)

    def list_stores(self, user: UserContext) -> list[Store]:
        self._require_user(user)
        return sorted(user.stores.values(), key=lambda s: s.store_id)

    def list_weeks(self, user: UserContext, store_id: str) -> list[date]:
        self._require_store(user, store_id)
        return sorted(self._lakehouse.reviewable_weeks(store_id))

    def get_lines(self, user: UserContext, store_id: str, week_start: date) -> list[ReviewLine]:
        store = self._require_store(user, store_id)
        self._require_week(store_id, week_start)
        forecasts = self._lakehouse.week_forecast(store_id, week_start)
        records = self._changes.records(store_id, week_start)
        return [_build_line(store, week_start, f, records) for f in sorted(forecasts, key=lambda f: f.category)]

    # ---- writes ----

    def adjust(self, user: UserContext, request: AdjustRequest) -> ChangeRecord:
        return self._write(user, request, ADJUST)

    def approve(self, user: UserContext, request: ApproveRequest) -> ChangeRecord:
        return self._write(user, request, APPROVE)

    def _write(self, user: UserContext, request: ApproveRequest, action: str) -> ChangeRecord:
        # The order of the checks is the one of contracts/review-service.md
        self._require_user(user)
        fresh = self.resolve_user()
        if fresh.user_name != user.user_name:
            raise NotSignedIn("The signed-in user changed. Reload the page.")
        store = self._require_store(fresh, request.store_id)
        request_id = self._parse_request_id(request.request_id)
        stored = self._changes.find_request(request_id, fresh.user_name)
        if stored:
            return stored
        self._require_week(store.store_id, request.week_start)
        line = next((line for line in self.get_lines(fresh, store.store_id, request.week_start)
                     if line.category == request.category), None)
        if line is None:
            raise InvalidInput("There is no forecast for this category and week.")
        if action == ADJUST:
            new_value = parse_value(request.new_value)
            reason = parse_reason(request.reason)
        if line.status == APPROVED:
            raise AlreadyApproved("This line is already approved and cannot change.")
        if request.shown_version != line.version or request.shown_run_id != line.forecast_run_id:
            raise LineChanged("The line changed since it was shown. Reload before saving.")
        if action == APPROVE:
            new_value = round_half_up(line.current_value)
            reason = None
        return self._changes.append(NewRecord(
            request_id=request_id,
            store_id=store.store_id,
            region=store.region,
            category=line.category,
            week_start=line.week_start,
            version=line.version + 1,
            action=action,
            original_value=line.current_value,
            new_value=new_value,
            model_value=line.model_value,
            model_low=line.low,
            model_high=line.high,
            reason=reason,
            forecast_run_id=line.forecast_run_id,
            created_by=fresh.user_name,
        ))

    # ---- checks ----

    @staticmethod
    def _require_user(user: UserContext) -> None:
        if user is None or not user.user_name:
            raise NotSignedIn("Sign in to use the app.")

    def _require_store(self, user: UserContext, store_id: str) -> Store:
        self._require_user(user)
        store = user.stores.get(store_id)
        if store is None:  # the same answer for a store of another region and for one that does not exist
            raise NotAllowed("You do not have access to this store.")
        return store

    def _require_week(self, store_id: str, week_start: date) -> None:
        if week_start not in self._lakehouse.reviewable_weeks(store_id):
            raise InvalidInput("This week cannot be reviewed.")

    @staticmethod
    def _parse_request_id(request_id: object) -> str:
        try:
            return str(uuid.UUID(str(request_id)))
        except ValueError:
            raise InvalidInput("The request identifier is not valid.") from None
