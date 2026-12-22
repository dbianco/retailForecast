"""The lag object of contracts/lag.md (F12), with fake offsets, clock and warehouse. No broker."""
from __future__ import annotations

import datetime as dt
import json
from types import SimpleNamespace

import pytest

import stream_lag_lib as lag_lib

NOW = dt.datetime(2026, 12, 22, 12, 0, 0, tzinfo=dt.timezone.utc)
NEWEST = "2026-12-22T11:59:30.500+00:00"
FIELDS = ["source", "measured_at", "newest_broker_timestamp", "newest_record_age_seconds", "records_waiting", "timestamp_type"]


def status(**changes) -> dict:
    return {"topic": "retail.sales.line.v1", "next_offsets": {"0": 10, "1": 4}, "newest_broker_timestamp": NEWEST,
            "timestamp_type": 1, "updated_at": NEWEST, **changes}


def offsets(ends: dict):
    return lambda settings: ends


def local(tmp_path, progress=None, ends=None, **env):
    if progress is not None:
        (tmp_path / "status.json").write_text(json.dumps(progress))
    return lag_lib.measure_lag(
        "local", {"STREAM_DIR": str(tmp_path), **env}, offsets=offsets(ends), clock=lambda: NOW)


def test_the_fields_of_the_contract(tmp_path):
    result = local(tmp_path, status(), {0: (0, 12), 1: (0, 4)})

    assert list(result) == FIELDS
    assert result == {
        "source": "local", "measured_at": "2026-12-22T12:00:00.000+00:00", "newest_broker_timestamp": NEWEST,
        "newest_record_age_seconds": 29.5, "records_waiting": 2, "timestamp_type": 1}


def test_a_partition_never_read_counts_from_the_earliest_offset(tmp_path):
    result = local(tmp_path, status(next_offsets={"0": 10}), {0: (0, 10), 1: (3, 8)})

    assert result["records_waiting"] == 5


def test_nothing_processed_yet(tmp_path):
    result = local(tmp_path, None, {0: (0, 7), 1: (2, 2)})

    assert (result["newest_broker_timestamp"], result["newest_record_age_seconds"], result["timestamp_type"]) == (
        None, None, None)
    assert result["records_waiting"] == 7


def test_progress_of_another_topic_is_not_used(tmp_path):
    result = local(tmp_path, status(topic="other"), {0: (0, 12)})

    assert result["records_waiting"] == 12 and result["newest_broker_timestamp"] is None


def test_an_unreachable_broker_gives_null_waiting_and_keeps_the_age(tmp_path):
    result = local(tmp_path, status(), None)

    assert result["records_waiting"] is None
    assert result["newest_record_age_seconds"] == 29.5


def test_a_create_time_topic_is_warned_about(tmp_path, caplog):
    result = local(tmp_path, status(timestamp_type=0), {0: (0, 10), 1: (0, 4)})

    assert result["timestamp_type"] == 0
    assert "LogAppendTime" in caplog.text


class FakeStatements:
    def __init__(self, rows, state="SUCCEEDED"):
        self.rows = rows
        self.state = state
        self.statements = []

    def execute_statement(self, statement, warehouse_id, **kwargs):
        self.statements.append((statement, warehouse_id))
        return SimpleNamespace(
            statement_id="s1",
            status=SimpleNamespace(state=SimpleNamespace(value=self.state), error=None),
            result=SimpleNamespace(data_array=self.rows),
        )


CLOUD_ENV = {
    "KAFKA_BOOTSTRAP_SERVERS": "broker.example.com:9092", "SCHEMA_REGISTRY_URL": "https://registry.example.com",
    "KAFKA_API_KEY": "k", "KAFKA_API_SECRET": "s", "SCHEMA_REGISTRY_API_KEY": "rk", "SCHEMA_REGISTRY_API_SECRET": "rs",
}


def test_the_workspace_source_reads_the_status_view_rows():
    newer = int(dt.datetime(2026, 12, 22, 11, 59, 50, tzinfo=dt.timezone.utc).timestamp() * 1000)
    statements = FakeStatements([
        ["retail.sales.line.v1", "0", "10", str(newer - 5000), "1"],
        ["retail.sales.line.v1", "1", "4", str(newer), "1"],
        ["other", "0", "99", str(newer + 1000), "0"],
    ])

    result = lag_lib.measure_lag(
        "workspace", CLOUD_ENV, warehouse_id="wh1", statements=statements,
        offsets=offsets({0: (0, 13), 1: (0, 4)}), clock=lambda: NOW)

    assert statements.statements[0][1] == "wh1"
    assert "workspace.retail_demo.v_sales_stream_status" in statements.statements[0][0]
    assert (result["source"], result["records_waiting"], result["newest_record_age_seconds"], result["timestamp_type"]) == (
        "workspace", 3, 10.0, 1)


def test_the_workspace_source_never_counts_waiting_records_on_a_local_broker():
    result = lag_lib.measure_lag(
        "workspace", {}, warehouse_id="wh1", statements=FakeStatements([]), offsets=offsets({0: (0, 5)}), clock=lambda: NOW)

    assert result["records_waiting"] is None


def test_the_workspace_source_needs_a_warehouse():
    with pytest.raises(lag_lib.ingest.ConfigurationError, match="warehouse"):
        lag_lib.measure_lag("workspace", {})


def test_a_failed_statement_is_an_error():
    with pytest.raises(RuntimeError, match="FAILED"):
        lag_lib.measure_lag("workspace", {}, warehouse_id="wh1", statements=FakeStatements([], "FAILED"))


def test_catalog_and_schema_must_be_plain_names():
    with pytest.raises(lag_lib.ingest.ConfigurationError, match="catalog"):
        lag_lib.measure_lag("workspace", {}, warehouse_id="wh1", catalog="a; DROP", statements=FakeStatements([]))


def test_the_librdkafka_settings_of_the_authenticated_mode():
    config = lag_lib.consumer_config(lag_lib.ingest.settings_from_env(CLOUD_ENV))

    assert config["security.protocol"] == "SASL_SSL" and config["sasl.mechanisms"] == "PLAIN"
    assert config["enable.auto.commit"] is False
