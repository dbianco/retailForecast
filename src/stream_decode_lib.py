"""Decode one Kafka record value of ``retail.sales.line.v1`` (F12): Confluent wire format to the contract columns.

Shared by the local runner and the workspace pipeline. The writer schema comes from the Schema Registry and fields are
matched by name, so a field added in a later version is ignored and a deleted one is null. A bad record gives a
``decode_error`` reason; a registry that cannot be reached or refuses the request raises ``RegistryError``.

No Spark import: CI tests this module without Spark. It must stay picklable by value for the Spark workers.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import struct
from decimal import Decimal

# (name, Spark type) of the contract fields; contracts/events/retail.sales.line.v1.avsc, checked by a test.
CONTRACT_COLUMNS = (
    ("store_id", "string"),
    ("product_id", "string"),
    ("basket_id", "string"),
    ("qty", "int"),
    ("unit_price", "decimal(10,2)"),
    ("discount_pct", "decimal(5,4)"),
    ("event_ts", "timestamp"),
)
DECODED_DDL = ", ".join(f"{name} {spark_type}" for name, spark_type in CONTRACT_COLUMNS) + ", schema_id int, decode_error string"

EMPTY_VALUE = "empty value"
NOT_REGISTRY_ENCODED = "not registry encoded"
UNKNOWN_SCHEMA_ID = "unknown schema id"
CORRUPT_PAYLOAD = "corrupt payload"
INCOMPATIBLE_VALUE = "incompatible value"

_SCHEMA_NOT_FOUND = 40403  # registry error code; any other registry error is a failure, not a bad record
_HEADER = ">bI"  # magic byte 0, then the schema id (a struct.Struct object cannot be pickled by value)
_HEADER_SIZE = struct.calcsize(_HEADER)


class RegistryError(Exception):
    """The Schema Registry could not answer. The message never holds the URL or a credential."""


class _BadRecord(Exception):
    pass


def _default_client(config: dict):
    from confluent_kafka.schema_registry import SchemaRegistryClient

    return SchemaRegistryClient(dict(config))


def _convert(value, spark_type: str):
    """``value`` as the column's type, exactly, or ``_BadRecord``."""
    if value is None:
        return None
    if spark_type == "string" and isinstance(value, str):
        return value
    if spark_type == "int" and isinstance(value, int) and not isinstance(value, bool) and -(2**31) <= value < 2**31:
        return value
    if spark_type == "timestamp" and isinstance(value, dt.datetime):
        return value
    if spark_type.startswith("decimal") and isinstance(value, Decimal):
        precision, scale = (int(part) for part in spark_type[len("decimal("):-1].split(","))
        if abs(value) < Decimal(10) ** (precision - scale):
            exact = value.quantize(Decimal(1).scaleb(-scale))
            if exact == value:
                return exact
    raise _BadRecord(INCOMPATIBLE_VALUE)


class Decoder:
    def __init__(self, registry_config: dict, client_factory=_default_client):
        self._config = dict(registry_config)
        self._client_factory = client_factory
        self._client = None
        self._parsed: dict[int, dict] = {}

    def __getstate__(self):
        # The client holds locks and connections: each Spark task builds its own.
        return {**self.__dict__, "_client": None, "_parsed": {}}

    def _writer_schema(self, schema_id: int):
        if schema_id in self._parsed:
            return self._parsed[schema_id]
        import fastavro
        from confluent_kafka.schema_registry import SchemaRegistryError

        try:
            if self._client is None:
                self._client = self._client_factory(self._config)
            schema = self._client.get_schema(schema_id)
        except SchemaRegistryError as error:
            if error.error_code == _SCHEMA_NOT_FOUND:
                raise _BadRecord(UNKNOWN_SCHEMA_ID) from None
            raise RegistryError(
                f"schema registry refused the request (HTTP {error.http_status_code}, code {error.error_code})") from None
        except Exception as error:
            raise RegistryError(f"schema registry request failed ({type(error).__name__})") from None
        if (schema.schema_type or "AVRO") != "AVRO":
            raise _BadRecord(INCOMPATIBLE_VALUE)
        try:
            parsed = fastavro.parse_schema(json.loads(schema.schema_str))
        except Exception:
            raise _BadRecord(INCOMPATIBLE_VALUE) from None
        self._parsed[schema_id] = parsed
        return parsed

    def _read(self, payload: bytes, schema) -> dict:
        import fastavro

        stream = io.BytesIO(payload)
        try:
            record = fastavro.schemaless_reader(stream, schema, None)
        except Exception:
            raise _BadRecord(CORRUPT_PAYLOAD) from None
        if stream.tell() != len(payload):
            raise _BadRecord(CORRUPT_PAYLOAD)
        return record

    def decode(self, value: bytes | None) -> dict:
        row = dict.fromkeys([name for name, _ in CONTRACT_COLUMNS])
        row.update(schema_id=None, decode_error=None)
        try:
            if not value:
                raise _BadRecord(EMPTY_VALUE)
            value = bytes(value)  # Spark hands a bytearray
            if len(value) < _HEADER_SIZE or value[0] != 0:
                raise _BadRecord(NOT_REGISTRY_ENCODED)
            schema_id = struct.unpack_from(_HEADER, value)[1]
            row["schema_id"] = schema_id if schema_id < 2**31 else None
            record = self._read(value[_HEADER_SIZE:], self._writer_schema(schema_id))
            if not isinstance(record, dict) or not any(name in record for name, _ in CONTRACT_COLUMNS):
                raise _BadRecord(INCOMPATIBLE_VALUE)
            fields = {name: _convert(record.get(name), spark_type) for name, spark_type in CONTRACT_COLUMNS}
            row.update(fields)
        except _BadRecord as bad:
            row["decode_error"] = str(bad)
        return row

    def decode_row(self, value: bytes | None) -> tuple:
        """The same as ``decode``, in the column order of ``DECODED_DDL``."""
        row = self.decode(value)
        return tuple(row.values())
