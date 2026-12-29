"""The monitoring part of the Kafka lab (F21): the compose override, the scrape job, the dashboard and the metric table."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "observability" / "local"
METRICS_DOC = ROOT / "docs" / "kafka" / "monitoring.md"
LAB_METRICS = {
    "retail_kafka_broker_up", "retail_kafka_offline_partitions", "retail_kafka_under_replicated_partitions",
    "retail_kafka_group_lag", "retail_kafka_group_members", "retail_kafka_topic_end_offsets_total",
}


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def dashboard(name: str) -> dict:
    return json.loads((LOCAL / "dashboards" / name).read_text())


def metrics_of(board: dict) -> set[str]:
    names = set()
    for panel in board["panels"]:
        for target in panel["targets"]:
            expr = re.sub(r"\{[^}]*\}|\[[^\]]*\]|\"[^\"]*\"", "", target["expr"])
            names |= {n for n in re.findall(r"[A-Za-z_:][A-Za-z0-9_:]*", expr) if n.startswith("retail_") or n == "up"}
    return names


def test_the_override_adds_one_service_and_the_two_mounts_and_no_published_port():
    override = load(LOCAL / "compose.kafka-lab.yml")

    assert set(override["services"]) == {"kafka-lab-exporter", "prometheus"}
    exporter = override["services"]["kafka-lab-exporter"]
    assert exporter["build"] == "./exporters"
    assert "ports" not in exporter
    assert "./exporters/kafka_lab_exporter.py:/app/kafka_lab_exporter.py:ro" in exporter["volumes"]
    assert exporter["command"] == ["python", "kafka_lab_exporter.py"]
    assert "host.docker.internal:host-gateway" in exporter["extra_hosts"]
    mounts = override["services"]["prometheus"]["volumes"]
    assert mounts == ["./prometheus/kafka-lab.yml:/etc/prometheus/scrape.d/kafka-lab.yml:ro"]
    assert "ports" not in override["services"]["prometheus"]


def test_the_override_reads_no_cloud_setting():
    text = (LOCAL / "compose.kafka-lab.yml").read_text()

    for name in ("KAFKA_BOOTSTRAP_SERVERS", "KAFKA_API_KEY", "SCHEMA_REGISTRY", "DATABRICKS"):
        assert name not in text


def test_prometheus_reads_scrape_files_and_the_core_targets_are_unchanged():
    config = load(LOCAL / "prometheus" / "prometheus.yml")

    assert config["scrape_config_files"] == ["/etc/prometheus/scrape.d/*.yml"]
    assert [job["job_name"] for job in config["scrape_configs"]] == ["pos-adapter", "lag-exporter"]


def test_the_lab_scrape_job_is_kafka_lab_on_port_9109():
    scrape = load(LOCAL / "prometheus" / "kafka-lab.yml")

    assert [job["job_name"] for job in scrape["scrape_configs"]] == ["kafka-lab"]
    assert scrape["scrape_configs"][0]["static_configs"] == [{"targets": ["kafka-lab-exporter:9109"]}]


def test_the_lab_dashboard_uses_only_contract_metrics_and_shows_the_required_panels():
    board = dashboard("kafka-lab.json")

    assert board["title"] == "Kafka lab" and board["uid"] == "kafka-lab"
    assert metrics_of(board) <= LAB_METRICS
    assert LAB_METRICS <= metrics_of(board)
    expressions = " ".join(t["expr"] for p in board["panels"] for t in p["targets"])
    assert "rate(retail_kafka_topic_end_offsets_total" in expressions
    for panel in board["panels"]:
        assert panel["datasource"]["uid"] == "prometheus"
        assert "noValue" in panel["fieldConfig"]["defaults"]


def test_the_core_dashboard_is_not_the_one_that_changed():
    assert dashboard("retail-core.json")["title"] == "Retail core (F13)"


def documented_metrics() -> set[str]:
    rows = re.findall(r"^\| `([a-z_:]+)` \|", METRICS_DOC.read_text(), re.M)
    return set(rows)


def test_the_metric_table_matches_both_dashboards():
    on_dashboards = metrics_of(dashboard("retail-core.json")) | metrics_of(dashboard("kafka-lab.json"))

    assert documented_metrics() == on_dashboards
    assert "up" in documented_metrics()


def test_the_documents_name_the_dashboard_and_the_threshold_reason():
    guide = (ROOT / "docs" / "kafka" / "README.md").read_text()
    text = METRICS_DOC.read_text()

    assert '"Kafka lab"' in guide and '"Kafka lab"' in text
    assert "300 s" in text and "ten missed reads" in text
    assert "no alert" in text.lower()
    assert "demo's" in text


def test_the_makefile_has_the_monitoring_targets():
    makefile = (ROOT / "Makefile").read_text()

    assert re.search(r"^f21-monitoring:\n\t.*compose.kafka-lab.yml.*up -d --build", makefile, re.M)
    assert re.search(r"^f21-monitoring-down:\n\t.*--remove-orphans", makefile, re.M)
