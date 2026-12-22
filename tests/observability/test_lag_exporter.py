"""The lag series of the exporter (F13, contracts/metrics.md): unknown is absent, never zero, never an old value."""
from __future__ import annotations

import datetime as dt
import json
import threading

import pytest
from prometheus_client import generate_latest

import lag_exporter as exporter

NOW = dt.datetime(2026, 12, 22, 12, 0, 0, tzinfo=dt.timezone.utc)
AGE = "retail_stream_newest_record_age_seconds"
WAITING = "retail_stream_records_waiting"
OK = "retail_lag_collect_success"
LAST = "retail_lag_last_success_timestamp_seconds"


class Clock:
    def __init__(self):
        self.seconds = 0.0

    def monotonic(self) -> float:
        return self.seconds

    def now(self) -> dt.datetime:
        return NOW + dt.timedelta(seconds=self.seconds)


def lag_object(age=42.0, waiting=7) -> dict:
    newest = (NOW - dt.timedelta(seconds=age)).isoformat() if age is not None else None
    return {"source": "local", "newest_broker_timestamp": newest, "records_waiting": waiting}


def build(clock, results, source="local", interval=5):
    """A lag collection whose measurements return (or raise) the items of ``results`` in turn."""
    def measure():
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    return exporter.LagCollection(measure, source, interval, monotonic=clock.monotonic, now=clock.now)


def series(*collections) -> dict:
    registry = exporter.build_registry(collections)
    return {sample.name: (sample.value, sample.labels) for family in registry.collect() for sample in family.samples}


def test_a_measurement_gives_the_four_series_with_the_source():
    clock = Clock()
    lag = build(clock, [lag_object()])
    lag.collect_once()

    assert series(lag) == {
        AGE: (42.0, {"source": "local"}), WAITING: (7, {"source": "local"}), OK: (1, {"source": "local"}),
        LAST: (NOW.timestamp(), {"source": "local"}),
    }


def test_nothing_is_exposed_before_the_first_measurement():
    assert series(build(Clock(), [])) == {}


@pytest.mark.parametrize(("result", "absent"), [(lag_object(age=None), AGE), (lag_object(waiting=None), WAITING)])
def test_an_unknown_value_is_absent_and_not_zero(result, absent):
    lag = build(Clock(), [result])
    lag.collect_once()

    found = series(lag)
    assert absent not in found and found[OK][0] == 1


def test_the_age_is_recomputed_at_each_scrape():
    clock = Clock()
    lag = build(clock, [lag_object()])
    lag.collect_once()
    clock.seconds = 10

    assert series(lag)[AGE][0] == 52.0


def test_a_failure_is_visible_and_the_last_sample_is_kept_only_until_it_expires():
    clock = Clock()
    lag = build(clock, [lag_object(), RuntimeError("broken")])
    lag.collect_once()
    clock.seconds = 5
    lag.collect_once()

    assert series(lag)[OK][0] == 0 and series(lag)[WAITING][0] == 7
    clock.seconds = 30
    assert series(lag)[AGE][0] == 72.0, "locally a sample lives at least 30 s"
    clock.seconds = 30.1
    found = series(lag)
    assert set(found) == {OK, LAST} and found[OK][0] == 0 and found[LAST][0] == NOW.timestamp()


def test_a_sample_that_is_not_renewed_stops_counting_as_success():
    clock = Clock()
    lag = build(clock, [lag_object()], source="workspace", interval=60)
    lag.collect_once()
    clock.seconds = 120
    assert series(lag)[AGE][0] == 162.0
    clock.seconds = 121

    found = series(lag)
    assert AGE not in found and found[OK] == (0, {"source": "workspace"})


@pytest.mark.parametrize(("status", "succeeded"), [(None, 1), ("{not json", 0)])
def test_no_status_file_is_a_success_without_age_and_an_unreadable_one_is_a_failure(tmp_path, status, succeeded):
    if status is not None:
        (tmp_path / "status.json").write_text(status)
    config = exporter.load_config({"STREAM_DIR": str(tmp_path)})
    lag = exporter.LagCollection(lambda: exporter.collect_lag(config, {}, offsets=lambda settings: None), "local", 5)
    lag.collect_once()

    found = series(lag)
    assert found[OK][0] == succeeded and AGE not in found and WAITING not in found


def test_a_stored_status_gives_the_age_and_the_records_waiting(tmp_path):
    newest = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=100)).isoformat()
    (tmp_path / "status.json").write_text(json.dumps(
        {"topic": "retail.sales.line.v1", "next_offsets": {"0": 4}, "newest_broker_timestamp": newest, "timestamp_type": 1}))
    config = exporter.load_config({"STREAM_DIR": str(tmp_path)})
    lag = exporter.LagCollection(lambda: exporter.collect_lag(config, {}, offsets=lambda settings: {0: (0, 10)}), "local", 5)
    lag.collect_once()

    found = series(lag)
    assert 100 <= found[AGE][0] < 130 and found[WAITING][0] == 6


def test_a_slow_collection_does_not_block_a_scrape():
    release, entered, stop = threading.Event(), threading.Event(), threading.Event()

    def measure():
        entered.set()
        release.wait(10)
        return lag_object()

    lag = exporter.LagCollection(measure, "local", 5)
    thread = threading.Thread(target=lag.run, args=(stop,), daemon=True)
    thread.start()
    assert entered.wait(5)
    try:
        assert generate_latest(exporter.build_registry([lag])) == b""
    finally:
        stop.set()
        release.set()
        thread.join(5)
    assert not thread.is_alive()


def test_a_failure_is_logged_without_secrets(caplog):
    lag = exporter.LagCollection(lambda: (_ for _ in ()).throw(RuntimeError("bad s3cret here")), "local", 5,
                                 secrets=("s3cret",))
    lag.collect_once()

    assert "bad *** here" in caplog.text and "s3cret" not in caplog.text


def test_a_first_collection_that_hangs_becomes_a_visible_failure_after_the_expiry():
    clock, release, entered = Clock(), threading.Event(), threading.Event()

    def measure():
        entered.set()
        release.wait(10)
        return lag_object()

    lag = exporter.LagCollection(measure, "workspace", 60, monotonic=clock.monotonic, now=clock.now)
    thread = threading.Thread(target=lag.collect_once, daemon=True)
    thread.start()
    assert entered.wait(5)
    try:
        clock.seconds = 120
        assert series(lag) == {}
        clock.seconds = 121
        assert series(lag) == {OK: (0, {"source": "workspace"})}
    finally:
        release.set()
        thread.join(5)
    assert series(lag)[OK][0] == 1
