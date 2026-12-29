"""The practice consumer (F21, contracts/commands.md and contracts/dead-letter.md), with fake clients."""
from __future__ import annotations

import logging
import threading

import pytest
from confluent_kafka import KafkaError
from kafka_fakes import FakeConsumer, FakeMessage, FakeProducer, broker_error

import kafka_group_consumer as consumer_script
import kafka_lab_lib as lib
from stream_decode_lib import RegistryError

SECRET_KEY = b"BASKET-SECRET-KEY"
SECRET_VALUE = b"VALUE-SECRET-BYTES"


class StubDecoder:
    """Returns the decode_error named by the value: ``bad:<reason>``, ``registry`` raises, anything else is good."""

    def decode(self, value):
        if value is None or value == b"":
            return {"decode_error": "empty value"}
        if value == b"registry":
            raise RegistryError("schema registry request failed (ConnectionError)")
        if value.startswith(b"bad:"):
            return {"decode_error": value[4:].decode()}
        return {"decode_error": None}


def options(**overrides):
    base = dict(group="retail-practice", client_id="lab-a", start="earliest", fail_on_decode=False, pause_after=None,
                idle_exit=None)
    base.update(overrides)
    return consumer_script.Options(**base)


@pytest.fixture
def logger(caplog):
    caplog.set_level(logging.INFO, logger="kafka_group_consumer")
    return logging.getLogger("kafka_group_consumer")


def message(offset, value=b"good", partition=2, key=SECRET_KEY, headers=None):
    return FakeMessage(partition=partition, offset=offset, key=key, value=value, headers=headers)


def run(messages, opts=None, events=None, producer=None, stop=None, commit_failures=0, assignment=None, **kwargs):
    events = events if events is not None else []
    consumer = FakeConsumer(events, messages, commit_failures=commit_failures, assignment=assignment)
    producer = producer or FakeProducer(events)
    stop = stop or threading.Event()
    log = logging.getLogger("kafka_group_consumer")
    code = consumer_script.run(opts or options(idle_exit=0), consumer, producer, StubDecoder(), log,
                               stop, sleep=lambda s: None, **kwargs)
    return code, consumer, producer, events


def commits(events):
    return [e for e in events if e[0] == "commit"]


def test_good_records_are_committed_one_by_one_and_the_run_ends_by_idle_exit(logger):
    code, consumer, producer, events = run([message(0), message(1)])

    assert code == 0
    assert [(e[1], e[2]) for e in commits(events)] == [(2, 0), (2, 1)]
    assert producer.sent == [] and consumer.closed


def test_a_bad_record_without_the_dead_letter_mode_exits_1_naming_it_and_commits_nothing_past_it(logger, caplog):
    code, _, producer, events = run([message(0), message(1, b"bad:corrupt payload"), message(2)])

    assert code == 1
    assert [(e[1], e[2]) for e in commits(events)] == [(2, 0)]
    assert producer.sent == []
    assert "partition=2 offset=1" in caplog.text and "corrupt payload" in caplog.text


def test_dead_letter_copy_is_byte_identical_and_committed_only_after_the_acknowledgement(logger):
    bad = message(1, b"bad:corrupt payload", headers=[("trace", b"1"), ("dlq.error", b"old")])

    code, _, producer, events = run([bad, message(2)], options(fail_on_decode=True, idle_exit=0))

    assert code == 0
    sent = producer.sent[0]
    assert (sent["topic"], sent["key"], sent["value"], sent["partition"]) == (
        lib.DLQ_TOPIC, SECRET_KEY, b"bad:corrupt payload", -1)
    assert dict(sent["headers"])["dlq.error"] == b"corrupt payload"
    assert dict(sent["headers"])["dlq.original.offset"] == b"1"
    assert ("trace", b"1") in sent["headers"]
    kinds = [e[0] for e in events if e[0] in ("acknowledged", "commit")]
    assert kinds == ["acknowledged", "commit", "commit"]


def test_a_null_value_stays_null_and_gets_the_empty_value_reason(logger):
    _, _, producer, _ = run([message(0, None, key=None)], options(fail_on_decode=True, idle_exit=0))

    assert producer.sent[0]["value"] is None and producer.sent[0]["key"] is None
    assert dict(producer.sent[0]["headers"])["dlq.error"] == b"empty value"


def test_empty_value_and_unknown_schema_id_give_distinct_reasons(logger):
    _, _, producer, _ = run(
        [message(0, b""), message(1, b"bad:unknown schema id")], options(fail_on_decode=True, idle_exit=0)
    )

    reasons = [dict(sent["headers"])["dlq.error"] for sent in producer.sent]
    assert reasons == [b"empty value", b"unknown schema id"]


def test_a_failed_dead_letter_write_exits_1_without_commit(logger):
    events = []

    code, _, _, events = run([message(0, b"bad:corrupt payload")], options(fail_on_decode=True, idle_exit=0), events=events,
                             producer=FakeProducer(events, fail_delivery=True))

    assert code == 1 and commits(events) == []


@pytest.mark.parametrize("fail_on_decode", [False, True])
def test_a_registry_error_exits_1_and_dead_letters_nothing_in_both_modes(logger, fail_on_decode):
    code, _, producer, events = run([message(0, b"registry"), message(1)], options(fail_on_decode=fail_on_decode, idle_exit=0))

    assert code == 1 and producer.sent == [] and commits(events) == []


