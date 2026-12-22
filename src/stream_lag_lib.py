"""Ingest lag of both paths as one JSON object (F12, contracts/lag.md): ``make f12-lag``. F13 calls ``measure_lag``.

Spark does not commit offsets to a consumer group, so "records waiting" is the broker's end offsets minus the next
offsets the ingest stored: ``status.json`` locally, the view ``v_sales_stream_status`` in the workspace.

Exit codes: 0 printed, 1 failure, 2 configuration.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import re
import sys
import time
from collections.abc import Mapping

import stream_ingest_lib as ingest

BROKER_TIMEOUT_S = 10
STATEMENT_TIMEOUT_S = 600  # a stopped warehouse needs a few minutes to start

log = logging.getLogger("stream_lag")


def consumer_config(settings: ingest.Settings) -> dict:
    config = {
        "bootstrap.servers": settings.bootstrap_servers,
        "group.id": "retail-stream-lag",  # required by the client; nothing is subscribed or committed
        "enable.auto.commit": False,
    }
    if settings.authenticated:
        config.update({
            "security.protocol": "SASL_SSL", "sasl.mechanisms": "PLAIN",
            "sasl.username": settings.kafka_api_key, "sasl.password": settings.kafka_api_secret,
        })
    return config


def broker_offsets(settings: ingest.Settings) -> dict[int, tuple[int, int]] | None:
    """``{partition: (earliest, end)}`` of the topic, or None when the broker cannot answer."""
    from confluent_kafka import Consumer, KafkaException, TopicPartition

    quiet = logging.getLogger("stream_lag.rdkafka")
    quiet.setLevel(logging.CRITICAL)
    consumer = Consumer(consumer_config(settings), logger=quiet)
    try:
        topic = consumer.list_topics(settings.topic, timeout=BROKER_TIMEOUT_S).topics[settings.topic]
        if topic.error is not None or not topic.partitions:
            return None
        return {
            partition: consumer.get_watermark_offsets(TopicPartition(settings.topic, partition), timeout=BROKER_TIMEOUT_S)
            for partition in topic.partitions
        }
    except KafkaException:
        return None
    finally:
        consumer.close()


def local_progress(env: Mapping[str, str], topic: str) -> dict | None:
    path = ingest.resolve_stream_dir(env.get("STREAM_DIR") or ingest.DEFAULT_STREAM_DIR) / "status.json"
    if not path.is_file():
        return None
    status = json.loads(path.read_text())
    return status if status.get("topic") == topic else None


def _query(statements, warehouse_id: str, statement: str, sleep=time.sleep) -> list[list]:
    response = statements.execute_statement(statement=statement, warehouse_id=warehouse_id, wait_timeout="50s")
    deadline = time.monotonic() + STATEMENT_TIMEOUT_S
    while response.status.state.value in ("PENDING", "RUNNING") and time.monotonic() < deadline:
        sleep(2)
        response = statements.get_statement(response.statement_id)
    state = response.status.state.value
    if state != "SUCCEEDED":
        detail = response.status.error.message if response.status.error else ""
        raise RuntimeError(f"the status query ended {state} {detail}".strip())
    return (response.result.data_array if response.result else None) or []


def workspace_progress(statements, warehouse_id: str, catalog: str, schema: str, topic: str) -> dict | None:
    """The rows of ``v_sales_stream_status`` in the shape of ``status.json``.

    The view holds no store rows; ``01c_stream_reconciliation.sql`` grants it to the seven retail groups (F7 FR-013) and
    ``01d_stream_observer_grants.sql`` to the F13 observer principal.
    """
    rows = _query(statements, warehouse_id, (
        "SELECT kafka_topic, kafka_partition, next_offset, unix_millis(newest_broker_timestamp), timestamp_type "
        f"FROM {catalog}.{schema}.v_sales_stream_status"))
    rows = [row for row in rows if row[0] == topic]  # the SQL API returns every value as text
    if not rows:
        return None
    times = [int(row[3]) for row in rows if row[3] is not None]
    types = [int(row[4]) for row in rows if row[4] is not None]
    return {
        "topic": topic,
        "next_offsets": {str(row[1]): int(row[2]) for row in rows},
        "newest_broker_timestamp": _iso(dt.datetime.fromtimestamp(max(times) / 1000, tz=dt.timezone.utc)) if times else None,
        "timestamp_type": min(types) if types else None,
    }


def _iso(moment: dt.datetime) -> str:
    return moment.isoformat(timespec="milliseconds")


def records_waiting(progress: dict | None, offsets: dict[int, tuple[int, int]] | None) -> int | None:
    if offsets is None:
        return None
    stored = (progress or {}).get("next_offsets", {})
    return sum(max(0, end - stored.get(str(partition), earliest)) for partition, (earliest, end) in offsets.items())


def measure_lag(
    source: str,
    env: Mapping[str, str],
    *,
    warehouse_id: str | None = None,
    catalog: str = "workspace",
    schema: str = "retail_demo",
    statements=None,
    offsets=broker_offsets,
    clock=lambda: dt.datetime.now(dt.timezone.utc),
) -> dict:
    """The lag object for ``source`` ``local`` or ``workspace``. ``env`` as ``stream_ingest_lib.load_env()`` returns it."""
    if source == "local":
        settings = ingest.settings_from_env(env)
        progress = local_progress(env, settings.topic)
    elif source == "workspace":
        if not warehouse_id:
            raise ingest.ConfigurationError("the workspace source needs a SQL warehouse id (WAREHOUSE_ID)")
        for name, value in (("catalog", catalog), ("schema", schema)):
            if not re.fullmatch(r"\w+", value):
                raise ingest.ConfigurationError(f"the {name} must be a plain name")
        try:
            settings = ingest.settings_from_env(env)
        except ingest.ConfigurationError as error:
            log.warning("records_waiting is unknown: %s", error)
            settings = None
        if statements is None:
            from databricks.sdk import WorkspaceClient

            statements = WorkspaceClient().statement_execution
        topic = settings.topic if settings else env.get("KAFKA_TOPIC_SALES") or ingest.DEFAULT_TOPIC
        progress = workspace_progress(statements, warehouse_id, catalog, schema, topic)
        if settings is not None and not settings.authenticated:
            log.warning("records_waiting is unknown: the Kafka settings point at a local broker, not the cloud one")
            settings = None
    else:
        raise ingest.ConfigurationError("the source is local or workspace")

    waiting = records_waiting(progress, offsets(settings) if settings else None)
    now = clock()
    newest = (progress or {}).get("newest_broker_timestamp")
    timestamp_type = (progress or {}).get("timestamp_type")
    if timestamp_type == 0:
        log.warning("timestamp_type is 0 (producer create time): set message.timestamp.type=LogAppendTime on the topic")
    return {
        "source": source,
        "measured_at": _iso(now),
        "newest_broker_timestamp": newest,
        "newest_record_age_seconds": round((now - dt.datetime.fromisoformat(newest)).total_seconds(), 3) if newest else None,
        "records_waiting": waiting,
        "timestamp_type": timestamp_type,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print the stream ingest lag as one JSON object")
    parser.add_argument("--source", choices=("local", "workspace"), default="local")
    parser.add_argument("--warehouse-id", help="SQL warehouse (workspace source)")
    parser.add_argument("--catalog", default="workspace")
    parser.add_argument("--schema", default="retail_demo")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s", stream=sys.stderr)
    try:
        result = measure_lag(args.source, ingest.load_env(), warehouse_id=args.warehouse_id or None,
                             catalog=args.catalog, schema=args.schema)
    except ingest.ConfigurationError as error:
        log.error("%s", error)
        return 2
    except Exception as error:
        log.error("could not measure the lag: %s", str(error).split("\n")[0])
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
