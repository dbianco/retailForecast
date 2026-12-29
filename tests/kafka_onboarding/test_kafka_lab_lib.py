"""Shared library of the Kafka lab (F21): local settings, dead-letter headers, replay selection, normalization."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

import kafka_lab_lib as lib

COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.kafka.yml"


def test_settings_use_loopback_even_with_cloud_variables_set():
    env = {
        "KAFKA_BOOTSTRAP_SERVERS": "pkc-123.confluent.cloud:9092",
        "KAFKA_API_KEY": "key",
        "SCHEMA_REGISTRY_URL": "https://psrc.confluent.cloud",
        "KAFKA_PORT": "19092",
        "SCHEMA_REGISTRY_PORT": "18081",
    }

    settings = lib.local_settings(env)

    assert settings.bootstrap == "127.0.0.1:19092"
    assert settings.registry_url == "http://127.0.0.1:18081"
    assert "confluent" not in repr(lib.client_config(settings))


def test_settings_default_ports_and_ipv4():
    settings = lib.local_settings({})

    assert (settings.bootstrap, settings.registry_url) == ("127.0.0.1:9092", "http://127.0.0.1:8081")
    assert lib.client_config(settings)["broker.address.family"] == "v4"


@pytest.mark.parametrize("bad", ["abc", "0", "70000", "-1"])
def test_an_invalid_port_is_a_configuration_error(bad):
    with pytest.raises(lib.ConfigError):
        lib.local_settings({"KAFKA_PORT": bad})


def test_dead_letter_headers_drop_earlier_dlq_headers_and_add_four():
    original = [("trace", b"1"), ("dlq.error", b"old"), ("dlq.original.offset", b"9")]

    headers = lib.dlq_headers(original, "corrupt payload", "retail.sales.line.v1", 2, 17)

    assert headers == [
        ("trace", b"1"),
        ("dlq.error", b"corrupt payload"),
        ("dlq.original.topic", b"retail.sales.line.v1"),
        ("dlq.original.partition", b"2"),
        ("dlq.original.offset", b"17"),
    ]
    assert lib.dlq_headers(None, "empty value", "t", 0, 0)[0] == ("dlq.error", b"empty value")


def entry(dlq_offset, partition, offset):
    return lib.DlqEntry(dlq_offset, b"k", b"v", (("dlq.error", b"x"), ("trace", b"1")), partition, offset)


def test_entry_from_headers_reads_the_original_coordinates():
    headers = lib.dlq_headers(None, "x", "t", 3, 41)

    found = lib.entry_from_headers(5, b"k", b"v", headers)

    assert (found.partition, found.offset, found.dlq_offset) == (3, 41, 5)
    assert lib.entry_from_headers(5, b"k", b"v", [("other", b"1")]) is None


def test_replay_headers_keep_non_dlq_headers_and_add_the_marker():
    assert lib.replay_headers(entry(0, 2, 7)) == [("trace", b"1"), ("dlq.replay.of", b"2:7")]


def test_replay_all_selects_every_entry():
    entries = [entry(0, 1, 5), entry(1, 2, 6)]

    chosen, skipped = lib.select_replay(entries, replay_all=True)

    assert chosen == entries and skipped == 0


def test_replay_range_is_inclusive_and_by_original_partition():
    entries = [entry(0, 2, 4), entry(1, 2, 5), entry(2, 2, 7), entry(3, 3, 5)]

    chosen, _ = lib.select_replay(entries, partition=2, from_offset=5, to_offset=7)

    assert [e.identity for e in chosen] == [(2, 5), (2, 7)]


def test_replayed_before_is_skipped_unless_again():
    entries = [entry(0, 2, 4), entry(1, 2, 5)]

    chosen, skipped = lib.select_replay(entries, replay_all=True, replayed={(2, 4)})
    again, skipped_again = lib.select_replay(entries, replay_all=True, replayed={(2, 4)}, again=True)

    assert [e.identity for e in chosen] == [(2, 5)] and skipped == 1
    assert len(again) == 2 and skipped_again == 0


def test_duplicate_dead_letter_entries_are_replayed_once_per_run():
    entries = [entry(0, 2, 4), entry(1, 2, 4)]

    chosen, skipped = lib.select_replay(entries, replay_all=True)

    assert [e.dlq_offset for e in chosen] == [0] and skipped == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"replay_all": True, "partition": 1, "from_offset": 0, "to_offset": 1},
        {"partition": 1},
        {"partition": 1, "from_offset": 3, "to_offset": 1},
    ],
)
def test_a_selection_is_required_and_exclusive(kwargs):
    with pytest.raises(lib.ConfigError):
        lib.select_replay([], **kwargs)


def test_normalization_replaces_times_offsets_member_ids_and_ports():
    text = (
        "2026-12-29 10:11:12,345 INFO lab-a-3f2a9c1e-1111-4222-8333-444455556666 joined 10:11:12 "
        "at 127.0.0.1:19092 partition=2 offset=41 generation 7"
    )

    out = lib.normalize_output(text)

    assert out == "<time> INFO lab-a-<member> joined <time> at 127.0.0.1:<port> partition=2 offset=<n> generation <n>"


def test_the_compose_file_creates_the_dead_letter_topic_with_one_partition():
    compose = yaml.safe_load(COMPOSE.read_text())
    command = " ".join(compose["services"]["create-topics"]["command"])

    match = re.search(rf"--topic {re.escape(lib.DLQ_TOPIC)} --partitions (\d+) --replication-factor 1", command)

    assert match and match.group(1) == "1"
    assert "--if-not-exists" in command
    assert "--topic retail.sales.line.v1 --partitions 6" in command


def test_all_together_with_an_offset_range_is_refused():
    with pytest.raises(lib.ConfigError):
        lib.select_replay([], replay_all=True, from_offset=5, to_offset=7)
