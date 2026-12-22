"""The screen, run by Streamlit's test runner over the fake repositories. It covers what only the screen can get wrong: a click
runs the script again with fresh data, so what is sent back must be what was on screen when the button was drawn."""
from pathlib import Path

import pytest
from fakes import FakeChangeStore, FakeLakehouse

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

import change_store  # noqa: E402
import lakehouse  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "apps" / "forecast_review" / "app.py")


@pytest.fixture
def changes(monkeypatch):
    import streamlit

    store = FakeChangeStore()
    store.ensure_schema = lambda: None
    source = FakeLakehouse()
    source.lines = source.lines[:1]  # one category
    monkeypatch.setattr(lakehouse, "from_environment", lambda token: source)
    monkeypatch.setattr(change_store, "lakebase_pool", lambda: None)
    monkeypatch.setattr(change_store, "PostgresChangeStore", lambda pool: store)
    streamlit.cache_resource.clear()
    yield store
    streamlit.cache_resource.clear()


def open_app():
    return AppTest.from_file(APP, default_timeout=30).run()


def adjust(screen, value, reason="Local festival"):
    screen.text_input[0].set_value(value)
    screen.text_area[0].set_value(reason)
    next(b for b in screen.button if b.label == "Save adjustment").click()
    return screen.run()


def approve(screen):
    next(b for b in screen.button if b.label == "Approve current value").click()
    return screen.run()


def errors(screen):
    assert not screen.exception
    return [e.value for e in screen.error]


def test_adjust_then_approve_locks_the_line(changes):
    screen = adjust(open_app(), "130")
    assert errors(screen) == [] and [s.value for s in screen.success] == ["Saved: Bebidas, value 130."]
    screen = approve(screen)
    assert [(r.action, r.new_value) for r in changes.stored] == [("adjust", 130), ("approve", 130)]
    assert not screen.button and not screen.text_input


@pytest.mark.parametrize("late", [lambda s: adjust(s, "150"), approve])
def test_a_session_showing_an_old_version_is_told_to_reload(changes, late):
    second = open_app()
    adjust(open_app(), "130")
    assert errors(late(second)) == ["The line changed since it was shown. Reload before saving."]
    assert [r.new_value for r in changes.stored] == [130]


def test_a_session_showing_an_open_line_cannot_edit_it_after_approval(changes):
    second = open_app()
    approve(open_app())
    assert errors(adjust(second, "150")) == ["This line is already approved and cannot change."]
    assert len(changes.stored) == 1


def test_a_value_outside_the_range_is_saved_with_a_warning(changes):
    screen = adjust(open_app(), "500")
    assert changes.stored[0].new_value == 500
    assert any("outside the low to high range" in w.value for w in screen.warning)
