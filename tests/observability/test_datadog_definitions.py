"""The committed Datadog dashboard and monitor (F13b, FR-011, FR-013). Whether Datadog accepts them is gate D3."""
from __future__ import annotations

import json
from pathlib import Path

DATADOG = Path(__file__).resolve().parents[2] / "observability" / "datadog"


def definition(name: str) -> dict:
    return json.loads((DATADOG / name).read_text())


def widgets() -> dict:
    found = (w["definition"] for w in definition("retail-full.json")["widgets"])
    return {w["title"]: w for w in found if "title" in w}


def queries(widget: dict) -> list:
    return [query["query"] for request in widget["requests"] for query in request["queries"]]


def test_the_dashboard_shows_what_the_requirement_lists():
    found = widgets()

    rate = found["Published per minute (empty for short runs)"]
    assert "monotonic_diff" in rate["requests"][0]["formulas"][0]["formula"]
    assert "retail.adapter.events.published" in queries(rate)[0]
    assert "retail.adapter.events.published" in queries(found["Published total"])[0]
    assert "retail.adapter.events.failed" in queries(found["Failed total"])[0]
    age = found["Stream offset age (seconds)"]
    assert "retail.stream.offset_age_seconds{source:local}" in queries(age)[0]
    assert age["markers"][0]["value"] == "y = 300"
    assert "retail.stream.records_waiting{source:local}" in queries(found["Records waiting"])[0]
    assert found["Adapter log stream"]["requests"][0]["query"] == {"data_source": "logs_stream",
                                                                   "query_string": "service:pos-adapter"}
    assert found["Publish traces"]["requests"][0]["query"]["data_source"] == "trace_stream"


def test_the_lag_widgets_do_not_fill_gaps():
    for title in ("Stream offset age (seconds)", "Records waiting"):
        assert all(query.endswith(".fill(null)") for query in queries(widgets()[title])), title


def test_the_monitor_mirrors_the_local_alert_and_notifies_nobody():
    monitor = definition("monitor.json")

    assert monitor["name"] == "retail_stream_lag_exceeds_5m"
    assert monitor["type"] == "metric alert"
    assert monitor["query"] == "max(last_1m):max:retail.stream.offset_age_seconds{source:local} > 300"
    assert monitor["options"]["require_full_window"] is False
    assert monitor["options"]["on_missing_data"] == "resolve"
    assert monitor["options"]["thresholds"] == {"critical": 300}
    assert monitor["tags"] == ["managed_by:retail-f13b"]
    assert "@" not in monitor["message"]


def test_the_dashboard_says_what_the_rate_widget_cannot_show():
    """The totals are gauges that restart with each run, so the difference between minutes is not a count of events."""
    notes = [w["definition"]["content"] for w in definition("retail-full.json")["widgets"]
             if w["definition"]["type"] == "note"]

    (note,) = notes
    for said in ("shorter than a minute shows no bar", "first minute of a run is never counted", "totals"):
        assert said in note
