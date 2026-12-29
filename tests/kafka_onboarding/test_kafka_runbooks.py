"""The runbooks of the Kafka lab (F21): structure, reproduce commands that exist, expected drill files, the index."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNBOOKS = ROOT / "docs" / "kafka" / "runbooks"
DRILLS = ROOT / "docs" / "kafka" / "drills"
MAKEFILE = (ROOT / "Makefile").read_text()

DRILL_RUNBOOKS = {
    "stuck-consumer": "stuck-consumer.md",
    "poison-message": "poison-message.md",
    "registry-down": "registry-down.md",
    "broker-restart": "broker-restart.md",
}
ALL_RUNBOOKS = [*DRILL_RUNBOOKS.values(), "stream-lag-alert.md"]
SECTIONS = ("Symptom", "Checks", "Logs", "Fix", "Escalate", "Reproduce", "Leaves behind")


def make_targets() -> set[str]:
    return set(re.findall(r"^([A-Za-z0-9_.-]+):", MAKEFILE, re.M))


@pytest.mark.parametrize("name", ALL_RUNBOOKS)
def test_the_runbook_exists_with_every_section(name):
    text = (RUNBOOKS / name).read_text()

    headings = re.findall(r"^## (.+)$", text, re.M)

    assert tuple(headings) == SECTIONS


@pytest.mark.parametrize("name", ALL_RUNBOOKS)
def test_reproduce_names_one_make_target_that_exists(name):
    text = (RUNBOOKS / name).read_text()
    reproduce = re.search(r"^## Reproduce\n(.*?)(?=^## |\Z)", text, re.S | re.M).group(1)

    targets = set(re.findall(r"make ((?:f21|f13)-[a-z-]+)", reproduce))

    assert len(targets) == 1
    assert targets <= make_targets()


@pytest.mark.parametrize("drill,runbook", DRILL_RUNBOOKS.items())
def test_each_drill_has_a_make_target_an_expected_file_with_a_log_line_and_a_runbook(drill, runbook):
    expected = (DRILLS / f"{drill}.expected.txt").read_text()

    assert f"f21-{drill}" in make_targets()
    assert re.search(r"^log \w+: ", expected, re.M)
    assert f"make f21-{drill}" in (RUNBOOKS / runbook).read_text()


def test_the_alert_runbook_names_the_alert_demo_and_says_a_stuck_consumer_does_not_raise_it():
    text = (RUNBOOKS / "stream-lag-alert.md").read_text()

    assert "retail_stream_lag_exceeds_5m" in text and "make f13-alert-demo" in text
    assert "does not raise" in text


def test_no_expected_file_holds_a_lab_basket_id_or_a_variable_value():
    for path in DRILLS.glob("*.expected.txt"):
        text = path.read_text()
        assert "LAB-" not in text, path.name
        assert not re.search(r"\d{2}:\d{2}:\d{2}", text), path.name
        assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", text), path.name


def test_the_index_has_the_duty_table_and_an_escalation_template():
    index = (RUNBOOKS / "README.md").read_text()

    for level in ("L1", "L2", "L3"):
        assert re.search(rf"^\| {level} \|", index, re.M)
    assert "Escalation message" in index
    for name in ALL_RUNBOOKS:
        assert name in index


def test_no_runbook_asks_for_a_record_value_or_key_in_a_ticket():
    index = (RUNBOOKS / "README.md").read_text().lower()

    assert "topic, partition and offset" in index
    assert "never the key or value" in index
