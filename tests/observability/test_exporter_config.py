"""Exporter settings (F13, contracts/configuration.md): defaults, what the workspace path requires, no secret in text."""
from __future__ import annotations

import pytest

import lag_exporter as exporter
from stream_ingest_lib import ConfigurationError

SECRET = "s3cret-value"
WORKSPACE = {
    "LAG_SOURCE": "workspace", "DATABRICKS_HOST": "https://example.cloud.databricks.com",
    "DATABRICKS_CLIENT_ID": "client-id", "DATABRICKS_CLIENT_SECRET": SECRET, "WAREHOUSE_ID": "w1",
}


def test_the_local_defaults():
    config = exporter.load_config({})

    assert (config.source, config.lag_interval, config.reconciliation_interval) == ("local", 5, 900)
    assert (config.kafka_docker_port, config.reconciliation_enabled) == (9094, False)


def test_the_workspace_defaults_to_a_minute_and_enables_reconciliation():
    config = exporter.load_config(WORKSPACE)

    assert (config.source, config.lag_interval, config.reconciliation_enabled) == ("workspace", 60, True)
    assert SECRET not in repr(config)


def test_empty_values_are_not_set():
    config = exporter.load_config({"LAG_SOURCE": "", "LAG_INTERVAL_SECONDS": " ", "DATABRICKS_HOST": ""})

    assert (config.source, config.lag_interval) == ("local", 5)


def test_credentials_enable_reconciliation_on_the_local_source():
    assert exporter.load_config({**WORKSPACE, "LAG_SOURCE": "local"}).reconciliation_enabled


@pytest.mark.parametrize("missing", ["DATABRICKS_HOST", "DATABRICKS_CLIENT_ID", "DATABRICKS_CLIENT_SECRET", "WAREHOUSE_ID"])
def test_the_workspace_source_needs_host_credentials_and_warehouse(missing):
    with pytest.raises(ConfigurationError, match=missing) as error:
        exporter.load_config({k: v for k, v in WORKSPACE.items() if k != missing})

    assert SECRET not in str(error.value)


def test_a_personal_token_is_refused_on_the_workspace_source():
    with pytest.raises(ConfigurationError, match="DATABRICKS_TOKEN") as error:
        exporter.load_config({**WORKSPACE, "DATABRICKS_TOKEN": "pat-value"})

    assert "pat-value" not in str(error.value) and SECRET not in str(error.value)


@pytest.mark.parametrize("env", [
    {"LAG_SOURCE": "cloud"}, {"LAG_INTERVAL_SECONDS": "0"}, {"RECONCILIATION_INTERVAL_SECONDS": "often"},
    {"KAFKA_DOCKER_PORT": "nine"}, {**WORKSPACE, "DATABRICKS_HOST": "http://example.com"},
])
def test_an_invalid_value_is_refused(env):
    with pytest.raises(ConfigurationError):
        exporter.load_config(env)


def test_main_exits_2_on_a_configuration_error(monkeypatch, caplog):
    monkeypatch.setenv("LAG_SOURCE", "workspace")
    monkeypatch.setenv("DATABRICKS_CLIENT_SECRET", SECRET)

    assert exporter.main() == 2
    assert SECRET not in caplog.text
