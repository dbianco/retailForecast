"""The screen, run by Streamlit's test runner over patched sources."""
import datetime
import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

import demo_settings  # noqa: E402
import demo_sources  # noqa: E402
from demo_service import RowRead  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "apps" / "forecast_demo" / "app.py")


@pytest.fixture
def sources(monkeypatch):
    # Never the developer's .env or shell settings.
    monkeypatch.setattr(demo_settings, "read_environment", lambda *args, **kwargs: {})
    state = {"row": RowRead({"store_id": "S01", "lag_28": 4.0}), "asked": []}

    def invoke(settings, key):
        state["asked"].append(key)
        if key.sale_date > "2026-12-28":
            return 400, '{"message": "feature date out of horizon"}'
        return 200, json.dumps({"predictions": [{"forecast_units": 12.3, "p10": 7.0, "p90": 18.5}]})

    monkeypatch.setattr(demo_sources, "invoke", invoke)
    monkeypatch.setattr(demo_sources, "read_row", lambda settings, key: state["row"])
    return state


def submit(day=None):
    screen = AppTest.from_file(APP, default_timeout=30).run()
    if day:
        screen.date_input[0].set_value(day)
    screen.button[0].click()
    screen.run()
    assert not screen.exception
    return screen


def shown(screen):
    return " ".join([m.value for m in screen.markdown] + [c.value for c in screen.caption])


def test_a_valid_submit_shows_point_range_warning_and_row(sources):
    screen = submit()
    assert sources["asked"][0].sale_date == "2026-11-24"
    assert [m.value for m in screen.metric] == ["12.3", "7.0 to 18.5"]
    assert screen.warning[0].value == "Stand-in answer, not the champion model"
    assert "units for the whole day" in shown(screen)
    assert "S01" in shown(screen) and "2026-11-24" in shown(screen)
    assert "Stand-in row, built from the committed sample data" in shown(screen)
    assert len(screen.dataframe) == 1


def test_an_out_of_window_date_shows_the_refusal_and_no_number(sources):
    screen = submit(datetime.date(2027, 1, 15))
    assert "outside the days" in screen.error[0].value
    assert not screen.metric and not screen.dataframe


def test_an_unavailable_row_keeps_the_forecast(sources):
    sources["row"] = RowRead(None, "no permission")
    screen = submit()
    assert screen.metric[0].value == "12.3"
    assert "unavailable: no permission" in screen.info[0].value
    assert not screen.dataframe


def test_a_bad_setting_names_it(sources, monkeypatch):
    monkeypatch.setattr(demo_settings, "read_environment", lambda *args, **kwargs: {"DATABRICKS_PROFILE": "DEFAULT"})
    screen = AppTest.from_file(APP, default_timeout=30).run()
    assert "DATABRICKS_PROFILE" in screen.error[0].value
    assert not screen.button
