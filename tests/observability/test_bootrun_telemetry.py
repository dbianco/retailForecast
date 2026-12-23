"""What ``:pos-adapter:bootRun`` would be launched with (F13b). A Gradle dry run: nothing is compiled, fetched for the
agent or started. Skipped on a machine without a JDK.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def has_jdk() -> bool:
    try:
        return subprocess.run(["java", "-version"], capture_output=True, timeout=30).returncode == 0
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not has_jdk(), reason="needs a JDK for Gradle")

# Prints the settings of the configured bootRun task.
PROBE = """
gradle.taskGraph.whenReady { graph ->
    def run = graph.allTasks.find { it.path == ':pos-adapter:bootRun' }
    run.systemProperties.each { key, value -> println "PROBE property ${key}=${value}" }
    run.environment.each { key, value -> println "PROBE environment ${key}=${value}" }
}
"""


def dry_run(tmp_path: Path, **shell):
    probe = tmp_path / "probe.gradle"
    probe.write_text(PROBE)
    prefixes = ("OTEL_", "DD_", "OBSERVABILITY_", "TEMPO_")
    env = {key: value for key, value in os.environ.items() if not key.startswith(prefixes)}
    env.update(shell)
    done = subprocess.run(["./gradlew", "--quiet", "--init-script", str(probe), ":pos-adapter:bootRun", "--dry-run"],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    found = {"property": {}, "environment": {}}
    for line in done.stdout.splitlines():
        if line.startswith("PROBE "):
            kind, _, pair = line[len("PROBE "):].partition(" ")
            key, _, value = pair.partition("=")
            found[kind][key] = value
    return done, found


def test_local_mode_ignores_every_opentelemetry_variable_of_the_shell(tmp_path):
    done, found = dry_run(tmp_path, OBSERVABILITY_EXT="local", TEMPO_OTLP_PORT="14318",
                          OTEL_EXPORTER_OTLP_TRACES_ENDPOINT="https://collector.example/v1/traces",
                          OTEL_EXPORTER_OTLP_HEADERS="authorization=secret",
                          OTEL_EXPERIMENTAL_CONFIG_FILE="/elsewhere/otel.yaml")

    assert done.returncode == 0, done.stderr
    assert found["property"]["otel.exporter.otlp.traces.endpoint"] == "http://127.0.0.1:14318/v1/traces"
    assert found["property"]["otel.exporter.otlp.traces.protocol"] == "http/protobuf"
    assert not [key for key in found["environment"] if key.startswith("OTEL_")]


@pytest.mark.parametrize("extension", ["hosted", "Local"])
def test_an_unknown_extension_is_refused(tmp_path, extension):
    done, _ = dry_run(tmp_path, OBSERVABILITY_EXT=extension)

    assert done.returncode != 0
    assert "OBSERVABILITY_EXT must be one of none, local, datadog" in done.stderr


@pytest.mark.parametrize("extension, name", [("local", "TEMPO_OTLP_PORT"), ("datadog", "DD_APM_PORT")])
def test_a_port_that_would_change_the_host_is_refused(tmp_path, extension, name):
    done, _ = dry_run(tmp_path, OBSERVABILITY_EXT=extension, **{name: "@collector.example:80"})

    assert done.returncode != 0
    assert f"{name} must be a port number" in done.stderr


@pytest.mark.parametrize("extension", ["", "none"])
def test_without_an_extension_nothing_is_set(tmp_path, extension):
    done, found = dry_run(tmp_path, OBSERVABILITY_EXT=extension)

    assert done.returncode == 0, done.stderr
    assert not [key for key in found["property"] if key.startswith("otel.")]
