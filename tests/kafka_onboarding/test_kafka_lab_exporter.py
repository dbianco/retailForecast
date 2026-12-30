"""The lab exporter (F21, contracts/metrics.md): every metric, label and "absent when" rule, with a fake admin client."""
from __future__ import annotations

import pytest
from kafka_fakes import FakeAdminClient
from prometheus_client import generate_latest

import kafka_lab_exporter as exporter

SOURCE = "retail.sales.line.v1"
HEALTHY = {SOURCE: {p: (1, [1], [1]) for p in range(6)}, "other": {0: (1, [1], [1])}}


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now


def build(admin, clock=None, ttl=30.0):
    clock = clock or Clock()
    collection = exporter.Collection(lambda: exporter.measure(admin, "retail-practice", (SOURCE,)), 5, ttl,
                                     monotonic=clock.monotonic)
    collection.collect_once()
    return collection, clock


def scrape(collection) -> dict:
    text = generate_latest(exporter.build_registry(collection)).decode()
    values = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            name, value = line.rsplit(" ", 1)
            values[name] = float(value)
    return values


def healthy_admin(**overrides):
    arguments = dict(
        metadata=HEALTHY,
        committed={"retail-practice": {p: 8 for p in range(6)}},
        end_offsets={SOURCE: {p: 10 for p in range(6)}},
        members={"retail-practice": 1},
    )
    arguments.update(overrides)
    return FakeAdminClient(**arguments)


def test_a_healthy_broker_gives_every_series():
    values = scrape(build(healthy_admin())[0])

    assert values["retail_kafka_broker_up"] == 1
    assert values["retail_kafka_offline_partitions"] == 0
    assert values["retail_kafka_under_replicated_partitions"] == 0
    assert values['retail_kafka_group_lag{group="retail-practice",partition="3"}'] == 2
    assert values['retail_kafka_group_members{group="retail-practice"}'] == 1
    assert values['retail_kafka_topic_end_offsets_total{topic="retail.sales.line.v1"}'] == 60


def test_a_partition_without_a_leader_is_offline_and_a_short_isr_is_under_replicated():
    metadata = {SOURCE: {0: (-1, [1], []), 1: (1, [1, 2], [1]), 2: (1, [1], [1])}}

    values = scrape(build(healthy_admin(metadata=metadata))[0])

    assert values["retail_kafka_offline_partitions"] == 1
    assert values["retail_kafka_under_replicated_partitions"] == 2  # an offline partition is also short of replicas


def test_a_broker_that_cannot_be_read_is_down_and_everything_else_is_absent():
    values = scrape(build(healthy_admin(metadata=RuntimeError("transport")))[0])

    assert values == {"retail_kafka_broker_up": 0}


def test_a_group_that_never_committed_has_no_lag_series_but_keeps_members_and_offsets():
    values = scrape(build(healthy_admin(committed={}, members={"retail-practice": 0}))[0])

    assert not [name for name in values if name.startswith("retail_kafka_group_lag")]
    assert values['retail_kafka_group_members{group="retail-practice"}'] == 0
    assert 'retail_kafka_topic_end_offsets_total{topic="retail.sales.line.v1"}' in values


def test_the_lag_of_a_stopped_group_keeps_being_reported_and_grows():
    stopped = healthy_admin(members={"retail-practice": 0})
    collection, _ = build(stopped)
    first = scrape(collection)['retail_kafka_group_lag{group="retail-practice",partition="0"}']
    stopped.end_offsets[SOURCE] = {p: 15 for p in range(6)}
    collection.collect_once()

    later = scrape(collection)

    assert first == 2
    assert later['retail_kafka_group_lag{group="retail-practice",partition="0"}'] == 7
    assert later['retail_kafka_group_members{group="retail-practice"}'] == 0


def test_a_failure_reading_offsets_leaves_only_those_series_absent():
    values = scrape(build(healthy_admin(end_offsets=RuntimeError("timeout")))[0])

    assert values["retail_kafka_broker_up"] == 1
    assert not [name for name in values if name.startswith(("retail_kafka_group_lag", "retail_kafka_topic_end_offsets_total"))]
    assert 'retail_kafka_group_members{group="retail-practice"}' in values


def test_a_failure_reading_members_leaves_only_that_series_absent():
    values = scrape(build(healthy_admin(members=RuntimeError("timeout")))[0])

    assert 'retail_kafka_group_members{group="retail-practice"}' not in values
    assert values["retail_kafka_broker_up"] == 1


def test_an_old_measurement_expires_instead_of_staying_on_the_screen():
    collection, clock = build(healthy_admin())
    clock.now = 31

    assert scrape(collection) == {}


def test_a_failed_collection_keeps_the_last_good_values_until_they_expire():
    admin = healthy_admin()
    collection, clock = build(admin)
    admin.metadata = RuntimeError("transport")
    clock.now = 5

    collection.collect_once()

    assert scrape(collection)["retail_kafka_broker_up"] == 0


def test_nothing_is_served_before_the_first_measurement():
    collection = exporter.Collection(lambda: None, 5, 30)

    assert scrape(collection) == {}


@pytest.mark.parametrize("env,expected", [({}, 9094), ({"KAFKA_DOCKER_PORT": "19094"}, 19094)])
def test_the_broker_address_is_the_container_listener_and_ignores_cloud_settings(env, expected):
    config = exporter.load_config({**env, "KAFKA_BOOTSTRAP_SERVERS": "pkc.confluent.cloud:9092", "KAFKA_API_KEY": "k"})

    assert config.bootstrap == f"host.docker.internal:{expected}"
    assert config.group == "retail-practice"


def test_an_invalid_port_is_a_configuration_error():
    with pytest.raises(exporter.ConfigurationError):
        exporter.load_config({"KAFKA_DOCKER_PORT": "x"})