def test_a_broker_error_while_polling_is_logged_and_tolerated(logger, caplog):
    code, _, _, events = run([broker_error(), message(0)])

    assert code == 0 and len(commits(events)) == 1
    assert "broker error" in caplog.text


def test_a_failed_commit_is_retried_not_fatal(logger):
    code, _, _, events = run([message(0)], commit_failures=2)

    assert code == 0
    assert [e[0] for e in events if e[0].startswith("commit")] == ["commit_failed", "commit_failed", "commit"]


def test_a_commit_for_a_revoked_partition_is_dropped(logger):
    events = []
    revoked = {("retail.sales.line.v1", 2)}

    code, _, _, events = run([message(0)], events=events, revoked=revoked, commit_failures=1)

    assert code == 0 and commits(events) == []


def test_pause_after_n_pauses_and_keeps_polling(logger, caplog):
    from confluent_kafka import TopicPartition

    assignment = [TopicPartition(lib.SOURCE_TOPIC, p) for p in range(6)]

    code, consumer, _, events = run([message(0), message(1), message(2)], options(pause_after=2, idle_exit=0),
                                    assignment=assignment)

    assert code == 0 and len(consumer.paused) == 6
    assert "paused" in caplog.text


def test_pause_after_zero_pauses_at_once(logger):
    from confluent_kafka import TopicPartition

    assignment = [TopicPartition(lib.SOURCE_TOPIC, 0)]

    _, consumer, _, _ = run([], options(pause_after=0, idle_exit=0), assignment=assignment)

    assert len(consumer.paused) == 1


def test_idle_exit_returns_0_when_nothing_arrives(logger):
    code, consumer, _, _ = run([])

    assert code == 0 and consumer.closed


def test_a_stop_signal_leaves_the_group_and_exits_0(logger):
    stop = threading.Event()
    stop.set()

    code, consumer, _, _ = run([message(0)], options(), stop=stop)

    assert code == 0 and consumer.closed


def test_no_log_line_holds_a_key_or_a_value(logger, caplog):
    run([message(0, SECRET_VALUE), message(1, b"bad:corrupt payload", key=SECRET_KEY)], options(fail_on_decode=True, idle_exit=0))
    run([message(0, b"bad:corrupt payload")], options(idle_exit=0))

    assert "SECRET" not in caplog.text


def test_exit_codes_for_configuration(monkeypatch):
    monkeypatch.setenv("KAFKA_PORT", "nope")

    assert consumer_script.main([]) == 2


def test_parse_options_defaults():
    parsed = consumer_script.parse_args([])

    assert (parsed.group, parsed.client_id, parsed.start, parsed.fail_on_decode) == (
        "retail-practice", "lab-a", "earliest", False)
    assert KafkaError._PARTITION_EOF


def test_a_dead_lettered_record_counts_toward_pause_after(logger):
    from confluent_kafka import TopicPartition

    assignment = [TopicPartition(lib.SOURCE_TOPIC, 2)]
    messages = [message(0, b"bad:corrupt payload"), message(1, b"bad:corrupt payload"), message(2)]

    code, consumer, _, events = run(messages, options(pause_after=2, fail_on_decode=True, idle_exit=0),
                                    assignment=assignment)

    assert code == 0 and len(consumer.paused) == 1
    assert len(commits(events)) == 2  # the third record is never handled: two dead-lettered ones used up --pause-after 2


def test_pause_after_zero_gives_back_a_record_delivered_with_the_assignment(logger):
    from confluent_kafka import TopicPartition

    # No assignment is visible before the first poll, as when the poll that joins the group also returns a record.
    class LateAssignment(FakeConsumer):
        def poll(self, timeout=None):
            item = super().poll(timeout)
            if item is not None:
                self._assignment = [TopicPartition(lib.SOURCE_TOPIC, 2)]
            return item

    events = []
    consumer = LateAssignment(events, [message(0), message(1)])
    code = consumer_script.run(options(pause_after=0, idle_exit=0), consumer, FakeProducer(events), StubDecoder(),
                               logging.getLogger("kafka_group_consumer"), threading.Event(), sleep=lambda s: None)

    assert code == 0 and len(consumer.paused) == 1
    assert commits(events) == [] and [e[1:] for e in events if e[0] == "seek"] == [(2, 0)]


def test_sigint_and_sigterm_set_the_stop_event_and_main_exits_0(monkeypatch, tmp_path):
    import signal

    handlers = {}
    monkeypatch.setattr(signal, "signal", lambda signum, handler: handlers.setdefault(signum, handler))
    monkeypatch.setattr(lib, "TMP_DIR", tmp_path)
    monkeypatch.setattr(consumer_script, "build_consumer", lambda *args, **kwargs: FakeConsumer())
    seen = {}

    def fake_run(opts, consumer, producer, decoder, log, stop, **kwargs):
        for handler in handlers.values():
            stop.clear()
            handler(signal.SIGTERM, None)
            seen.setdefault("results", []).append(stop.is_set())
        return 0

    monkeypatch.setattr(consumer_script, "run", fake_run)

    assert consumer_script.main(["--idle-exit", "0"]) == 0
    assert set(handlers) == {signal.SIGINT, signal.SIGTERM} and seen["results"] == [True, True]
