"""F15: the screen in offline mode, run by Streamlit's test runner. The text sent is the text on screen at the click."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "apps" / "catalog_search" / "app.py")


@pytest.fixture
def screen(monkeypatch):
    import streamlit

    monkeypatch.setenv("CATALOG_SEARCH_MODE", "offline")
    monkeypatch.delenv("DATABRICKS_PROFILE", raising=False)
    streamlit.cache_resource.clear()
    return AppTest.from_file(APP, default_timeout=30).run()


def test_the_screen_starts_with_the_note_and_no_results(screen):
    assert not screen.exception
    assert any("Only product name, category and description" in c.value for c in screen.caption)
    assert len(screen.dataframe) == 0


def test_a_search_shows_ten_products_and_the_offline_label(screen):
    screen.text_input[0].set_value("whole milk dairy")
    screen.button[0].click().run()
    assert not screen.exception
    assert len(screen.dataframe[0].value) == 10
    assert any("offline demo (word overlap, not semantic)" in w.value for w in screen.warning)
    assert len(screen.expander) == 1


def test_an_empty_query_asks_for_text(screen):
    screen.text_input[0].set_value("   ")
    screen.button[0].click().run()
    assert [i.value for i in screen.info] == ["Type what you are looking for."] and len(screen.dataframe) == 0


def test_the_default_profile_is_refused(monkeypatch):
    import streamlit

    monkeypatch.setenv("DATABRICKS_PROFILE", "DEFAULT")
    streamlit.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert any("DEFAULT" in e.value for e in at.error)


def test_an_empty_query_in_a_workspace_mode_does_not_build_the_backend(monkeypatch):
    import streamlit

    monkeypatch.setenv("CATALOG_SEARCH_MODE", "index")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_PROFILE", "no-such-profile")  # building the backend would fail with "unavailable"
    streamlit.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input[0].set_value("   ")
    at.button[0].click().run()
    assert [i.value for i in at.info] == ["Type what you are looking for."] and not at.error
