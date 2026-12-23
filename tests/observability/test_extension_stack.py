"""The override files of the F13b extensions (FR-004, FR-005, FR-007, FR-008): local part. No Docker."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

LOCAL = Path(__file__).resolve().parents[2] / "observability" / "local"
PROVISIONING = LOCAL / "grafana" / "provisioning-ext"


class ComposeLoader(yaml.SafeLoader):
    """Compose's ``!reset`` and ``!override`` tags load as their plain value."""


def override(path: Path) -> dict:
    return yaml.load(path.read_text(), Loader=ComposeLoader)


def local() -> dict:
    return override(LOCAL / "compose.ext-local.yml")


def test_the_core_file_still_has_its_five_services():
    core = override(LOCAL / "compose.yml")

    assert set(core["services"]) == {"prometheus", "grafana", "alertmanager", "webhook", "lag-exporter"}


def test_every_published_port_of_the_local_extension_binds_loopback():
    ports = [port for service in local()["services"].values() for port in service.get("ports", [])]

    assert all(port.startswith("127.0.0.1:") for port in ports)


def test_images_are_pinned():
    for name, service in local()["services"].items():
        if "image" in service:
            assert re.search(r":v?\d+\.\d+\.\d+$", service["image"]), name


def test_alloy_reads_the_adapter_log_folder_read_only():
    assert "../../tmp/observability/logs:/var/log/adapter:ro" in local()["services"]["alloy"]["volumes"]
    assert '"/var/log/adapter/adapter.log"' in (LOCAL / "alloy" / "config.alloy").read_text()


def test_the_extension_grafana_has_its_own_provisioning_and_data():
    grafana = local()["services"]["grafana"]

    assert grafana["environment"]["GF_PATHS_PROVISIONING"] == "/etc/grafana/provisioning-ext"
    assert "grafana_data_ext:/var/lib/grafana" in grafana["volumes"]
    assert "./grafana/provisioning-ext:/etc/grafana/provisioning-ext:ro" in grafana["volumes"]
    assert "./dashboards-ext:/etc/grafana/dashboards-ext:ro" in grafana["volumes"]


def test_the_extension_loads_both_dashboard_folders():
    providers = yaml.safe_load((PROVISIONING / "dashboards" / "providers.yml").read_text())["providers"]
    mounted = {volume.split(":")[1] for volume in override(LOCAL / "compose.yml")["services"]["grafana"]["volumes"]}

    assert [p["options"]["path"] for p in providers] == ["/etc/grafana/dashboards", "/etc/grafana/dashboards-ext"]
    assert "/etc/grafana/dashboards" in mounted
    assert (LOCAL / "dashboards" / "retail-core.json").is_file()
    assert (LOCAL / "dashboards-ext" / "retail-signals.json").is_file()


def test_the_prometheus_source_equals_the_cores():
    core = [yaml.safe_load(path.read_text()) for path in (LOCAL / "grafana" / "provisioning" / "datasources").iterdir()]

    assert [yaml.safe_load((PROVISIONING / "datasources" / "prometheus.yml").read_text())] == core


def dashboard() -> dict:
    return json.loads((LOCAL / "dashboards-ext" / "retail-signals.json").read_text())


def test_the_logs_panel_searches_the_adapter():
    panel = dashboard()["panels"][0]

    assert panel["title"] == "Adapter log stream" and panel["type"] == "logs"
    assert panel["targets"][0]["expr"] == '{service="pos-adapter"}'
    assert panel["fieldConfig"]["defaults"]["noValue"] == "no data"
    assert dashboard()["refresh"] == "5s"


def test_alloy_sets_only_the_service_label():
    text = (LOCAL / "alloy" / "config.alloy").read_text()

    assert re.findall(r'"(\w+)"\s*=\s*"pos-adapter"', text) == ["service"]
    assert 'values = ["filename"]' in text
    assert "stage.labels" not in text and "external_labels" not in text


def test_tempo_takes_traces_on_loopback_only():
    tempo = local()["services"]["tempo"]

    assert tempo["ports"] == ["127.0.0.1:${TEMPO_OTLP_PORT:-4318}:4318"]
    config = yaml.safe_load((LOCAL / "tempo" / "tempo.yaml").read_text())
    assert config["distributor"]["receivers"]["otlp"]["protocols"]["http"]["endpoint"] == "0.0.0.0:4318"
    assert config["usage_report"]["reporting_enabled"] is False


def test_the_extension_has_the_three_data_sources():
    sources = [source for path in (PROVISIONING / "datasources").iterdir()
               for source in yaml.safe_load(path.read_text())["datasources"]]

    assert sorted(source["uid"] for source in sources) == ["loki", "prometheus", "tempo"]


def test_the_trace_panels_follow_the_picked_trace():
    panels = {panel["title"]: panel for panel in dashboard()["panels"]}
    recent, waterfall = panels["Recent publish traces"], panels["Trace waterfall"]
    distribution = panels["Publish duration distribution"]

    assert [variable["name"] for variable in dashboard()["templating"]["list"]] == ["trace_id"]
    assert recent["targets"][0]["query"] == '{ name = "sales.publish" } with (most_recent=true)'
    assert "var-trace_id=${__value.raw}" in json.dumps(recent["fieldConfig"])
    assert waterfall["type"] == "traces" and waterfall["targets"][0]["query"] == "${trace_id}"
    assert distribution["type"] == "heatmap"
    assert distribution["targets"][0]["query"] == '{ name = "sales.publish" } | histogram_over_time(duration)'
