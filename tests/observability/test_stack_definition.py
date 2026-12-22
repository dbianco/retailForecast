"""The committed stack (F13, FR-001 to FR-004, FR-010, FR-015): services, loopback ports, no literal secret, dashboard."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

LOCAL = Path(__file__).resolve().parents[2] / "observability" / "local"


def compose() -> dict:
    return yaml.safe_load((LOCAL / "compose.yml").read_text())


def test_the_stack_has_exactly_the_five_services():
    assert set(compose()["services"]) == {"prometheus", "grafana", "alertmanager", "webhook", "lag-exporter"}


def test_every_published_port_binds_loopback():
    ports = [port for service in compose()["services"].values() for port in service.get("ports", [])]

    assert len(ports) == 3
    assert all(port.startswith("127.0.0.1:") for port in ports)


def test_images_are_pinned_to_exact_versions():
    for service in compose()["services"].values():
        if "image" in service:
            assert re.search(r":v?\d+\.\d+\.\d+$", service["image"]), service["image"]


def test_no_literal_secret_and_no_personal_token():
    text = (LOCAL / "compose.yml").read_text()

    assert "DATABRICKS_TOKEN" not in text
    for service in compose()["services"].values():
        for name, value in service.get("environment", {}).items():
            if re.search(r"SECRET|PASSWORD|API_KEY", name):
                assert str(value).startswith("${"), name
    for line in (LOCAL / ".env.example").read_text().splitlines():
        if re.match(r"\w*(SECRET|PASSWORD|API_KEY)\w*=", line):
            assert line.endswith("="), line
    assert not re.search(r"^DATABRICKS_TOKEN=", (LOCAL / ".env.example").read_text(), flags=re.M)


def test_the_dashboard_has_the_five_panels_with_the_main_ones_first():
    panels = json.loads((LOCAL / "dashboards" / "retail-core.json").read_text())["panels"]

    assert [(p["title"], [t["expr"] for t in p["targets"]], p["fieldConfig"]["defaults"]["noValue"]) for p in panels] == [
        ("Publish rate per minute", ["rate(retail_adapter_events_published_total[1m]) * 60"], "no data"),
        ("Consumer offset age", ["retail_stream_newest_record_age_seconds"], "no data"),
        ("Records waiting", ["retail_stream_records_waiting"], "unknown"),
        ("Reconciliation difference",
         ["retail_reconciliation_units_delta", "retail_reconciliation_bad_rows"], "not available"),
        ("Collection status",
         ["up", "retail_lag_collect_success", "retail_reconciliation_collect_success"], "down"),
    ]
