"""Settings of the demo (contracts/configuration.md)."""
import pytest

import demo_settings

STANDIN = "http://127.0.0.1:8077/invocations"


def test_defaults_point_at_the_standin():
    settings = demo_settings.load({})
    assert (settings.url, settings.token, settings.catalog, settings.schema) == (STANDIN, "", "workspace", "retail_demo")
    assert settings.standin and settings.origin == "standin"


def test_environment_wins_over_env_file_and_empty_means_not_set(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nFORECAST_ENDPOINT_URL=https://adb.example.com/x\nFORECAST_ENDPOINT_TOKEN='tok'\n"
                        "CATALOG=main\nSCHEMA=\n")
    environ = {"FORECAST_ENDPOINT_URL": STANDIN, "CATALOG": "", "OTHER": "x"}
    merged = demo_settings.read_environment(env_file, environ)
    settings = demo_settings.load(merged)
    assert (settings.url, settings.token, settings.catalog, settings.schema) == (STANDIN, "tok", "main", "retail_demo")

    from_file = demo_settings.load(demo_settings.read_environment(env_file, {"FORECAST_ENDPOINT_URL": ""}))
    assert from_file.url == "https://adb.example.com/x" and not from_file.standin
    assert from_file.origin == "offline_table"


def test_a_missing_env_file_is_fine(tmp_path):
    assert demo_settings.read_environment(tmp_path / "none", {"SCHEMA": "s"}) == {"SCHEMA": "s"}


@pytest.mark.parametrize("profile", ["DEFAULT", "default"])
def test_refuses_the_default_profile(profile):
    with pytest.raises(demo_settings.SettingsError, match="DATABRICKS_PROFILE"):
        demo_settings.load({"DATABRICKS_PROFILE": profile})


@pytest.mark.parametrize("name", ["CATALOG", "SCHEMA"])
def test_refuses_other_characters_in_names(name):
    with pytest.raises(demo_settings.SettingsError, match=name):
        demo_settings.load({name: "a;drop"})


@pytest.mark.parametrize("url", ["http://example.com/x", "ftp://localhost/x", "https://u:pw-url@example.com/x",
                                 "http://127.0.0.1.example.com/x", "localhost:8077", "http://localhost:port/x"])
def test_url_rules(url):
    with pytest.raises(demo_settings.SettingsError, match="FORECAST_ENDPOINT_URL") as error:
        demo_settings.load({"FORECAST_ENDPOINT_URL": url, "FORECAST_ENDPOINT_TOKEN": "s3cret"})
    assert "pw-url" not in str(error.value) and "s3cret" not in str(error.value)


@pytest.mark.parametrize("url", ["http://localhost:1/x", "http://[::1]:1/x", "https://127.0.0.1/x"])
def test_loopback_needs_no_token(url):
    assert demo_settings.load({"FORECAST_ENDPOINT_URL": url}).standin


def test_another_host_needs_a_token_and_the_token_is_never_shown():
    with pytest.raises(demo_settings.SettingsError, match="FORECAST_ENDPOINT_TOKEN"):
        demo_settings.load({"FORECAST_ENDPOINT_URL": "https://example.com/x"})
    settings = demo_settings.load({"FORECAST_ENDPOINT_URL": "https://example.com/x", "FORECAST_ENDPOINT_TOKEN": "s3cret"})
    assert settings.token == "s3cret" and "s3cret" not in repr(settings)
    with pytest.raises(demo_settings.SettingsError) as error:
        demo_settings.load({"FORECAST_ENDPOINT_TOKEN": "abc def"})
    assert "abc" not in str(error.value)
