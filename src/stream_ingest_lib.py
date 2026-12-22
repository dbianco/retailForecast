"""Settings, Kafka options and the one transformation of the stream ingest (F12), shared by the local and workspace paths.

``pyspark`` is imported inside functions, so CI (no Spark) can import this module. Secrets never appear in a message
or in ``repr``.
"""
from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import stream_decode_lib
from stream_decode_lib import CONTRACT_COLUMNS, DECODED_DDL, Decoder

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BOOTSTRAP = "localhost:9092"
DEFAULT_TOPIC = "retail.sales.line.v1"
DEFAULT_REGISTRY_URL = "http://localhost:8081"
DEFAULT_STREAM_DIR = "tmp/stream"
WORKSPACE_JAAS_PREFIX = "kafkashaded."
SECRET_SCOPE = "retail_stream"

# contracts/stream-table.md, in order. All columns are nullable.
BRONZE_COLUMNS = (
    *CONTRACT_COLUMNS,
    ("broker_timestamp", "timestamp"),
    ("timestamp_type", "int"),
    ("ingested_at", "timestamp"),
    ("kafka_topic", "string"),
    ("kafka_partition", "int"),
    ("kafka_offset", "bigint"),
    ("schema_id", "int"),
    ("decode_error", "string"),
    ("raw_value", "binary"),
)

_SECRET_NAMES = ("KAFKA_API_KEY", "KAFKA_API_SECRET", "SCHEMA_REGISTRY_API_KEY", "SCHEMA_REGISTRY_API_SECRET")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]"}


class ConfigurationError(Exception):
    """A setting is missing or not acceptable. The message names it and never holds a value."""


@dataclass(frozen=True)
class Settings:
    bootstrap_servers: str
    topic: str
    registry_url: str
    stream_dir: str
    kafka_api_key: str | None = field(default=None, repr=False)
    kafka_api_secret: str | None = field(default=None, repr=False)
    registry_api_key: str | None = field(default=None, repr=False)
    registry_api_secret: str | None = field(default=None, repr=False)

    @property
    def authenticated(self) -> bool:
        return self.kafka_api_key is not None


