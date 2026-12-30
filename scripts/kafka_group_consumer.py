"""Practice consumer of the F21 Kafka lab (contracts/commands.md, contracts/dead-letter.md).

Reads ``retail.sales.line.v1`` as the group ``retail-practice`` on the local broker only. A record that cannot be decoded
either stops the process (the default, so the blocking is visible) or is copied to the dead-letter topic with its bytes
and reason (``--fail-on-decode``). An offset is committed only after its record was processed or its dead-letter copy
was acknowledged. Logs name a record by topic, partition and offset only, never its key or value.

Exit codes: 0 stopped, 1 data, delivery or connection failure, 2 configuration.
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from confluent_kafka import KafkaError, KafkaException  # noqa: E402

import kafka_lab_lib as lib  # noqa: E402
from stream_decode_lib import RegistryError  # noqa: E402

# Commit errors that mean the partition is no longer ours: the record is redelivered to its new owner.
_DROP_CODES = ("ILLEGAL_GENERATION", "UNKNOWN_MEMBER_ID", "REBALANCE_IN_PROGRESS")
POLL_SECONDS = 1.0
DELIVERY_SECONDS = 10.0


@dataclasses.dataclass(frozen=True)
class Options:
    group: str
    client_id: str
    start: str
    fail_on_decode: bool
    pause_after: int | None
    idle_exit: float | None


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Practice consumer for retail.sales.line.v1 (local broker only).")
    parser.add_argument("--group", default=lib.GROUP)
    parser.add_argument("--client-id", default="lab-a")
    parser.add_argument("--from", dest="start", choices=("earliest", "latest"), default="earliest")
    parser.add_argument("--fail-on-decode", action="store_true", help="send an undecodable record to the dead-letter topic")
    parser.add_argument("--pause-after", type=int, default=None, metavar="N")
    parser.add_argument("--idle-exit", type=float, default=None, metavar="S")
    return parser.parse_args(argv)


def _coordinates(message) -> str:
    return f"topic={message.topic()} partition={message.partition()} offset={message.offset()}"


def _error_name(error: KafkaException) -> str:
    kafka_error = error.args[0] if error.args and isinstance(error.args[0], KafkaError) else None
    return kafka_error.name() if kafka_error is not None else type(error).__name__


def _write_dead_letter(producer, message, reason: str, log) -> bool:
    """True once the broker acknowledged the copy."""
    outcome: list = []
    headers = lib.dlq_headers(message.headers(), reason, message.topic(), message.partition(), message.offset())
    producer.produce(
        lib.DLQ_TOPIC, key=message.key(), value=message.value(), headers=headers, partition=-1,
        on_delivery=lambda error, delivered: outcome.append(error),
    )
    producer.flush(DELIVERY_SECONDS)
    if not outcome or outcome[0] is not None:
        log.error("dead-letter write failed %s", _coordinates(message))
        return False
    log.info("dead-letter written %s reason=%s", _coordinates(message), reason)
    return True


def _commit(consumer, message, revoked, log, stop, sleep) -> bool:
    """Commit the record's offset; retry a temporary failure, drop it when the partition is no longer ours."""
    key = (message.topic(), message.partition())
    while True:
        if key in revoked:
            log.info("commit dropped, partition revoked %s", _coordinates(message))
            return False
        try:
            consumer.commit(message=message, asynchronous=False)
            return True
        except KafkaException as error:
            name = _error_name(error)
            if name in _DROP_CODES:
                log.info("commit dropped (%s) %s", name, _coordinates(message))
                return False
            log.warning("commit failed (%s), retrying %s", name, _coordinates(message))
            if stop.is_set():
                return False
            sleep(1)


