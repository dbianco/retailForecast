"""Replay dead-lettered records of the F21 Kafka lab back to ``retail.sales.line.v1`` (contracts/commands.md).

Each record is written to its original partition with its key, value and non-``dlq`` headers plus ``dlq.replay.of``.
Whether a record was replayed before is read from the source topic (research R3). Replaying twice duplicates the source
record: the F12 stream stores each copy. Fix the cause before replaying.

Exit codes: 0 done, 1 delivery or connection failure, 2 configuration.
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kafka_lab_lib as lib  # noqa: E402

DELIVERY_SECONDS = 10.0
READ_SECONDS = 10.0


@dataclasses.dataclass(frozen=True)
class Options:
    replay_all: bool
    partition: int | None
    from_offset: int | None
    to_offset: int | None
    again: bool


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Replay dead-lettered records to retail.sales.line.v1 (local broker only).")
    parser.add_argument("--all", dest="replay_all", action="store_true")
    parser.add_argument("--partition", type=int)
    parser.add_argument("--from-offset", type=int)
    parser.add_argument("--to-offset", type=int)
    parser.add_argument("--again", action="store_true", help="include records replayed before")
    return parser.parse_args(argv)


def read_topic(consumer, topic: str, partitions):
    """Every record of the given partitions, read from the start to the end offset seen at the beginning."""
    from confluent_kafka import TopicPartition

    for partition in partitions:
        low, high = consumer.get_watermark_offsets(TopicPartition(topic, partition), timeout=READ_SECONDS)
        if high <= low:
            continue
        consumer.assign([TopicPartition(topic, partition, low)])
        while True:
            message = consumer.poll(READ_SECONDS)
            if message is None:
                raise TimeoutError(f"no record from {topic} partition {partition}")
            if message.error() is not None:
                continue
            yield message
            if message.offset() >= high - 1:
                break


def run(opts: Options, consumer, producer, log) -> int:
    try:
        # Validate the selection before reading anything.
        lib.select_replay([], replay_all=opts.replay_all, partition=opts.partition, from_offset=opts.from_offset,
                          to_offset=opts.to_offset)
    except lib.ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2
    entries = []
    for message in read_topic(consumer, lib.DLQ_TOPIC, [0]):
        entry = lib.entry_from_headers(message.offset(), message.key(), message.value(), message.headers())
        if entry is None:
            log.warning("skipping a dead-letter record without original coordinates: dlq offset=%d", message.offset())
            continue
        entries.append(entry)
    replayed: set = set()
    for message in read_topic(consumer, lib.SOURCE_TOPIC, range(lib.PARTITIONS)):
        for name, value in message.headers() or []:
            if name == lib.REPLAY_HEADER:
                partition, _, offset = lib.decode_header_value(value).partition(":")
                if partition.isdigit() and offset.isdigit():
                    replayed.add((int(partition), int(offset)))
    chosen, skipped = lib.select_replay(
        entries, replay_all=opts.replay_all, partition=opts.partition, from_offset=opts.from_offset,
        to_offset=opts.to_offset, replayed=replayed, again=opts.again,
    )
    for entry in chosen:
        outcome: list = []
        producer.produce(
            lib.SOURCE_TOPIC, key=entry.key, value=entry.value, headers=lib.replay_headers(entry), partition=entry.partition,
            on_delivery=lambda error, delivered, outcome=outcome: outcome.append(error),
        )
        producer.flush(DELIVERY_SECONDS)
        if not outcome or outcome[0] is not None:
            log.error("replay write failed for original partition=%d offset=%d", entry.partition, entry.offset)
            return 1
        log.info("replayed original partition=%d offset=%d", entry.partition, entry.offset)
    print(f"replayed={len(chosen)} skipped={skipped}")
    return 0


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    opts = Options(args.replay_all, args.partition, args.from_offset, args.to_offset, args.again)
    try:
        lib.select_replay([], replay_all=opts.replay_all, partition=opts.partition, from_offset=opts.from_offset,
                          to_offset=opts.to_offset)
        settings = lib.local_settings(os.environ)
    except lib.ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2
    from confluent_kafka import Consumer, Producer

    log = lib.setup_logging("kafka_dlq_replay", lib.TMP_DIR / "replay.log")
    config = lib.client_config(settings)
    # No group membership and no commits: the scan only reads.
    consumer = Consumer({**config, "group.id": f"kafka-lab-replay-{uuid.uuid4().hex[:8]}", "enable.auto.commit": False})
    producer = Producer({**config, "message.timeout.ms": 10000})
    try:
        return run(opts, consumer, producer, log)
    except Exception as error:
        log.error("replay failed (%s)", type(error).__name__)
        return 1
    finally:
        consumer.close()


if __name__ == "__main__":
    sys.exit(main())
