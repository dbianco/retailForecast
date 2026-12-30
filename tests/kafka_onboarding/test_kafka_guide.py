"""The Kafka lab guide (F21): it names the real components, has the sections the spec asks for, and its links resolve."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "kafka"
GUIDE = (DOCS / "README.md").read_text()


@pytest.mark.parametrize(
    "name",
    ["retail.sales.line.v1", "basket_id", "retail.sales.forecast.v1", "retail.sales.line.v1.dlq", "Schema Registry", "checkpoint",
     "F12", "retail-practice"],
)
def test_the_guide_names_the_real_components(name):
    assert name in GUIDE


@pytest.mark.parametrize("tool", ["kafka-topics", "kafka-consumer-groups", "kafka-console-consumer"])
def test_the_guide_uses_the_kafka_command_line_tools(tool):
    assert tool in GUIDE


def section(title: str) -> str:
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", GUIDE, re.S | re.M)
    assert match, f"missing section: {title}"
    return match.group(1)


def test_it_has_a_glossary_and_client_questions_on_the_five_topics():
    assert len(section("Glossary").strip().splitlines()) >= 10
    questions = section("Questions for the client").lower()
    for topic in ("cluster ownership", "partition counts", "alert thresholds", "dead-letter policy", "replay rights"):
        assert topic in questions


def test_the_logs_section_names_the_five_components():
    logs = section("Where the logs are")
    for component in ("Adapter", "Practice consumer", "Broker", "Schema Registry", "F12 local stream"):
        assert component in logs
    assert "never by its key or value" in logs


def test_the_agenda_table_has_six_rows():
    rows = [line for line in GUIDE.splitlines() if re.match(r"\| [1-6]\. ", line)]

    assert len(rows) == 6


def test_it_says_what_was_not_run():
    assert re.search(r"NOT RUN", GUIDE) and "Confluent Cloud" in GUIDE
    assert "thresholds" in GUIDE and "demo's" in GUIDE


def test_the_group_and_checkpoint_difference_is_explained():
    text = section("Group offsets and the F12 checkpoint")

    assert "does **not** list the F12 stream" in text or "does not list" in text.replace("**", "")


def test_every_relative_link_in_the_kafka_documents_resolves():
    missing = []
    for document in DOCS.rglob("*.md"):
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", document.read_text()):
            if re.match(r"[a-z]+:", target):
                continue
            if not (document.parent / target).resolve().exists():
                missing.append(f"{document.relative_to(ROOT)} -> {target}")

    assert not missing