def run(opts, consumer, producer, decoder, log, stop, sleep=time.sleep, revoked=None, clock=time.monotonic) -> int:
    revoked = revoked if revoked is not None else set()
    processed = 0
    paused = False
    last_activity = clock()
    try:
        while not stop.is_set():
            if opts.pause_after is not None and not paused and processed >= opts.pause_after:
                assignment = consumer.assignment()
                if assignment:
                    consumer.pause(assignment)
                    paused = True
                    log.info("paused %d partitions after %d records, still polling", len(assignment), processed)
            message = consumer.poll(POLL_SECONDS)
            if message is None:
                if opts.idle_exit is not None and clock() - last_activity >= opts.idle_exit:
                    log.info("stopping: idle for %s s", opts.idle_exit)
                    return 0
                continue
            last_activity = clock()
            error = message.error()
            if error is not None:
                if error.code() != KafkaError._PARTITION_EOF:
                    log.warning("broker error: %s", error.name())
                    if error.fatal():
                        return 1
                continue
            if opts.pause_after is not None and not paused and processed >= opts.pause_after:
                # The poll that delivered the assignment also delivered this record: give it back instead of handling it.
                from confluent_kafka import TopicPartition

                consumer.seek(TopicPartition(message.topic(), message.partition(), message.offset()))
                assignment = consumer.assignment()
                consumer.pause(assignment)
                paused = True
                log.info("paused %d partitions after %d records, still polling", len(assignment), processed)
                continue
            try:
                row = decoder.decode(message.value())
            except RegistryError as registry_error:
                log.error("stopping: schema registry unavailable (%s) %s", registry_error, _coordinates(message))
                return 1
            reason = row.get("decode_error")
            if reason is not None:
                if not opts.fail_on_decode:
                    log.error("stopping: cannot decode %s reason=%s", _coordinates(message), reason)
                    return 1
                if not _write_dead_letter(producer, message, reason, log):
                    return 1
            processed += 1  # a record is handled when it was consumed or its dead-letter copy was confirmed
            _commit(consumer, message, revoked, log, stop, sleep)
        log.info("stopping: signal received")
        return 0
    finally:
        consumer.close()
        log.info("left the group %s", opts.group)


def build_consumer(opts, settings, log, revoked):
    from confluent_kafka import Consumer

    def on_assign(_consumer, partitions):
        for tp in partitions:
            revoked.discard((tp.topic, tp.partition))
        log.info("assigned %s", sorted(tp.partition for tp in partitions))

    def on_revoke(_consumer, partitions):
        for tp in partitions:
            revoked.add((tp.topic, tp.partition))
        log.info("revoked %s", sorted(tp.partition for tp in partitions))

    def on_error(error):
        # librdkafka reports connection problems here, not through poll(): log them, the consumer keeps polling.
        log.warning("broker error: %s", error.name())

    config = {
        **lib.client_config(settings),
        "error_cb": on_error,
        "group.id": opts.group,
        "client.id": opts.client_id,
        "partition.assignment.strategy": "range",
        "session.timeout.ms": 10000,
        "enable.auto.commit": False,
        "auto.offset.reset": opts.start,
        "enable.partition.eof": False,
    }
    consumer = Consumer(config, logger=_quiet())
    consumer.subscribe([lib.SOURCE_TOPIC], on_assign=on_assign, on_revoke=on_revoke)
    return consumer


def _quiet():
    import logging

    logger = logging.getLogger("librdkafka")
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


def main(argv=None) -> int:
    opts_args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        settings = lib.local_settings(os.environ)
    except lib.ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2
    opts = Options(opts_args.group, opts_args.client_id, opts_args.start, opts_args.fail_on_decode, opts_args.pause_after,
                   opts_args.idle_exit)
    log = lib.setup_logging("kafka_group_consumer", lib.TMP_DIR / f"consumer-{opts.client_id}.log")
    from confluent_kafka import Producer

    from stream_decode_lib import Decoder

    revoked: set = set()
    try:
        consumer = build_consumer(opts, settings, log, revoked)
        consumer.list_topics(lib.SOURCE_TOPIC, timeout=10)
    except Exception as error:
        log.error("cannot reach the broker at %s (%s)", settings.bootstrap, type(error).__name__)
        return 1
    producer = Producer({**lib.client_config(settings), "message.timeout.ms": 10000}, logger=_quiet())
    decoder = Decoder({"url": settings.registry_url})
    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    log.info("started group=%s client=%s fail_on_decode=%s", opts.group, opts.client_id, opts.fail_on_decode)
    return run(opts, consumer, producer, decoder, log, stop, revoked=revoked)


if __name__ == "__main__":
    sys.exit(main())
