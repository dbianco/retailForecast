"""Settings and Kafka options of the stream ingest (F12): contracts/configuration.md. No Spark."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

import stream_ingest_lib as ingest

SECRETS = {
    "KAFKA_API_KEY": "kafka-key-value",
    "KAFKA_API_SECRET": "kafka-secret-value",
    "SCHEMA_REGISTRY_API_KEY": "registry-key-value",
    "SCHEMA_REGISTRY_API_SECRET": "registry-secret-value",
}
CLOUD = {
    "KAFKA_BOOTSTRAP_SERVERS": "broker.example.com:9092",
    "SCHEMA_REGISTRY_URL": "https://registry.example.com",
    **SECRETS,
}


def test_defaults_are_the_local_plaintext_stack():
    settings = ingest.settings_from_env({"KAFKA_BOOTSTRAP_SERVERS": "", "STREAM_DIR": ""})

    assert settings.bootstrap_servers == "localhost:9092"
    assert settings.topic == "retail.sales.line.v1"
    assert settings.registry_url == "http://localhost:8081"
    assert settings.stream_dir == "tmp/stream"
    assert settings.authenticated is False


def test_names_are_read_from_the_environment():
    settings = ingest.settings_from_env({
        "KAFKA_BOOTSTRAP_SERVERS": "127.0.0.1:19092", "KAFKA_TOPIC_SALES": "other", "STREAM_DIR": "/x",
        "SCHEMA_REGISTRY_URL": "http://localhost:18081",
    })

    assert (settings.bootstrap_servers, settings.topic, settings.stream_dir, settings.registry_url) == (
        "127.0.0.1:19092", "other", "/x", "http://localhost:18081")
    assert settings.authenticated is False


def test_all_secrets_and_urls_give_the_authenticated_mode():
    settings = ingest.settings_from_env(CLOUD)

    assert settings.authenticated is True
    assert ingest.registry_config(settings) == {
        "url": "https://registry.example.com", "basic.auth.user.info": "registry-key-value:registry-secret-value"}


@pytest.mark.parametrize("missing", [*SECRETS, "KAFKA_BOOTSTRAP_SERVERS", "SCHEMA_REGISTRY_URL"])
def test_a_missing_value_is_named_and_no_secret_is_printed(missing):
    env = {k: v for k, v in CLOUD.items() if k != missing}

    with pytest.raises(ingest.ConfigurationError) as caught:
        ingest.settings_from_env(env)

    assert missing in str(caught.value)
    assert not any(value in str(caught.value) for value in SECRETS.values())


def test_a_key_on_localhost_requires_everything():
    with pytest.raises(ingest.ConfigurationError, match="KAFKA_API_SECRET"):
        ingest.settings_from_env({"KAFKA_API_KEY": "kafka-key-value"})


def test_a_remote_broker_without_keys_is_not_plaintext():
    with pytest.raises(ingest.ConfigurationError, match="KAFKA_API_KEY"):
        ingest.settings_from_env({"KAFKA_BOOTSTRAP_SERVERS": "localhost:9092,broker.example.com:9092"})


def test_the_authenticated_registry_must_be_https():
    with pytest.raises(ingest.ConfigurationError, match="https"):
        ingest.settings_from_env({**CLOUD, "SCHEMA_REGISTRY_URL": "http://registry.example.com"})


def test_settings_repr_holds_no_secret():
    text = repr(ingest.settings_from_env(CLOUD))

    assert not any(value in text for value in SECRETS.values())


@pytest.mark.parametrize("env", [{}, CLOUD], ids=["plaintext", "authenticated"])
def test_both_modes_start_from_the_earliest_offset_and_fail_on_data_loss(env):
    options = ingest.kafka_options(ingest.settings_from_env(env))

    assert options["startingOffsets"] == "earliest"
    assert options["failOnDataLoss"] == "true"
    assert options["subscribe"] == "retail.sales.line.v1"


def test_plaintext_options_have_no_security_settings():
    options = ingest.kafka_options(ingest.settings_from_env({}))

    assert not [key for key in options if "sasl" in key or "security" in key]


def test_authenticated_options_use_sasl_ssl_plain():
    options = ingest.kafka_options(ingest.settings_from_env(CLOUD))

    assert options["kafka.security.protocol"] == "SASL_SSL"
    assert options["kafka.sasl.mechanism"] == "PLAIN"
    assert options["kafka.sasl.jaas.config"] == (
        "org.apache.kafka.common.security.plain.PlainLoginModule required "
        'username="kafka-key-value" password="kafka-secret-value";')


def test_quotes_and_backslashes_in_a_secret_are_escaped():
    options = ingest.kafka_options(ingest.settings_from_env({**CLOUD, "KAFKA_API_SECRET": 'a"b\\c'}))

    assert 'password="a\\"b\\\\c";' in options["kafka.sasl.jaas.config"]


def test_the_workspace_uses_secrets_and_the_shaded_jaas_class():
    stored = {
        "kafka_bootstrap_servers": "broker.example.com:9092", "kafka_api_key": "k", "kafka_api_secret": "s",
        "schema_registry_url": "https://registry.example.com", "schema_registry_api_key": "rk",
        "schema_registry_api_secret": "rs",
    }
    settings = ingest.settings_from_secrets(stored.__getitem__)
    options = ingest.kafka_options(settings, ingest.WORKSPACE_JAAS_PREFIX)

    assert settings.authenticated is True
    assert options["kafka.sasl.jaas.config"].startswith("kafkashaded.org.apache.kafka.")
    assert options["startingOffsets"] == "earliest"


def test_an_empty_workspace_secret_is_named():
    with pytest.raises(ingest.ConfigurationError, match="kafka_api_key"):
        ingest.settings_from_secrets(lambda key: "" if key == "kafka_api_key" else "https://x")


def test_the_runner_takes_its_source_options_only_from_the_shared_module():
    runner = (Path(__file__).resolve().parent.parent / "src" / "01b_stream_ingest.py").read_text()

    assert "stream_ingest_lib" in runner
    # No reader of its own and no source option set here (the failure message may still name them).
    assert not re.search(r"options?\(\s*[\"'](startingOffsets|failOnDataLoss|subscribe|kafka\.)", runner)
    assert not re.search(r"(startingOffsets|failOnDataLoss)\s*=", runner)
    assert "readStream" not in runner


def _runner():
    path = Path(__file__).resolve().parent.parent / "src" / "01b_stream_ingest.py"
    spec = importlib.util.spec_from_file_location("stream_ingest_runner", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("version", "accepted"), [
    ("17.0.12", True), ("21", True), ("25.0.5.1", True), ("25.0.3", True),
    ("25.0.2", False), ("24.0.2", False), ("27.0.1.1", False), ("1.8.0_402", False),
])
def test_the_runner_accepts_only_supported_java_versions(version, accepted):
    error = _runner().java_version_error(f'openjdk version "{version}" 2026-01-01')

    assert (error is None) is accepted


@pytest.mark.parametrize(("message", "code", "text"), [
    ("x.RegistryError: schema registry request failed (ConnectError)", 1, "schema registry"),
    ("x.RegistryError: schema registry refused the request (HTTP 401, code 40101)", 2, "schema registry"),
    ("org.apache.kafka.common.errors.SaslAuthenticationException: Authentication failed", 2, "credentials"),
    ("[KAFKA_DATA_LOSS.PARTITIONS_DELETED] partitions gone", 1, "make f12-reset"),
    ("java.lang.RuntimeException: boom hunter2", 1, "boom ***"),
])
def test_the_runner_maps_failures_to_exit_codes_without_secrets(message, code, text):
    result_code, result = _runner().describe_failure(message, ("hunter2",))

    assert (result_code, text in result) == (code, True)
    assert "hunter2" not in result


def test_the_runner_reads_env_file_and_the_environment_wins(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nSTREAM_DIR=from-file\nKAFKA_TOPIC_SALES=topic-from-file\n")
    monkeypatch.setenv("STREAM_DIR", "from-environment")
    monkeypatch.delenv("KAFKA_TOPIC_SALES", raising=False)

    values = _runner().load_env(env_file)

    assert (values["STREAM_DIR"], values["KAFKA_TOPIC_SALES"]) == ("from-environment", "topic-from-file")


def test_the_runner_reads_the_cause_chain_where_spark_keeps_udf_errors():
    class Captured(Exception):
        _cause = RuntimeError(
            '    raise RegistryError(f"schema registry request failed ({type(error).__name__})") from None\n'
            "x.RegistryError: schema registry request failed (ConnectError)")

    runner = _runner()

    code, message = runner.describe_failure(runner.failure_text(Captured("[STREAM_FAILED] query terminated")))

    assert code == 1 and message.startswith("schema registry request failed (ConnectError)")
