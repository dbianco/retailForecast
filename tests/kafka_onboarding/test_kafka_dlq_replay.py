"""The dead-letter replay command (F21, contracts/commands.md and contracts/dead-letter.md), with fake clients."""
from __future__ import annotations

import logging

import pytest
from kafka_fakes import FakeConsumer, FakeMessage, FakeProducer

import kafka_dlq_replay as replay
import kafka_lab_lib as lib

LOG = logging.getLogger("kafka_dlq_replay")


def dlq_record(dlq_offset, partition, offset, value=b"bad", key=b"basket"):
    headers = lib.dlq_headers([("trace", b"1")], "corrupt payload", lib.SOURCE_TOPIC, partition, offset)
    return FakeMessage(lib.DLQ_TOPIC, 0, dlq_offset, key, value, headers)


def source_record(partition, offset, replay_of=None):
    headers = [(lib.REPLAY_HEADER, replay_of.encode())] if replay_of else None
    return FakeMessage(lib.SOURCE_TOPIC, partition, offset, b"k", b"v", headers)


def world(dlq=(), source=()):
    topics = {lib.DLQ_TOPIC: {0: list(dlq)}, lib.SOURCE_TOPIC: {}}
    for record in source:
        topics[lib.SOURCE_TOPIC].setdefault(record.partition(), []).append(record)
    return FakeConsumer(topics=topics)


def options(**kwargs):
    base = dict(replay_all=False, partition=None, from_offset=None, to_offset=None, again=False)
    base.update(kwargs)
    return replay.Options(**base)


def test_a_selection_is_required(capsys):
    assert replay.main([]) == 2
    assert replay.main(["--all", "--partition", "1", "--from-offset", "0", "--to-offset", "1"]) == 2


def test_each_record_goes_to_its_original_partition_with_key_value_and_headers(capsys):
    consumer = world([dlq_record(0, 2, 41, b"bytes-a"), dlq_record(1, 4, 9, b"bytes-b")])
    producer = FakeProducer()

    code = replay.run(options(replay_all=True), consumer, producer, LOG)

    assert code == 0
    first, second = producer.sent
    assert (first["topic"], first["partition"], first["key"], first["value"]) == (lib.SOURCE_TOPIC, 2, b"basket", b"bytes-a")
    assert first["headers"] == [("trace", b"1"), ("dlq.replay.of", b"2:41")]
    assert (second["partition"], second["headers"][-1]) == (4, ("dlq.replay.of", b"4:9"))
    assert "replayed=2 skipped=0" in capsys.readouterr().out


def test_a_range_selects_by_original_coordinates():
    consumer = world([dlq_record(0, 2, 4), dlq_record(1, 2, 5), dlq_record(2, 3, 5)])
    producer = FakeProducer()

    replay.run(options(partition=2, from_offset=5, to_offset=5), consumer, producer, LOG)

    assert [s["headers"][-1] for s in producer.sent] == [("dlq.replay.of", b"2:5")]


def test_replayed_before_is_read_from_the_source_topic_and_skipped(capsys):
    consumer = world([dlq_record(0, 2, 4), dlq_record(1, 2, 5)], source=[source_record(2, 90, replay_of="2:4")])
    producer = FakeProducer()

    replay.run(options(replay_all=True), consumer, producer, LOG)

    assert [s["headers"][-1] for s in producer.sent] == [("dlq.replay.of", b"2:5")]
    assert "replayed=1 skipped=1" in capsys.readouterr().out


def test_again_includes_records_replayed_before():
    consumer = world([dlq_record(0, 2, 4)], source=[source_record(2, 90, replay_of="2:4")])
    producer = FakeProducer()

    replay.run(options(replay_all=True, again=True), consumer, producer, LOG)

    assert len(producer.sent) == 1


def test_an_unacknowledged_write_exits_1():
    consumer = world([dlq_record(0, 2, 4)])

    code = replay.run(options(replay_all=True), consumer, FakeProducer(fail_delivery=True), LOG)

    assert code == 1


def test_an_empty_dead_letter_topic_replays_nothing(capsys):
    code = replay.run(options(replay_all=True), world(), FakeProducer(), LOG)

    assert code == 0 and "replayed=0 skipped=0" in capsys.readouterr().out


@pytest.mark.parametrize("value", [None, b""])
def test_an_empty_value_is_replayed_as_it_was(value):
    consumer = world([dlq_record(0, 1, 1, value=value)])
    producer = FakeProducer()

    replay.run(options(replay_all=True), consumer, producer, LOG)

    assert producer.sent[0]["value"] == value
