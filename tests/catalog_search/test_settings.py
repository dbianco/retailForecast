"""F15: settings of the app: never the DEFAULT profile, valid names, a safe default mode."""
import pytest

from settings import SettingsError, load, load_env_file

CLOUD = {"DATABRICKS_HOST": "https://x.cloud.databricks.com", "DATABRICKS_PROFILE": "retail-demo", "WAREHOUSE_ID": "abc"}


def test_defaults_to_offline_with_no_configuration():
    settings = load({})
    assert settings.mode == "offline" and (settings.catalog, settings.schema) == ("workspace", "retail_demo")


@pytest.mark.parametrize("profile", ["DEFAULT", "default", " Default "])
@pytest.mark.parametrize("mode", ["offline", "index", "fallback"])
def test_the_default_profile_is_rejected_in_every_mode(profile, mode):
    with pytest.raises(SettingsError, match="DEFAULT"):
        load({**CLOUD, "CATALOG_SEARCH_MODE": mode, "DATABRICKS_PROFILE": profile})


@pytest.mark.parametrize("mode, drop", [("index", "DATABRICKS_PROFILE"), ("index", "DATABRICKS_HOST"),
                                         ("fallback", "WAREHOUSE_ID"), ("fallback", "DATABRICKS_PROFILE")])
def test_workspace_modes_need_their_settings(mode, drop):
    environ = {**CLOUD, "CATALOG_SEARCH_MODE": mode}
    environ.pop(drop)
    with pytest.raises(SettingsError, match=drop):
        load(environ)


def test_index_mode_needs_no_warehouse():
    environ = {**CLOUD, "CATALOG_SEARCH_MODE": "index"}
    environ.pop("WAREHOUSE_ID")
    assert load(environ).mode == "index"


@pytest.mark.parametrize("key, value", [("CATALOG", "a b"), ("SCHEMA", "x;drop"), ("CATALOG", "a.b")])
def test_catalog_and_schema_names_are_validated(key, value):
    with pytest.raises(SettingsError):
        load({key: value})


def test_an_unknown_mode_is_rejected():
    with pytest.raises(SettingsError):
        load({"CATALOG_SEARCH_MODE": "magic"})


def test_env_file(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# comment\n\nCATALOG_SEARCH_MODE=fallback\nWAREHOUSE_ID='abc'\n")
    assert load_env_file(path) == {"CATALOG_SEARCH_MODE": "fallback", "WAREHOUSE_ID": "abc"}
    assert load_env_file(tmp_path / "missing") == {}
