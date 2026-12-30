"""Shared pieces of the F21 Kafka lab scripts: local settings, dead-letter headers, replay selection, output normalization.

Pure Python: no Kafka client is imported here, so the tests need no broker. Everything connects to 127.0.0.1 only and
reads no ``.env``, ``KAFKA_BOOTSTRAP_SERVERS`` or key, so a lab script cannot reach a cloud cluster (contracts/commands.md).
"""
from __future__ import annotations

import dataclasses
import logging
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

SOURCE_TOPIC = "retail.sales.line.v1"
DLQ_TOPIC = "retail.sales.line.v1.dlq"
FORECAST_TOPIC = "retail.sales.forecast.v1"
GROUP = "retail-practice"
PARTITIONS = 6
LAB_BASKET_PREFIX = "LAB-"
REPLAY_HEADER = "dlq.replay.of"
DLQ_ERROR = "dlq.error"
DLQ_TOPIC_HEADER = "dlq.original.topic"
DLQ_PARTITION = "dlq.original.partition"
DLQ_OFFSET = "dlq.original.offset"
DLQ_PREFIX = "dlq."

REPO = Path(__file__).resolve().parents[1]
TMP_DIR = REPO / "tmp" / "kafka_lab"
COMPOSE_FILE = REPO / "docker-compose.kafka.yml"


class ConfigError(Exception):
    """A configuration or precondition problem: the scripts exit with code 2."""


@dataclasses.dataclass(frozen=True)
class LocalSettings:
    bootstrap: str
    registry_url: str
    kafka_port: int
    registry_port: int


def _port(env: Mapping[str, str], name: str, default: int) -> int:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    if not raw.isdigit() or not 0 < int(raw) < 65536:
        raise ConfigError(f"{name} must be a port number")
    return int(raw)


def local_settings(env: Mapping[str, str]) -> LocalSettings:
    """Only ``KAFKA_PORT`` and ``SCHEMA_REGISTRY_PORT`` are read; the host is always 127.0.0.1."""
    kafka_port = _port(env, "KAFKA_PORT", 9092)
    registry_port = _port(env, "SCHEMA_REGISTRY_PORT", 8081)
    return LocalSettings(f"127.0.0.1:{kafka_port}", f"http://127.0.0.1:{registry_port}", kafka_port, registry_port)


def client_config(settings: LocalSettings) -> dict:
    # IPv4 only: librdkafka otherwise logs connection failures to ::1 (research R1).
    return {"bootstrap.servers": settings.bootstrap, "broker.address.family": "v4"}


def decode_header_value(value) -> str:
    return value.decode("utf-8", "replace") if isinstance(value, (bytes, bytearray)) else str(value)


def dlq_headers(original: Sequence[tuple] | None, reason: str, topic: str, partition: int, offset: int) -> list[tuple]:
    """Headers of the original record without any earlier ``dlq.*`` header, then the four of contracts/dead-letter.md."""
    kept = [(name, value) for name, value in (original or []) if not name.startswith(DLQ_PREFIX)]
    return kept + [
        (DLQ_ERROR, reason.encode()),
        (DLQ_TOPIC_HEADER, topic.encode()),
        (DLQ_PARTITION, str(partition).encode()),
        (DLQ_OFFSET, str(offset).encode()),
    ]


@dataclasses.dataclass(frozen=True)
class DlqEntry:
    """A record of the dead-letter topic with the identity it carries."""

    dlq_offset: int
    key: bytes | None
    value: bytes | None
    headers: tuple
    partition: int  # original partition
    offset: int  # original offset

    @property
    def identity(self) -> tuple[int, int]:
        return (self.partition, self.offset)


def entry_from_headers(dlq_offset: int, key, value, headers) -> DlqEntry | None:
    """The entry, or None when the original coordinates are missing (not written by the practice consumer)."""
    found = {name: decode_header_value(raw) for name, raw in (headers or []) if name in (DLQ_PARTITION, DLQ_OFFSET)}
    try:
        partition, offset = int(found[DLQ_PARTITION]), int(found[DLQ_OFFSET])
    except (KeyError, ValueError):
        return None
    return DlqEntry(dlq_offset, key, value, tuple(headers or ()), partition, offset)


def replay_headers(entry: DlqEntry) -> list[tuple]:
    kept = [(name, value) for name, value in entry.headers if not name.startswith(DLQ_PREFIX)]
    return kept + [(REPLAY_HEADER, f"{entry.partition}:{entry.offset}".encode())]


def select_replay(
    entries: Sequence[DlqEntry],
    *,
    replay_all: bool = False,
    partition: int | None = None,
    from_offset: int | None = None,
    to_offset: int | None = None,
    replayed: set[tuple[int, int]] = frozenset(),
    again: bool = False,
) -> tuple[list[DlqEntry], int]:
    """(entries to write, number skipped). Selection is by original coordinates, inclusive.

    A dead-letter identity that appears twice is replayed once per run. One already replayed (``replayed``, read from the
    source topic) is skipped unless ``again``.
    """
    if replay_all == (partition is not None):
        raise ConfigError("give --all, or --partition with --from-offset and --to-offset")
    if replay_all and (from_offset is not None or to_offset is not None):
        raise ConfigError("--all replays every record: do not give --from-offset or --to-offset")
    if partition is not None and (from_offset is None or to_offset is None or from_offset > to_offset):
        raise ConfigError("--partition needs --from-offset and --to-offset, from not above to")
    chosen: list[DlqEntry] = []
    seen: set[tuple[int, int]] = set()
    skipped = 0
    for entry in entries:
        if not replay_all and not (entry.partition == partition and from_offset <= entry.offset <= to_offset):
            continue
        if entry.identity in seen:
            continue
        seen.add(entry.identity)
        if entry.identity in replayed and not again:
            skipped += 1
            continue
        chosen.append(entry)
    return chosen, skipped


_NORMALIZERS = (
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), "<time>"),
    (re.compile(r"\b\d{2}:\d{2}:\d{2}(?:[.,]\d+)?\b"), "<time>"),
    (re.compile(r"\b(lab-[a-z0-9]+)-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b"), r"\1-<member>"),
    (re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b"), "<member>"),
    (re.compile(r"(?<=:)\d{4,5}\b"), "<port>"),
    (re.compile(r"\boffset=\d+"), "offset=<n>"),
    (re.compile(r"\boffsets? \d+(?: to \d+)?"), "offset <n>"),
    (re.compile(r"\bgeneration \d+"), "generation <n>"),
)


def normalize_output(text: str) -> str:
    """Replace times, offsets, member ids and ports with placeholders so a transcript compares line by line."""
    for pattern, replacement in _NORMALIZERS:
        text = pattern.sub(replacement, text)
    return text


def setup_logging(name: str, log_file: Path | None = None) -> logging.Logger:
    """Log to stderr and, when given, to a file under ``tmp/kafka_lab/``. Never log a record key or value."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(formatter)
    logger.addHandler(stream)
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    return logger