def resolve_stream_dir(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def load_env(env_file: Path = ROOT / ".env") -> dict[str, str]:
    """``KEY=value`` lines of the ignored ``.env`` (no quotes, as in F11); a non-empty environment variable wins."""
    values: dict[str, str] = {}
    if env_file.is_file():
        for line in env_file.read_text().splitlines():
            key, separator, value = line.partition("=")
            if separator and not key.lstrip().startswith("#"):
                values[key.strip()] = value.strip()
    values.update({k: v for k, v in os.environ.items() if v})
    return values


def _is_local(bootstrap_servers: str) -> bool:
    return all(server.strip().rsplit(":", 1)[0].lower() in _LOCAL_HOSTS for server in bootstrap_servers.split(","))


def settings_from_env(env: Mapping[str, str]) -> Settings:
    """Plaintext when the broker is localhost and no key is set; otherwise all secrets and both URLs are required."""
    def get(name: str) -> str | None:
        return (env.get(name) or "").strip() or None

    bootstrap = get("KAFKA_BOOTSTRAP_SERVERS")
    registry_url = get("SCHEMA_REGISTRY_URL")
    topic = get("KAFKA_TOPIC_SALES") or DEFAULT_TOPIC
    stream_dir = get("STREAM_DIR") or DEFAULT_STREAM_DIR
    secrets = [get(name) for name in _SECRET_NAMES]
    if _is_local(bootstrap or DEFAULT_BOOTSTRAP) and not any(secrets):
        return Settings(bootstrap or DEFAULT_BOOTSTRAP, topic, registry_url or DEFAULT_REGISTRY_URL, stream_dir)

    required = {"KAFKA_BOOTSTRAP_SERVERS": bootstrap, "SCHEMA_REGISTRY_URL": registry_url,
                **dict(zip(_SECRET_NAMES, secrets))}
    missing = [name for name, value in required.items() if value is None]
    if missing:
        raise ConfigurationError(f"missing {', '.join(missing)} (required for a non-local broker or when a key is set)")
    if not registry_url.lower().startswith("https://"):
        raise ConfigurationError("SCHEMA_REGISTRY_URL must use https when credentials are sent")
    return Settings(bootstrap, topic, registry_url, stream_dir, *secrets)


def settings_from_secrets(get: Callable[[str], str]) -> Settings:
    """Workspace settings from the secret scope ``retail_stream`` (always the authenticated mode).

    ``get`` is ``lambda key: dbutils.secrets.get(SECRET_SCOPE, key)``.
    """
    keys = ("kafka_bootstrap_servers", "kafka_api_key", "kafka_api_secret", "schema_registry_url",
            "schema_registry_api_key", "schema_registry_api_secret")
    values = {key: (get(key) or "").strip() for key in keys}
    missing = [key for key, value in values.items() if not value]
    if missing:
        raise ConfigurationError(f"empty secret(s) in scope {SECRET_SCOPE}: {', '.join(missing)}")
    if not values["schema_registry_url"].lower().startswith("https://"):
        raise ConfigurationError("the secret schema_registry_url must use https")
    return Settings(
        values["kafka_bootstrap_servers"], DEFAULT_TOPIC, values["schema_registry_url"], DEFAULT_STREAM_DIR,
        values["kafka_api_key"], values["kafka_api_secret"],
        values["schema_registry_api_key"], values["schema_registry_api_secret"],
    )


def _jaas_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def kafka_options(settings: Settings, jaas_prefix: str = "") -> dict[str, str]:
    """Options of the Spark Kafka source, the same for both paths but for the connection security."""
    options = {
        "kafka.bootstrap.servers": settings.bootstrap_servers,
        "subscribe": settings.topic,
        "startingOffsets": "earliest",  # first start only: what was published before it is not skipped
        "failOnDataLoss": "true",
    }
    if settings.authenticated:
        options.update({
            "kafka.security.protocol": "SASL_SSL",
            "kafka.sasl.mechanism": "PLAIN",
            "kafka.sasl.jaas.config": (
                f"{jaas_prefix}org.apache.kafka.common.security.plain.PlainLoginModule required "
                f"username={_jaas_quote(settings.kafka_api_key)} password={_jaas_quote(settings.kafka_api_secret)};"),
        })
    return options


def registry_config(settings: Settings) -> dict[str, str]:
    config = {"url": settings.registry_url}
    if settings.authenticated:
        config["basic.auth.user.info"] = f"{settings.registry_api_key}:{settings.registry_api_secret}"
    return config


def read_kafka(spark, settings: Settings, jaas_prefix: str = ""):
    return spark.readStream.format("kafka").options(**kafka_options(settings, jaas_prefix)).load()


def to_bronze(source, settings: Settings):
    """The Kafka source DataFrame as the columns of ``bronze_sales_stream``."""
    from pyspark import cloudpickle
    from pyspark.sql import functions as F

    # The workers may not be able to import src/ (serverless pipelines), so the decoder travels with the UDF.
    cloudpickle.register_pickle_by_value(stream_decode_lib)
    decoder = Decoder(registry_config(settings))

    def decode(value):
        return decoder.decode_row(value)

    # Nondeterministic so Spark runs it once per record, not once per field of the struct.
    udf = F.udf(decode, DECODED_DDL).asNondeterministic()
    decoded = source.select("*", udf(F.col("value")).alias("event"))
    columns = {
        **{name: F.col(f"event.{name}") for name, _ in CONTRACT_COLUMNS},
        "broker_timestamp": F.col("timestamp"),
        "timestamp_type": F.col("timestampType"),
        "ingested_at": F.current_timestamp(),
        "kafka_topic": F.col("topic"),
        "kafka_partition": F.col("partition"),
        "kafka_offset": F.col("offset"),
        "schema_id": F.col("event.schema_id"),
        "decode_error": F.col("event.decode_error"),
        "raw_value": F.when(F.col("event.decode_error").isNotNull(), F.col("value")),
    }
    return decoded.select(*[columns[name].cast(spark_type).alias(name) for name, spark_type in BRONZE_COLUMNS])
