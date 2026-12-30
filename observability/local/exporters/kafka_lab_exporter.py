"""F21 lab exporter: broker health, group lag and topic end offsets as Prometheus metrics on ``:9109/metrics``.

A background thread measures every 5 s; a scrape only reads the last result, so it never waits for the broker. A value
that cannot be measured is absent, never 0 (contracts/metrics.md), and a result that is not renewed in time expires.
It reaches the broker on the ``DOCKER`` listener and reads no cloud setting.

Exit codes: 0 stopped, 2 configuration.
"""
from __future__ import annotations

import dataclasses
import logging
import os
import signal
import sys
import threading
import time
from collections.abc import Mapping

from prometheus_client import CollectorRegistry, start_http_server
from prometheus_client.core import GaugeMetricFamily

PORT = 9109
INTERVAL_S = 5
TTL_S = 30
GROUP = "retail-practice"
TOPICS = ("retail.sales.line.v1", "retail.sales.line.v1.dlq")
SOURCE_TOPIC = "retail.sales.line.v1"
TIMEOUT_S = 5

log = logging.getLogger("kafka_lab_exporter")


class ConfigurationError(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Config:
    bootstrap: str
    group: str = GROUP


def load_config(env: Mapping[str, str]) -> Config:
    """Only ``KAFKA_DOCKER_PORT`` is read: a cloud address or key in the environment is ignored."""
    raw = (env.get("KAFKA_DOCKER_PORT") or "").strip() or "9094"
    if not raw.isdigit() or not 0 < int(raw) < 65536:
        raise ConfigurationError("KAFKA_DOCKER_PORT must be a port number")
    return Config(f"host.docker.internal:{int(raw)}")


@dataclasses.dataclass(frozen=True)
class Sample:
    broker_up: int
    offline: int | None = None
    under_replicated: int | None = None
    lag: dict | None = None  # partition -> lag
    members: int | None = None
    end_offsets: dict | None = None  # topic -> sum of end offsets
    group: str = GROUP


def measure(source, group: str, topics=TOPICS) -> Sample:
    """One measurement. ``source`` has read_metadata, read_end_offsets, read_committed and read_member_count."""
    try:
        metadata = source.read_metadata()
    except Exception as error:
        log.warning("metadata not readable: %s", type(error).__name__)
        return Sample(0, group=group)
    partitions = [info for topic in metadata.values() for info in topic.values()]
    offline = sum(1 for leader, _replicas, _isr in partitions if leader is None or leader < 0)
    under = sum(1 for _leader, replicas, isr in partitions if len(isr) < len(replicas))
    end_offsets: dict = {}
    for topic in topics:
        try:
            ends = source.read_end_offsets(topic)
        except Exception as error:
            log.warning("end offsets of %s not readable: %s", topic, type(error).__name__)
            continue
        if ends:
            end_offsets[topic] = ends
    lag = None
    try:
        committed = source.read_committed(group)
    except Exception as error:
        log.warning("committed offsets not readable: %s", type(error).__name__)
        committed = None
    source_ends = end_offsets.get(SOURCE_TOPIC)
    if committed and source_ends:
        lag = {p: max(end - committed[p], 0) for p, end in source_ends.items() if committed.get(p) is not None}
    try:
        members = source.read_member_count(group)
    except Exception as error:
        log.warning("group members not readable: %s", type(error).__name__)
        members = None
    totals = {topic: sum(ends.values()) for topic, ends in end_offsets.items()}
    return Sample(1, offline, under, lag or None, members, totals or None, group)


class Collection:
    """The last measurement of a repeated one; it expires when not renewed within ``ttl``."""

    def __init__(self, collect, interval: float, ttl: float, *, monotonic=time.monotonic):
        self.collect, self.interval, self.ttl, self.monotonic = collect, interval, ttl, monotonic
        self._lock = threading.Lock()
        self._sample = None
        self._taken_at = None

    def collect_once(self) -> None:
        try:
            sample = self.collect()
        except Exception as error:
            log.warning("measurement failed: %s", type(error).__name__)
            return
        if sample is None:
            return
        with self._lock:
            self._sample, self._taken_at = sample, self.monotonic()

    def sample(self):
        with self._lock:
            if self._taken_at is None or self.monotonic() - self._taken_at > self.ttl:
                return None
            return self._sample

    def run(self, stop: threading.Event) -> None:
        while not stop.is_set():
            self.collect_once()
            stop.wait(self.interval)

    def families(self):
        sample = self.sample()
        if sample is None:
            return

        def gauge(name, documentation, value, labels=None):
            family = GaugeMetricFamily(name, documentation, labels=list(labels or {}))
            family.add_metric(list((labels or {}).values()), value)
            return family

        yield gauge("retail_kafka_broker_up", "1 if the broker metadata could be read", sample.broker_up)
        if sample.offline is not None:
            yield gauge("retail_kafka_offline_partitions", "Partitions without a leader", sample.offline)
        if sample.under_replicated is not None:
            yield gauge("retail_kafka_under_replicated_partitions", "Partitions with fewer in-sync replicas than replicas",
                        sample.under_replicated)
        if sample.lag:
            family = GaugeMetricFamily("retail_kafka_group_lag", "End offset minus committed offset",
                                       labels=["group", "partition"])
            for partition, value in sorted(sample.lag.items()):
                family.add_metric([sample.group, str(partition)], value)
            yield family
        if sample.members is not None:
            yield gauge("retail_kafka_group_members", "Active members of the group", sample.members, {"group": sample.group})
        if sample.end_offsets:
            family = GaugeMetricFamily("retail_kafka_topic_end_offsets_total",
                                       "Sum of the end offsets of the topic's partitions", labels=["topic"])
            for topic, value in sorted(sample.end_offsets.items()):
                family.add_metric([topic], value)
            yield family


class _Collector:
    def __init__(self, collection):
        self.collection = collection

    def collect(self):
        yield from self.collection.families()


def build_registry(collection: Collection) -> CollectorRegistry:
    registry = CollectorRegistry(auto_describe=False)
    registry.register(_Collector(collection))
    return registry


class KafkaSource:
    """The real broker through ``confluent-kafka``: an admin client for metadata and groups, a consumer for offsets."""

    def __init__(self, config: Config):
        from confluent_kafka import Consumer
        from confluent_kafka.admin import AdminClient

        base = {"bootstrap.servers": config.bootstrap, "broker.address.family": "v4"}
        quiet = logging.getLogger("librdkafka")
        quiet.addHandler(logging.NullHandler())
        quiet.propagate = False
        self._admin = AdminClient(base, logger=quiet)
        self._consumer = Consumer({**base, "group.id": "kafka-lab-exporter", "enable.auto.commit": False}, logger=quiet)
        self._group_consumers: dict = {}
        self._base = base
        self._quiet = quiet

    def read_metadata(self):
        metadata = self._admin.list_topics(timeout=TIMEOUT_S)
        return {
            name: {p: (info.leader, list(info.replicas), list(info.isrs)) for p, info in topic.partitions.items()}
            for name, topic in metadata.topics.items()
        }

    def read_end_offsets(self, topic: str):
        from confluent_kafka import TopicPartition

        metadata = self._consumer.list_topics(topic, timeout=TIMEOUT_S).topics.get(topic)
        if metadata is None or metadata.error is not None:
            return None
        return {p: self._consumer.get_watermark_offsets(TopicPartition(topic, p), timeout=TIMEOUT_S)[1]
                for p in metadata.partitions}

    def read_committed(self, group: str):
        from confluent_kafka import Consumer, TopicPartition

        consumer = self._group_consumers.get(group)
        if consumer is None:
            consumer = self._group_consumers[group] = Consumer(
                {**self._base, "group.id": group, "enable.auto.commit": False}, logger=self._quiet)
        ends = self.read_end_offsets(SOURCE_TOPIC)
        if not ends:
            return None
        result = consumer.committed([TopicPartition(SOURCE_TOPIC, p) for p in ends], timeout=TIMEOUT_S)
        found = {tp.partition: tp.offset for tp in result if tp.offset >= 0}
        return found or None

    def read_member_count(self, group: str):
        future = self._admin.describe_consumer_groups([group])[group]
        try:
            return len(future.result(timeout=TIMEOUT_S).members)
        except Exception as error:
            if type(error).__name__ == "KafkaException" and "GROUP_ID_NOT_FOUND" in str(error):
                return 0
            raise


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    try:
        config = load_config(dict(os.environ))
    except ConfigurationError as error:
        log.error("%s", error)
        return 2
    source = KafkaSource(config)
    collection = Collection(lambda: measure(source, config.group), INTERVAL_S, TTL_S)
    stop = threading.Event()
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: stop.set())
    start_http_server(PORT, registry=build_registry(collection))
    log.info("serving :%d, broker %s, group %s every %ss", PORT, config.bootstrap, config.group, INTERVAL_S)
    threading.Thread(target=collection.run, args=(stop,), name="measure", daemon=True).start()
    stop.wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
