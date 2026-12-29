"""Fake Kafka clients for the F21 tests: no broker, registry, Docker or network.

Every call that changes state is appended to a shared ``events`` list, so a test can assert the order, for example that
a dead-letter write was acknowledged before the offset was committed.
"""
from __future__ import annotations

from confluent_kafka import KafkaError, KafkaException


class FakeMessage:
    def __init__(self, topic="retail.sales.line.v1", partition=0, offset=0, key=b"k", value=b"v", headers=None, error=None):
        self._topic = topic
        self._partition = partition
        self._offset = offset
        self._key = key
        self._value = value
        self._headers = headers
        self._error = error

    def topic(self):
        return self._topic

    def partition(self):
        return self._partition

    def offset(self):
        return self._offset

    def key(self):
        return self._key

    def value(self):
        return self._value

    def headers(self):
        return self._headers

    def error(self):
        return self._error


def broker_error(code=KafkaError._TRANSPORT) -> FakeMessage:
    return FakeMessage(error=KafkaError(code, "fake broker error"))


class FakeConsumer:
    """Queue mode (group consumer): ``poll`` returns the queued messages. Assign mode: ``topics`` holds the records."""

    def __init__(self, events=None, messages=(), topics=None, commit_failures=0, assignment=None):
        self.events = events if events is not None else []
        self.queue = list(messages)
        self.topics = topics or {}
        self.commit_failures = commit_failures
        self._assignment = assignment if assignment is not None else []
        self._positions = {}
        self.paused = []
        self.closed = False
        self.config = None

    def list_topics(self, topic=None, timeout=-1):
        self.events.append(("list_topics",))
        return object()

    def subscribe(self, topics, on_assign=None, on_revoke=None):
        self.events.append(("subscribe", tuple(topics)))
        self.on_assign = on_assign
        self.on_revoke = on_revoke

    def assignment(self):
        return list(self._assignment)

    def seek(self, partition):
        self.events.append(("seek", partition.partition, partition.offset))

    def pause(self, partitions):
        self.paused = list(partitions)
        self.events.append(("pause", len(self.paused)))

    def poll(self, timeout=None):
        if self.queue:
            item = self.queue.pop(0)
            if isinstance(item, Exception):
                raise item
            if getattr(item, "partition", None) and item.partition() in {tp.partition for tp in self.paused}:
                return None  # like the real client, a paused partition delivers nothing
            return item
        for partition, position in list(self._positions.items()):
            records = self.topics.get(partition[0], {}).get(partition[1], [])
            for record in records:
                if record.offset() >= position:
                    self._positions[partition] = record.offset() + 1
                    return record
        return None

    def commit(self, message=None, offsets=None, asynchronous=True):
        if self.commit_failures:
            self.commit_failures -= 1
            self.events.append(("commit_failed", message.partition(), message.offset()))
            raise KafkaException(KafkaError(KafkaError._TRANSPORT, "fake commit failure"))
        self.events.append(("commit", message.partition(), message.offset()))

    def assign(self, partitions):
        for tp in partitions:
            self._positions[(tp.topic, tp.partition)] = tp.offset

    def get_watermark_offsets(self, tp, timeout=None, cached=False):
        records = self.topics.get(tp.topic, {}).get(tp.partition, [])
        if not records:
            return 0, 0
        return records[0].offset(), records[-1].offset() + 1

    def close(self):
        self.closed = True
        self.events.append(("close",))


class FakeProducer:
    """Delivery reports are called on ``flush``/``poll``. ``fail_delivery`` makes every report an error."""

    def __init__(self, events=None, fail_delivery=False):
        self.events = events if events is not None else []
        self.fail_delivery = fail_delivery
        self.sent = []
        self._pending = []

    def produce(self, topic, key=None, value=None, headers=None, partition=-1, on_delivery=None, **_):
        self.sent.append({"topic": topic, "key": key, "value": value, "headers": headers, "partition": partition})
        self._pending.append(on_delivery)

    def poll(self, timeout=0):
        return self.flush(timeout)

    def flush(self, timeout=None):
        pending, self._pending = self._pending, []
        for callback in pending:
            if callback is None:
                continue
            if self.fail_delivery:
                callback(KafkaError(KafkaError._MSG_TIMED_OUT, "fake timeout"), None)
            else:
                self.events.append(("acknowledged",))
                callback(None, FakeMessage())
        return len(self._pending)


class FakeAdminClient:
    """``metadata`` is {topic: {partition: (leader, replicas, isr)}} or an exception.

    ``committed`` is {group: {partition: offset}}, ``end_offsets`` {topic: {partition: offset}}, ``members`` {group: count};
    a missing key answers None, and an exception value is raised.
    """

    def __init__(self, metadata=None, committed=None, end_offsets=None, members=None):
        self.metadata = metadata
        self.committed = committed or {}
        self.end_offsets = end_offsets or {}
        self.members = members if members is not None else {}

    def read_metadata(self):
        if isinstance(self.metadata, Exception):
            raise self.metadata
        return self.metadata

    def read_committed(self, group):
        if isinstance(self.committed, Exception):
            raise self.committed
        return self.committed.get(group)

    def read_end_offsets(self, topic):
        if isinstance(self.end_offsets, Exception):
            raise self.end_offsets
        return self.end_offsets.get(topic)

    def read_member_count(self, group):
        if isinstance(self.members, Exception):
            raise self.members
        return self.members.get(group)
