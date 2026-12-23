"""The hosted override, the Agent's configuration and the offline drill (F13b, FR-009, FR-019). No Docker."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

import ext

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "observability" / "local"
DATADOG = ROOT / "observability" / "datadog"
ADAPTER = ROOT / "adapters" / "pos-adapter"


class ComposeLoader(yaml.SafeLoader):
    """Compose's ``!reset`` tag loads as its plain value."""


ComposeLoader.add_constructor("!reset", lambda loader, node: loader.construct_sequence(node))


def load(path: Path) -> dict:
    return yaml.load(path.read_text(), Loader=ComposeLoader)


def hosted() -> dict:
    return load(LOCAL / "compose.ext-datadog.yml")


def openmetrics() -> dict:
    content = hosted()["configs"]["datadog_openmetrics"]["content"]
    return yaml.safe_load(content)["instances"][0]


ALLOWED = {
    "datadog-agent": {"DD_API_KEY", "DD_SITE", "DD_HOSTNAME", "DD_APM_ENABLED", "DD_APM_NON_LOCAL_TRAFFIC",
                      "DD_LOGS_ENABLED"},
    "dd-publisher": {"DD_API_KEY", "DD_SITE", "KAFKA_DOCKER_PORT", "KAFKA_TOPIC_SALES", "STREAM_DIR"},
}


def test_each_service_gets_only_what_the_contract_lists():
    services = hosted()["services"]

    assert set(services) == set(ALLOWED)
    for name, service in services.items():
        assert set(service["environment"]) == ALLOWED[name], name
    text = (LOCAL / "compose.ext-datadog.yml").read_text()
    assert not re.search(r"DATABRICKS|WAREHOUSE|KAFKA_API|SCHEMA_REGISTRY|KAFKA_BOOTSTRAP|DD_APP_KEY", text)
    assert "docker.sock" not in text


def test_no_key_is_literal_or_required_by_compose():
    text = (LOCAL / "compose.ext-datadog.yml").read_text()

    for service in hosted()["services"].values():
        assert service["environment"]["DD_API_KEY"] == "${DD_API_KEY:-}"
    assert not re.search(r"\$\{DD_\w+:?\?", text)


def test_the_only_published_port_is_the_trace_receiver_on_loopback():
    ports = [port for service in hosted()["services"].values() for port in service.get("ports", [])]

    assert ports == ["127.0.0.1:${DD_APM_PORT:-8126}:8126"]


def test_the_agent_image_is_pinned():
    assert hosted()["services"]["datadog-agent"]["image"] == "gcr.io/datadoghq/agent:7.87.0"


def test_the_agent_tails_the_adapters_log_file():
    source = yaml.safe_load((DATADOG / "agent" / "logs.yaml").read_text())["logs"][0]
    written = re.search(r"'LOGGING_FILE_NAME', '([^']+)'", (ADAPTER / "build.gradle").read_text()).group(1)
    volumes = hosted()["services"]["datadog-agent"]["volumes"]

    assert written.startswith("tmp/observability/logs/")
    assert "../../tmp/observability/logs:/var/log/adapter:ro" in volumes
    assert source["path"] == "/var/log/adapter/" + Path(written).name
    assert (source["type"], source["service"], source["start_position"]) == ("file", "pos-adapter", "beginning")


def test_the_scrape_matches_the_adapters_metrics_server():
    java = (ADAPTER / "src/main/java/com/retailforecast/pos/metrics/MetricsServer.java").read_text()
    instance = openmetrics()

    path = re.search(r'PATH = "([^"]+)"', java).group(1)
    assert instance["openmetrics_endpoint"] == "http://host.docker.internal:${ADAPTER_METRICS_PORT:-9404}" + path
    counters = {name.replace(".", "_") for name in re.findall(r'counter\("([^"]+)"', java)}
    collected = {key: value for entry in instance["metrics"] for key, value in entry.items()}
    assert set(collected) == counters
    assert {value["type"] for value in collected.values()} == {"gauge"}
    assert instance["min_collection_interval"] == 5
    assert instance["namespace"] == "retail"


def drill() -> dict:
    return load(DATADOG / "drill" / "compose.drill.yml")


def test_the_drill_cannot_reach_outside_and_uses_a_placeholder_key():
    agent = drill()["services"]["datadog-agent"]

    assert drill()["networks"] == {"drill": {"internal": True}, "default": {"internal": True}}
    assert set(hosted()["services"]) <= set(drill()["services"])
    assert {tuple(service["networks"]) for service in drill()["services"].values()} == {("drill",)}
    for name in hosted()["services"]:
        assert set(drill()["services"][name]["environment"]["DD_API_KEY"]) == {"0"}, name
    assert agent["ports"] == [] and agent["extra_hosts"] == []
    assert "host.docker.internal" in drill()["services"]["stand-in"]["networks"]["drill"]["aliases"]
    assert agent["volumes"] == ["../datadog/drill/samples:/var/log/adapter:ro"]


class FakeMachine:
    def __init__(self, root, code=0):
        self.local = root / "observability" / "local"
        self.env = {"DD_API_KEY": "real-key", "GRAFANA_ADMIN_PASSWORD": "real"}
        self.code, self.commands, self.environments = code, [], []

    def run(self, command, env=None) -> int:
        self.commands.append([str(part) for part in command])
        self.environments.append(env)
        return self.code if "wait" in command else 0


@pytest.mark.parametrize("code, expected", [(0, 0), (1, 1)])
def test_the_drill_runs_under_its_own_project_and_always_stops_its_containers(tmp_path, code, expected):
    machine = FakeMachine(tmp_path, code)

    assert ext.main(["drill"], machine) == expected
    assert all(command[:4] == ["docker", "compose", "-p", "retail-f13b-drill"] for command in machine.commands)
    assert machine.commands[0][-4:] == ["up", "-d", "datadog-agent", "stand-in"]
    assert machine.commands[-1][-3:] == ["down", "--volumes", "--remove-orphans"]
    assert all(set(env["DD_API_KEY"]) == {"0"} for env in machine.environments)


def test_the_publisher_service_runs_the_publisher_over_the_exporter_image():
    service = hosted()["services"]["dd-publisher"]

    assert service["build"] == "./exporters" and service["command"] == ["python", "publisher.py"]
    assert service["volumes"] == ["../datadog/publisher.py:/app/publisher.py:ro", "../../src:/app/src:ro",
                                  "${STREAM_DIR_HOST:-../../tmp/stream}:/stream:ro"]
