"""Decoder rules of the stream ingest (F12), with a fake registry client: no broker, registry or Spark."""
from __future__ import annotations

import copy
import datetime as dt
import io
import json
import struct
from decimal import Decimal
from pathlib import Path

import fastavro
import pytest
from confluent_kafka.schema_registry import Schema, SchemaRegistryError

import stream_decode_lib as decode_lib

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = json.loads((ROOT / "contracts" / "events" / "retail.sales.line.v1.avsc").read_text())
EVENT_TS = dt.datetime(2026, 11, 26, 12, 30, 15, 123000, tzinfo=dt.timezone.utc)
RECORD = {
    "store_id": "S01",
    "product_id": "P001",
    "basket_id": "b-1",
    "qty": 3,
    "unit_price": Decimal("9.63"),
    "discount_pct": Decimal("0.1500"),
    "event_ts": EVENT_TS,
}


class FakeRegistry:
    """Answers ``get_schema`` from a dict, or raises ``failure`` for every call."""

    def __init__(self, schemas: dict | None = None, failure: Exception | None = None, schema_type: str = "AVRO"):
        self.schemas = schemas if schemas is not None else {1: CONTRACT}
        self.failure = failure
        self.schema_type = schema_type

    def get_schema(self, schema_id):
        if self.failure:
            raise self.failure
        if schema_id not in self.schemas:
            raise SchemaRegistryError(404, 40403, "Schema not found")
        return Schema(json.dumps(self.schemas[schema_id]), self.schema_type)


def wire(record: dict, schema: dict = CONTRACT, schema_id: int = 1) -> bytes:
    out = io.BytesIO()
    fastavro.schemaless_writer(out, fastavro.parse_schema(copy.deepcopy(schema)), record)
    return struct.pack(">bI", 0, schema_id) + out.getvalue()


def decoder(**kwargs) -> decode_lib.Decoder:
    registry = FakeRegistry(**kwargs)
    return decode_lib.Decoder({"url": "http://registry.invalid"}, client_factory=lambda config: registry)


def test_valid_record_gives_every_contract_column_with_exact_decimals():
    row = decoder().decode(wire(RECORD))

    assert row == {**RECORD, "schema_id": 1, "decode_error": None}
    assert str(row["unit_price"]) == "9.63"
    assert str(row["discount_pct"]) == "0.1500"


def test_writer_schema_with_an_added_field_still_decodes():
    newer = copy.deepcopy(CONTRACT)
    newer["fields"].append({"name": "channel", "type": "string", "default": "pos"})

    row = decoder(schemas={2: newer}).decode(wire({**RECORD, "channel": "web"}, newer, 2))

    assert row["decode_error"] is None
    assert row["qty"] == 3
    assert "channel" not in row


def test_writer_schema_with_a_deleted_field_gives_null():
    newer = copy.deepcopy(CONTRACT)
    newer["fields"] = [f for f in newer["fields"] if f["name"] != "discount_pct"]
    record = {k: v for k, v in RECORD.items() if k != "discount_pct"}

    row = decoder(schemas={3: newer}).decode(wire(record, newer, 3))

    assert row["decode_error"] is None
    assert row["discount_pct"] is None
    assert row["unit_price"] == Decimal("9.63")


def assert_bad(row: dict, reason: str, schema_id: int | None):
    assert row["decode_error"] == reason
    assert row["schema_id"] == schema_id
    assert all(row[name] is None for name, _ in decode_lib.CONTRACT_COLUMNS)


@pytest.mark.parametrize("value", [None, b""])
def test_empty_value(value):
    assert_bad(decoder().decode(value), "empty value", None)


@pytest.mark.parametrize("value", [b"not avro at all", b"\x00\x00\x01", b'{"qty": 1}'])
def test_not_registry_encoded(value):
    assert_bad(decoder().decode(value), "not registry encoded", None)


def test_unknown_schema_id():
    assert_bad(decoder().decode(wire(RECORD, schema_id=99)), "unknown schema id", 99)


@pytest.mark.parametrize("payload", [b"", b"\x02S", b"\xff" * 12])
def test_corrupt_payload(payload):
    assert_bad(decoder().decode(struct.pack(">bI", 0, 1) + payload), "corrupt payload", 1)


def test_trailing_bytes_are_a_corrupt_payload():
    assert_bad(decoder().decode(wire(RECORD) + b"\x00"), "corrupt payload", 1)


def _schema_with(name: str, avro_type) -> dict:
    schema = copy.deepcopy(CONTRACT)
    for field in schema["fields"]:
        if field["name"] == name:
            field["type"] = avro_type
            field.pop("default", None)
    return schema


@pytest.mark.parametrize(
    ("name", "avro_type", "value"),
    [
        ("qty", "string", "three"),
        ("qty", "long", 2**40),
        ("store_id", "int", 1),
        ("unit_price", {"type": "bytes", "logicalType": "decimal", "precision": 12, "scale": 4}, Decimal("9.6301")),
        ("unit_price", {"type": "bytes", "logicalType": "decimal", "precision": 14, "scale": 2}, Decimal("100000000.00")),
        ("event_ts", "long", 1),
    ],
)
def test_incompatible_value(name, avro_type, value):
    schema = _schema_with(name, avro_type)

    row = decoder(schemas={4: schema}).decode(wire({**RECORD, name: value}, schema, 4))

    assert_bad(row, "incompatible value", 4)


def test_schema_without_contract_fields_is_incompatible():
    other = {"type": "record", "name": "Other", "fields": [{"name": "x", "type": "int"}]}

    assert_bad(decoder(schemas={5: other}).decode(wire({"x": 1}, other, 5)), "incompatible value", 5)


def test_non_avro_schema_is_incompatible():
    assert_bad(decoder(schema_type="JSON").decode(wire(RECORD)), "incompatible value", 1)


@pytest.mark.parametrize(
    "failure",
    [
        ConnectionError("connection refused"),
        SchemaRegistryError(401, 40101, "Unauthorized"),
        SchemaRegistryError(403, 40301, "Forbidden"),
        SchemaRegistryError(500, 50001, "Error in the backend data store"),
        SchemaRegistryError(404, -1, "HTTP 404 Not Found"),  # a wrong registry URL, not a missing schema
    ],
)
def test_registry_failures_raise_and_are_never_a_decode_error(failure):
    with pytest.raises(decode_lib.RegistryError, match="schema registry"):
        decoder(failure=failure).decode(wire(RECORD))


def test_registry_error_does_not_repeat_the_cause_text():
    failure = ConnectionError("https://key:hunter2@registry.invalid refused")

    with pytest.raises(decode_lib.RegistryError) as caught:
        decoder(failure=failure).decode(wire(RECORD))

    assert "hunter2" not in str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


def test_decoder_pickles_without_its_client():
    import pickle

    original = decode_lib.Decoder({"url": "http://registry.invalid"})
    original._client = object()  # a real client holds locks and cannot be pickled

    assert pickle.loads(pickle.dumps(original))._client is None


def test_contract_columns_match_the_avro_contract():
    expected = []
    for field in CONTRACT["fields"]:
        avro_type = field["type"]
        if isinstance(avro_type, str):
            spark_type = {"string": "string", "int": "int"}[avro_type]
        elif avro_type["logicalType"] == "decimal":
            spark_type = f"decimal({avro_type['precision']},{avro_type['scale']})"
        else:
            spark_type = {"timestamp-millis": "timestamp"}[avro_type["logicalType"]]
        expected.append((field["name"], spark_type))

    assert list(decode_lib.CONTRACT_COLUMNS) == expected

