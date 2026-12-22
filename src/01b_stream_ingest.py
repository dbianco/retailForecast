"""F12 local stream ingest: the F11 topic into a local Delta table ``bronze_sales_stream``. Run with ``make f12-local``.

Stays running and picks up new events about every 30 seconds until it gets SIGINT or SIGTERM. Data, checkpoint, jar
cache and ``status.json`` (read by ``make f12-lag``) live under ``STREAM_DIR`` (default ``tmp/stream``).

Exit codes: 0 stopped by a signal, 1 stream or data failure, 2 configuration or credentials.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import stream_ingest_lib as ingest
from stream_ingest_lib import load_env, resolve_stream_dir

TABLE_NAME = "bronze_sales_stream"
KAFKA_CONNECTOR = "org.apache.spark:spark-sql-kafka-0-10_2.13:4.3.0"
TRIGGER = {"processingTime": "30 seconds"}
# Once-a-day catch-up variant (FR-007), documented only, not what ships: read what is there and stop.
#   TRIGGER = {"availableNow": True}

log = logging.getLogger("stream_ingest")


def table_path(stream_dir: Path) -> Path:
    return stream_dir / TABLE_NAME


def checkpoint_path(stream_dir: Path) -> Path:
    return stream_dir / "checkpoints" / "sales_stream"


def java_version_error(version_output: str) -> str | None:
    match = re.search(r'version "(\d+)(?:\.(\d+))?(?:\.(\d+))?', version_output)
    if match:
        major, minor, patch = (int(part or 0) for part in match.groups())
        if major in (17, 21) or (major == 25 and (minor, patch) >= (0, 3)):
            return None
    found = match.group(0).split('"')[1] if match else "none"
    return f"local Spark needs JDK 17, 21 or 25.0.3+ (found: {found}); set JAVA_HOME to one of them"


def check_runtime() -> None:
    if sys.version_info < (3, 11):
        raise ingest.ConfigurationError(f"local Spark needs Python 3.11+ (found {sys.version.split()[0]})")
    home = os.environ.get("JAVA_HOME")
    java = str(Path(home) / "bin" / "java") if home else shutil.which("java")
    try:
        output = subprocess.run([java or "java", "-version"], capture_output=True, text=True, timeout=30).stderr
    except (OSError, subprocess.SubprocessError):
        output = ""
    error = java_version_error(output)
    if error:
        raise ingest.ConfigurationError(error)


def build_spark(stream_dir: Path):
    try:
        from delta import configure_spark_with_delta_pip
        from pyspark.sql import SparkSession
    except ImportError as error:
        raise ingest.ConfigurationError(f"{error}; run: pip install -r requirements-stream.txt") from None

    # The workers must run this interpreter, not the first python3 on the PATH.
    os.environ["PYSPARK_PYTHON"] = sys.executable
    builder = (
        SparkSession.builder.master("local[*]").appName("retail-stream-ingest")
        .config("spark.jars.ivy", str(stream_dir / "ivy"))  # must be absolute
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.ui.enabled", "false")
        .config("spark.ui.showConsoleProgress", "false")
    )
    spark = configure_spark_with_delta_pip(builder, extra_packages=[KAFKA_CONNECTOR]).getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def start_query(spark, settings: ingest.Settings, stream_dir: Path, trigger: dict):
    bronze = ingest.to_bronze(ingest.read_kafka(spark, settings), settings)
    return (
        bronze.writeStream.format("delta").outputMode("append")
        .option("checkpointLocation", str(checkpoint_path(stream_dir)))
        .trigger(**trigger)
        .start(str(table_path(stream_dir)))
    )


def _utc_iso(millis: int | None) -> str | None:
    if millis is None:
        return None
    return dt.datetime.fromtimestamp(millis / 1000, tz=dt.timezone.utc).isoformat(timespec="milliseconds")


def write_status(spark, settings: ingest.Settings, stream_dir: Path) -> int:
    """Replace ``status.json`` with what the table holds for the topic (contracts/lag.md). Returns the row count."""
    from pyspark.sql import functions as F

    partitions = (
        spark.read.format("delta").load(str(table_path(stream_dir)))
        .where(F.col("kafka_topic") == settings.topic)
        .groupBy("kafka_partition")
        .agg(
            (F.max("kafka_offset") + 1).alias("next_offset"),
            F.unix_millis(F.max("broker_timestamp")).alias("newest"),
            F.max_by("timestamp_type", "broker_timestamp").alias("timestamp_type"),
            F.count(F.lit(1)).alias("rows"),
        )
        .collect()
    )
    newest = max((p for p in partitions if p["newest"] is not None), key=lambda p: p["newest"], default=None)
    types = [p["timestamp_type"] for p in partitions]
    status = {
        "topic": settings.topic,
        "next_offsets": {str(p["kafka_partition"]): p["next_offset"] for p in partitions},
        "newest_broker_timestamp": _utc_iso(newest["newest"]) if newest else None,
        # 0 (producer create time) wins, so one misconfigured partition is not hidden.
        "timestamp_type": min(types) if types else None,
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"),
    }
    target = stream_dir / "status.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(status))
    os.replace(temporary, target)
    return sum(p["rows"] for p in partitions)


def describe_failure(message: str, secrets: tuple = ()) -> tuple[int, str]:
    """Exit code and a short log message without credentials for a failed query."""
    for secret in secrets:
        if secret:
            message = message.replace(secret, "***")
    # The exception line of the traceback, not the source line that raised it.
    registry = re.search(r"RegistryError: (schema registry (?:refused the request|request failed) \([^)\n]*\))", message)
    if registry:
        code = 2 if re.search(r"HTTP 40[13]", registry.group(1)) else 1
        return code, f"{registry.group(1)}. Offsets did not advance; restart when the registry answers."
    if re.search(r"SaslAuthenticationException|Authentication failed|TopicAuthorizationException", message):
        return 2, "the Kafka broker refused the credentials or the topic permissions"
    if re.search(r"KAFKA_DATA_LOSS|data loss|data may have been lost|OffsetOutOfRange|failOnDataLoss", message, re.I):
        return 1, ("data loss: the topic no longer holds the stored position (topic recreated or events expired). "
                   "Nothing was skipped. To start again from the earliest event run: make f12-reset")
    causes = [line.strip() for line in message.splitlines() if re.search(r"(Exception|Error):", line)]
    return 1, "stream failed: " + (causes[-1] if causes else message.strip().split("\n")[0])[:500]


def failure_text(error: BaseException) -> str:
    """The message of ``error`` and of its causes: Spark keeps what a UDF raised only in the cause chain."""
    parts, seen = [], set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        parts.append(str(error))
        error = getattr(error, "_cause", None) or error.__cause__  # _cause: PySpark's captured Java cause
    return "\n".join(parts)


def run(spark, settings: ingest.Settings, stream_dir: Path, stop_requested) -> None:
    """Run the query until ``stop_requested()`` and keep ``status.json`` up to date."""
    if (table_path(stream_dir) / "_delta_log").is_dir():
        write_status(spark, settings, stream_dir)  # a stop between a commit and the status write leaves it behind
    query = start_query(spark, settings, stream_dir, TRIGGER)
    log.info("reading topic %s from %s into %s", settings.topic, settings.bootstrap_servers, table_path(stream_dir))
    reported = -1
    try:
        while not stop_requested():
            terminated = query.awaitTermination(1)  # raises when the query failed
            batches = [p["batchId"] for p in query.recentProgress if p["numInputRows"] > 0]
            if batches and max(batches) > reported:
                reported = max(batches)
                log.info("batch %d done, %d rows in the table", reported, write_status(spark, settings, stream_dir))
            if terminated:
                break
    finally:
        query.stop()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("py4j").setLevel(logging.WARNING)
    signals: list[int] = []
    secrets: tuple = ()
    try:
        check_runtime()
        env = load_env()
        settings = ingest.settings_from_env(env)
        secrets = (settings.kafka_api_secret, settings.registry_api_secret, settings.kafka_api_key,
                   settings.registry_api_key)
        stream_dir = resolve_stream_dir(settings.stream_dir)
        stream_dir.mkdir(parents=True, exist_ok=True)
        spark = build_spark(stream_dir)
        for number in (signal.SIGINT, signal.SIGTERM):  # after Spark, which installs its own SIGINT handler
            signal.signal(number, lambda received, frame: signals.append(received))
        run(spark, settings, stream_dir, lambda: bool(signals))
    except ingest.ConfigurationError as error:
        log.error("%s", error)
        return 2
    except Exception as error:
        if signals:
            return 0
        code, message = describe_failure(failure_text(error), secrets)
        log.error("%s", message)
        return code
    log.info("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
