"""Rules and messages of the prediction demo: one attempt, and no number for any failure."""
from __future__ import annotations

import json
from dataclasses import dataclass

STANDIN_WARNING = "Stand-in answer, not the champion model"
ROW_LABELS = {
    "standin": "Stand-in row, built from the committed sample data",
    "offline_table": "Offline row of `pos_forecast_features` for the same key. It is not the row the endpoint looked up and "
                     "can differ between a table build and its publish.",
}


class TimedOut(Exception):
    pass


class NotReachable(Exception):
    pass


@dataclass(frozen=True)
class Key:
    store_id: str
    product_id: str
    sale_date: str


@dataclass(frozen=True)
class Forecast:
    units: float
    p10: float
    p90: float


@dataclass(frozen=True)
class RowRead:
    """``values`` of the feature row, or None with the reason it is unavailable."""

    values: dict | None
    reason: str = ""


@dataclass(frozen=True)
class Result:
    key: Key
    forecast: Forecast | None = None
    message: str = ""
    standin_warning: str = ""
    row: RowRead | None = None
    row_label: str = ""


def _forecast(body: str) -> Forecast | None:
    try:
        predictions = json.loads(body)["predictions"]
        if len(predictions) != 1:
            return None
        values = [predictions[0][name] for name in ("forecast_units", "p10", "p90")]
    except (ValueError, KeyError, TypeError, IndexError):
        return None
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values):
        return None
    return Forecast(*(float(value) for value in values))


def _refusal(status: int, body: str) -> str:
    if status == 400 and "feature date out of horizon" in body:
        return "No forecast: that day is outside the days the endpoint can score."
    if status == 400 and "no features for store_id, product_id, sale_date" in body:
        return "No forecast: the endpoint has no features for this store, product and day."
    if status in (401, 403):
        return "No forecast: the token was rejected or has expired."
    if status == 404:
        return "No forecast: nothing answers at this path (404); check FORECAST_ENDPOINT_URL."
    if status == 429:
        return "No forecast: the endpoint is busy (429); wait and submit again."
    if status == 408 or status >= 500:
        return f"No forecast: the endpoint failed ({status}); it may be starting, submit again."
    return f"No forecast: the endpoint rejected the request ({status})."


def predict(settings, key: Key, invoke, read_row) -> Result:
    """``invoke(settings, key)`` gives ``(status, body)``; ``read_row(settings, key)`` gives a :class:`RowRead`."""
    try:
        status, body = invoke(settings, key)
    except TimedOut:
        return Result(key, message="No forecast: no answer within 60 s; the endpoint may be starting from zero, submit again.")
    except NotReachable:
        hint = ("start the stand-in with `python apps/forecast_demo/standin.py`" if settings.standin
                else "check FORECAST_ENDPOINT_URL")
        return Result(key, message=f"No forecast: the endpoint is not reachable; {hint}.")
    forecast = _forecast(body) if status == 200 else None
    if forecast is None:
        return Result(key, message=_refusal(status, body))
    return Result(key, forecast, standin_warning=STANDIN_WARNING if settings.standin else "", row=read_row(settings, key),
                  row_label=ROW_LABELS[settings.origin])
