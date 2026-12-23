"""The lag publisher with a fake measurement and sender (F13b, FR-010). Nothing is sent anywhere."""
from __future__ import annotations

import datetime as dt
import logging

import pytest

import publisher

NOW = dt.datetime(2026, 12, 23, 12, 0, 0, tzinfo=dt.timezone.utc)
ENV = {"DD_API_KEY": "api-secret", "STREAM_DIR": "/stream"}


class Fakes:
    def __init__(self, sample=None):
        self.sample = sample if sample is not None else {
            "newest_broker_timestamp": "2026-12-23T11:54:00+00:00", "records_waiting": 7}
        self.sent, self.measured, self.error = [], [], None

    def measure(self, source, env, **keywords):
        self.measured.append((source, env, keywords))
        return self.sample

    def send(self, method, site, path, headers, body=None, timeout=None):
        if self.error:
            raise self.error
        self.sent.append((method, site, path, headers, body, timeout))


def build(fakes, env=ENV, **keywords):
    return publisher.Publisher(env, measure=fakes.measure, send=fakes.send, now=lambda: NOW, clock=lambda: 1000.5,
                               **keywords)


def test_two_gauges_with_the_source_tag_and_unix_time():
    fakes = Fakes()

    build(fakes).once()

    method, site, path, headers, body, timeout = fakes.sent[0]
    assert (method, site, path, timeout) == ("POST", "datadoghq.com", "/api/v2/series", publisher.TIMEOUT_S)
    assert headers == {"DD-API-KEY": "api-secret"}
    assert body["series"] == [
        {"metric": "retail.stream.offset_age_seconds", "type": 3, "points": [{"timestamp": 1000, "value": 360.0}],
         "tags": ["source:local"]},
        {"metric": "retail.stream.records_waiting", "type": 3, "points": [{"timestamp": 1000, "value": 7}],
         "tags": ["source:local"]},
    ]


@pytest.mark.parametrize("sample, metrics", [
    ({"newest_broker_timestamp": None, "records_waiting": 0}, ["retail.stream.records_waiting"]),
    ({"newest_broker_timestamp": "2026-12-23T11:59:00+00:00", "records_waiting": None},
     ["retail.stream.offset_age_seconds"]),
])
def test_an_unknown_value_is_not_sent(sample, metrics):
    fakes = Fakes(sample)

    build(fakes).once()

    assert [series["metric"] for series in fakes.sent[0][4]["series"]] == metrics


def test_nothing_is_sent_when_both_are_unknown():
    fakes = Fakes({"newest_broker_timestamp": None, "records_waiting": None})

    build(fakes).once()

    assert fakes.sent == []


def test_the_local_source_is_measured_with_the_renamed_topic_and_port():
    read = []
    fakes = Fakes()
    env = {**ENV, "LAG_SOURCE": "workspace", "KAFKA_DOCKER_PORT": "19094", "KAFKA_TOPIC_SALES": "renamed.topic",
           "KAFKA_API_KEY": "cloud"}
    publishing = build(fakes, env, offsets=lambda settings: read.append(settings) or {})

    publishing.once()

    source, values, keywords = fakes.measured[0]
    assert source == "local" and values["KAFKA_TOPIC_SALES"] == "renamed.topic" and "KAFKA_API_KEY" not in values
    import stream_ingest_lib as ingest

    keywords["offsets"](ingest.settings_from_env(values))
    assert read[0].bootstrap_servers == "host.docker.internal:19094" and read[0].topic == "renamed.topic"


def test_a_refused_key_is_logged_once_per_change_without_the_key(caplog):
    fakes = Fakes()
    publishing = build(fakes)
    fakes.error = RuntimeError("refused api-secret")

    with caplog.at_level(logging.INFO, "dd_publisher"):
        publishing.once()
        publishing.once()
        fakes.error = None
        publishing.once()

    failures = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert len(failures) == 1 and "***" in failures[0]
    assert "api-secret" not in caplog.text
    assert len(fakes.sent) == 1


@pytest.mark.parametrize("env, named", [({}, "DD_API_KEY"), ({**ENV, "DD_SITE": "datadoghq.example"}, "DD_SITE")])
def test_a_wrong_setting_exits_2_and_sends_nothing(monkeypatch, caplog, env, named):
    monkeypatch.setattr(publisher.os, "environ", env)

    with caplog.at_level(logging.ERROR, "dd_publisher"):
        assert publisher.main() == 2
    assert named in caplog.text
