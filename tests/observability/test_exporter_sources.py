"""How the exporter calls F12's ``measure_lag`` (F13, research R5): cloud settings never leak into a local collection."""
from __future__ import annotations

import os

import lag_exporter as exporter
from stream_ingest_lib import settings_from_env

CLOUD = {
    "KAFKA_BOOTSTRAP_SERVERS": "broker.example:9092", "KAFKA_API_KEY": "k", "KAFKA_API_SECRET": "ks",
    "SCHEMA_REGISTRY_URL": "https://registry.example", "SCHEMA_REGISTRY_API_KEY": "r", "SCHEMA_REGISTRY_API_SECRET": "rs",
}


class Measure:
    def __call__(self, source, env, **keywords):
        self.source, self.env, self.keywords = source, dict(env), keywords
        return {}


def test_exporter_sanitises_env_and_injects_offsets_for_local(monkeypatch):
    for name, value in CLOUD.items():
        monkeypatch.setenv(name, value)
    before = dict(os.environ)
    measure, read = Measure(), []
    config = exporter.load_config({"KAFKA_DOCKER_PORT": "19094", "STREAM_DIR": "/stream"})

    exporter.collect_lag(config, os.environ, measure=measure, offsets=read.append)

    assert measure.source == "local" and not set(CLOUD) & set(measure.env)
    assert measure.env["STREAM_DIR"] == "/stream"
    measure.keywords["offsets"](settings_from_env(measure.env))  # accepted by F12's local rules
    assert [s.bootstrap_servers for s in read] == ["host.docker.internal:19094"]
    assert not read[0].authenticated
    assert dict(os.environ) == before


def test_a_workspace_collection_passes_the_cloud_settings_and_keeps_the_stock_offsets():
    measure, statements = Measure(), object()
    config = exporter.load_config({
        "LAG_SOURCE": "workspace", "DATABRICKS_HOST": "https://x", "DATABRICKS_CLIENT_ID": "i",
        "DATABRICKS_CLIENT_SECRET": "s", "WAREHOUSE_ID": "w1"})

    exporter.collect_lag(config, CLOUD, measure=measure, statements=statements)

    assert measure.source == "workspace"
    assert {name: measure.env[name] for name in CLOUD} == CLOUD
    assert measure.keywords == {"warehouse_id": "w1", "statements": statements}


def test_the_workspace_client_can_only_use_the_observer_credentials(monkeypatch):
    built = {}

    class Client:
        def __init__(self, **keywords):
            built.update(keywords)
            self.statement_execution = "api"

    monkeypatch.setitem(__import__("sys").modules, "databricks.sdk", type("M", (), {"WorkspaceClient": Client}))
    config = exporter.load_config({
        "DATABRICKS_HOST": "https://x", "DATABRICKS_CLIENT_ID": "i", "DATABRICKS_CLIENT_SECRET": "s", "WAREHOUSE_ID": "w1"})

    assert exporter.statements_for(config) == "api"
    assert built == {"host": "https://x", "client_id": "i", "client_secret": "s", "auth_type": "oauth-m2m"}
