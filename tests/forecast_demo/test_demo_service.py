"""Rules and messages of the demo (contracts/demo-screen.md)."""
import json

import pytest

import demo_service
import demo_settings
from demo_service import Key, NotReachable, RowRead, TimedOut

KEY = Key("S04", "P001", "2026-12-05")
FORECAST = json.dumps({"predictions": [{"forecast_units": 12.3, "p10": 7.0, "p90": 18.5}]})
ROW = {"store_id": "S04", "lag_28": None}


class Sources:
    def __init__(self, reply=(200, FORECAST), row=None):
        self.reply, self.row = reply, row or RowRead(ROW)
        self.invocations, self.reads = [], []

    def invoke(self, settings, key):
        self.invocations.append(key)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def read_row(self, settings, key):
        self.reads.append(key)
        return self.row


def predict(sources, url=""):
    environ = {"FORECAST_ENDPOINT_URL": url, "FORECAST_ENDPOINT_TOKEN": "s3cret"} if url else {}
    return demo_service.predict(demo_settings.load(environ), KEY, sources.invoke, sources.read_row)


def test_a_forecast_with_its_row_and_the_standin_warning():
    sources = Sources()
    result = predict(sources)
    assert result.key == KEY and result.message == ""
    assert (result.forecast.units, result.forecast.p10, result.forecast.p90) == (12.3, 7.0, 18.5)
    assert result.standin_warning == "Stand-in answer, not the champion model"
    assert result.row == RowRead(ROW)
    assert result.row_label == "Stand-in row, built from the committed sample data"
    assert sources.invocations == [KEY] and sources.reads == [KEY]


def test_a_real_endpoint_has_no_warning_and_labels_the_offline_row():
    result = predict(Sources(), url="https://example.com/invocations")
    assert result.standin_warning == ""
    assert result.row_label.startswith("Offline row of `pos_forecast_features` for the same key.")
    assert "not the row the endpoint looked up" in result.row_label


@pytest.mark.parametrize("reply, message", [
    ((400, '{"message": "feature date out of horizon: x"}'), "outside the days"),
    ((400, '{"message": "no features for store_id, product_id, sale_date: a"}'), "no features"),
    (TimedOut(), "no answer within 60 s; the endpoint may be starting from zero, submit again"),
    ((429, ""), "the endpoint is busy (429); wait and submit again"),
    ((500, ""), "the endpoint failed (500); it may be starting, submit again"),
    ((503, ""), "the endpoint failed (503); it may be starting, submit again"),
    ((401, ""), "the token was rejected or has expired"),
    ((403, ""), "the token was rejected or has expired"),
    ((404, ""), "nothing answers at this path (404); check FORECAST_ENDPOINT_URL"),
    ((400, '{"message": "feature schema differs"}'), "the endpoint rejected the request (400)"),
    ((200, "not json"), "the endpoint rejected the request (200)"),
    ((200, '{"predictions": []}'), "the endpoint rejected the request (200)"),
    ((200, '{"predictions": [{"forecast_units": "1", "p10": 0, "p90": 2}]}'), "the endpoint rejected the request (200)"),
    ((200, "[]"), "the endpoint rejected the request (200)"),
    ((307, ""), "the endpoint rejected the request (307)"),
    (NotReachable(), "python apps/forecast_demo/standin.py"),
])
def test_every_failure_shows_a_message_and_no_number(reply, message):
    sources = Sources(reply=reply)
    result = predict(sources)
    assert message in result.message
    assert result.forecast is None and result.row is None and result.standin_warning == ""
    assert len(sources.invocations) == 1 and sources.reads == []


def test_not_reachable_on_a_real_endpoint_says_to_check_the_url():
    result = predict(Sources(reply=NotReachable()), url="https://example.com/invocations")
    assert "check FORECAST_ENDPOINT_URL" in result.message
    assert "s3cret" not in result.message and "example.com" not in result.message


@pytest.mark.parametrize("reason", ["not configured", "no permission", "no row", "read failed"])
def test_an_unavailable_row_keeps_the_forecast(reason):
    result = predict(Sources(row=RowRead(None, reason)))
    assert result.forecast is not None
    assert result.row.values is None and result.row.reason == reason
