"""F12 integration test (FR-019): a record written by the Registry serializer, read by the local ingest's own code.

Needs the F11 local stack, a JDK and requirements-stream.txt; skipped unless ``STREAM_IT=1`` (``make f12-it``). Uses the
ingest's own reader, transformation and Delta sink with a real decoder and registry client, on a scratch topic.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import os
import struct
import uuid
from decimal import Decimal
from pathlib import Path

import pytest

import stream_ingest_lib as ingest

pytestmark = pytest.mark.skipif(os.environ.get("STREAM_IT") != "1", reason="set STREAM_IT=1 (make f12-it)")

ROOT = Path(__file__).resolve().parent.parent
EVENT_TS = dt.datetime(2026, 11, 26, 23, 59, 59, 999000, tzinfo=dt.timezone.utc)
RECORD = {
    "store_id": "S04", "product_id": "P007", "basket_id": "it-basket-1", "qty": 2,
    "unit_price": Decimal("12345678.99"), "discount_pct": Decimal("0.1500"), "event_ts": EVENT_TS,
}


def _runner():
    spec = importlib.util.spec_from_file_location("stream_ingest_runner", ROOT / "src" / "01b_stream_ingest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def runner():
    module = _runner()
    module.check_runtime()
    return module


@pytest.fixture(scope="module")
def spark(runner):
    cache = runner.resolve_stream_dir(runner.load_env().get("STREAM_DIR") or ingest.DEFAULT_STREAM_DIR)
    session = runner.build_spark(cache)  # the jar cache of the local runner, so nothing is downloaded twice
    yield session
    session.stop()


@pytest.fixture()
def topic():
    from confluent_kafka.admin import AdminClient, NewTopic
    from confluent_kafka.schema_registry import SchemaRegistryClient

    settings = ingest.settings_from_env(_runner().load_env())
    assert not settings.authenticated, "the integration test runs against the local stack only"
    name = f"retail.it.f12-{uuid.uuid4().hex[:8]}"
    admin = AdminClient({"bootstrap.servers": settings.bootstrap_servers})
    admin.create_topics([NewTopic(name, 2, 1, config={"message.timestamp.type": "LogAppendTime"})])[name].result(30)
    yield name, settings
    admin.delete_topics([name])[name].result(30)
    registry = SchemaRegistryClient(ingest.registry_config(settings))
    for permanent in (False, True):
        registry.delete_subject(f"{name}-value", permanent=permanent)


def _publish(settings, name: str, values: list[bytes]):
    from confluent_kafka import Producer

    producer = Producer({"bootstrap.servers": settings.bootstrap_servers})
    for value in values:
        producer.produce(name, value=value, partition=0)
    assert producer.flush(30) == 0


def _serialize(settings, name: str, record: dict) -> bytes:
    from confluent_kafka.schema_registry import SchemaRegistryClient
    from confluent_kafka.schema_registry.avro import AvroSerializer
    from confluent_kafka.serialization import MessageField, SerializationContext

    contract = (ROOT / "contracts" / "events" / "retail.sales.line.v1.avsc").read_text()
    serializer = AvroSerializer(SchemaRegistryClient(ingest.registry_config(settings)), contract)
    return serializer(record, SerializationContext(name, MessageField.VALUE))


def _ingest_once(runner, spark, settings, stream_dir: Path):
    query = runner.start_query(spark, settings, stream_dir, {"availableNow": True})
    query.awaitTermination(120)
    assert query.exception() is None
    assert not query.isActive
    return spark.read.format("delta").load(str(runner.table_path(stream_dir)))


def test_published_records_are_stored_with_every_column(runner, spark, topic, tmp_path):
    import dataclasses

    from pyspark.sql import functions as F

    name, local = topic
    settings = dataclasses.replace(local, topic=name)
    good = _serialize(settings, name, RECORD)
    not_avro = b'{"qty": 1}'
    unknown_schema = struct.pack(">bI", 0, 2**30) + good[5:]
    before = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=5)
    _publish(settings, name, [good, not_avro, unknown_schema])

    table = _ingest_once(runner, spark, settings, tmp_path)
    after = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=5)

    assert [(c, t) for c, t in table.dtypes] == list(ingest.BRONZE_COLUMNS)
    # Epoch milliseconds, so the check does not depend on the time zone of this process.
    rows = table.select(
        "*", *[F.unix_millis(c).alias(f"{c}_ms") for c in ("event_ts", "broker_timestamp", "ingested_at")],
    ).orderBy("kafka_offset").collect()
    assert len(rows) == 3
    first, second, third = (row.asDict() for row in rows)

    for column in ("store_id", "product_id", "basket_id", "qty", "unit_price", "discount_pct"):
        assert first[column] == RECORD[column], column
    assert str(first["unit_price"]) == "12345678.99" and str(first["discount_pct"]) == "0.1500"
    assert first["event_ts_ms"] == int(EVENT_TS.timestamp() * 1000)
    assert before.timestamp() * 1000 <= first["broker_timestamp_ms"] <= after.timestamp() * 1000
    assert first["broker_timestamp_ms"] <= first["ingested_at_ms"] + 1000 <= after.timestamp() * 1000 + 1000
    assert first["timestamp_type"] == 1
    assert (first["kafka_topic"], first["kafka_partition"], first["kafka_offset"]) == (name, 0, 0)
    assert first["schema_id"] == struct.unpack(">I", good[1:5])[0]
    assert first["decode_error"] is None and first["raw_value"] is None

    assert (second["decode_error"], second["schema_id"], bytes(second["raw_value"])) == ("not registry encoded", None, not_avro)
    assert (third["decode_error"], third["schema_id"], bytes(third["raw_value"])) == ("unknown schema id", 2**30, unknown_schema)
    assert second["store_id"] is None and third["qty"] is None

    assert _ingest_once(runner, spark, settings, tmp_path).count() == 3  # a second run adds no row

    assert runner.write_status(spark, settings, tmp_path) == 3
    assert '"next_offsets": {"0": 3}' in (tmp_path / "status.json").read_text()
