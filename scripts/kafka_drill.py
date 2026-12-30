"""Troubleshooting drills of the F21 Kafka lab (contracts/drills.md): ``python scripts/kafka_drill.py <name> [--wait]``.

Each drill breaks the local F11 stack in one way, prints a normalized transcript (no times, absolute offsets, member ids
or ports), compares it with ``docs/kafka/drills/<name>.expected.txt`` and leaves the services as it found them. It acts
on ``127.0.0.1`` and ``docker-compose.kafka.yml`` only and reads no ``.env``, ``KAFKA_BOOTSTRAP_SERVERS`` or key.

Exit codes: 0 output matches, 1 mismatch or failure, 2 configuration or precondition.
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import difflib
import io
import json
import os
import re
import signal
import struct
import subprocess
import sys
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kafka_lab_lib as lib  # noqa: E402

REPO = lib.REPO
EXPECTED_DIR = REPO / "docs" / "kafka" / "drills"
SCHEMA_FILE = REPO / "contracts" / "events" / "retail.sales.line.v1.avsc"
CONSUMER = REPO / "scripts" / "kafka_group_consumer.py"
REPLAY = REPO / "scripts" / "kafka_dlq_replay.py"
SERVICES = ("kafka", "schema-registry")
CLOUD_KEYS = ("KAFKA_BOOTSTRAP_SERVERS", "KAFKA_API_KEY", "KAFKA_API_SECRET", "SCHEMA_REGISTRY_URL",
              "SCHEMA_REGISTRY_API_KEY", "SCHEMA_REGISTRY_API_SECRET")
UP_COMMAND = "docker compose -f docker-compose.kafka.yml up -d --wait"
GROUP_NOTE_FIX = "python scripts/kafka_group_consumer.py --fail-on-decode --idle-exit 10"


class Precondition(Exception):
    """The stack is not in the state a drill needs: exit 2 with what to do."""


def settings_from(env) -> lib.LocalSettings:
    return lib.local_settings(env)


def child_env(env) -> dict:
    """The environment for a subprocess: the cloud settings and keys are removed."""
    return {name: value for name, value in env.items() if name not in CLOUD_KEYS}


def compose_command(*args: str) -> list[str]:
    return ["docker", "compose", "-f", str(lib.COMPOSE_FILE), *args]


# --- real collaborators --------------------------------------------------------------------------------------------

class Services:
    """``docker compose`` of the F11 file, one service at a time. Never ``down``."""

    def __init__(self, env, run=subprocess.run):
        self._env = child_env(env)
        self._run = run

    def _compose(self, *args, check=True):
        return self._run(compose_command(*args), env=self._env, capture_output=True, text=True, check=check, cwd=str(REPO))

    def healthy(self, name: str) -> bool:
        result = self._compose("ps", "--format", "json", name, check=False)
        for line in result.stdout.splitlines():
            try:
                info = json.loads(line)
            except ValueError:
                continue
            if info.get("Service") == name and info.get("State") == "running" and info.get("Health", "healthy") == "healthy":
                return True
        return False

    def stop(self, name: str) -> None:
        self._compose("stop", name)

    def start(self, name: str) -> None:
        self._compose("start", name)
        for _ in range(120):
            if self.healthy(name):
                return
            time.sleep(1)
        raise RuntimeError(f"{name} did not become healthy again")

    def logs(self, name: str) -> str:
        return self._compose("logs", "--no-color", "--no-log-prefix", name, check=False).stdout


def _quiet():
    """A logger that drops librdkafka's own messages (connection errors during an outage are expected here)."""
    import logging

    logger = logging.getLogger("kafka_drill.librdkafka")
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


class Cluster:
    """The local broker and Registry through ``confluent-kafka``. Every call builds a short-lived client."""

    def __init__(self, settings: lib.LocalSettings):
        self.settings = settings
        self._schema_id = None
        self._parsed = None

    def _config(self, **extra) -> dict:
        return {**lib.client_config(self.settings), **extra}

    def _probe(self, group: str):
        from confluent_kafka import Consumer

        return Consumer(self._config(**{"group.id": group, "enable.auto.commit": False}), logger=_quiet())

    def _partitions(self, topic: str) -> list[int]:
        return list(range(lib.PARTITIONS if topic == lib.SOURCE_TOPIC else 1))

    def _watermarks(self, topic: str) -> dict[int, tuple[int, int]]:
        from confluent_kafka import TopicPartition

        consumer = self._probe("kafka-lab-drill-probe")
        try:
            return {p: consumer.get_watermark_offsets(TopicPartition(topic, p), timeout=10) for p in self._partitions(topic)}
        finally:
            consumer.close()

    def end_offsets(self, topic: str) -> dict[int, int]:
        return {p: high for p, (_, high) in self._watermarks(topic).items()}

    def low_offsets(self, topic: str) -> dict[int, int]:
        return {p: low for p, (low, _) in self._watermarks(topic).items()}

    def committed(self, group: str, topic: str) -> dict[int, int | None]:
        from confluent_kafka import TopicPartition

        consumer = self._probe(group)
        try:
            result = consumer.committed([TopicPartition(topic, p) for p in self._partitions(topic)], timeout=10)
        finally:
            consumer.close()
        return {tp.partition: (tp.offset if tp.offset >= 0 else None) for tp in result}

    def commit_offsets(self, group: str, topic: str, offsets: dict[int, int]) -> None:
        from confluent_kafka import TopicPartition

        consumer = self._probe(group)
        try:
            consumer.commit(offsets=[TopicPartition(topic, p, o) for p, o in offsets.items()], asynchronous=False)
        finally:
            consumer.close()

    def members(self, group: str) -> dict[str, list[int]]:
        from confluent_kafka import KafkaError, KafkaException
        from confluent_kafka.admin import AdminClient

        try:
            admin = AdminClient(self._config(), logger=_quiet())
            description = admin.describe_consumer_groups([group])[group].result(timeout=10)
        except KafkaException as error:
            # Only "the group does not exist" means no members; any other answer is unknown, and unknown is not empty.
            if error.args and error.args[0].code() == KafkaError.GROUP_ID_NOT_FOUND:
                return {}
            raise Precondition(f"cannot read the state of group {group}: {error.args[0].name()}") from error
        except Exception as error:
            raise Precondition(f"cannot read the state of group {group}: {type(error).__name__}") from error
        found = {}
        for member in description.members:
            partitions = sorted(tp.partition for tp in (member.assignment.topic_partitions if member.assignment else []))
            found[member.client_id] = partitions
        return found

    def encode_good(self, basket_id: str) -> bytes:
        """A valid wire-format value of the sales line event, registered or found in the Registry first."""
        import fastavro
        from confluent_kafka.schema_registry import Schema, SchemaRegistryClient

        if self._schema_id is None:
            text = SCHEMA_FILE.read_text()
            client = SchemaRegistryClient({"url": self.settings.registry_url})
            self._schema_id = client.register_schema(f"{lib.SOURCE_TOPIC}-value", Schema(text, "AVRO"))
            self._parsed = fastavro.parse_schema(json.loads(text))
        record = {
            "store_id": "S01", "product_id": "P001", "basket_id": basket_id, "qty": 1,
            "unit_price": Decimal("9.99"), "discount_pct": Decimal("0.0000"),
            "event_ts": dt.datetime(2026, 11, 30, 12, 0, 0, tzinfo=dt.timezone.utc),
        }
        out = io.BytesIO()
        out.write(struct.pack(">bI", 0, self._schema_id))
        fastavro.schemaless_writer(out, self._parsed, record)
        return out.getvalue()

    def publish(self, topic: str, records, timeout_ms: int = 10000) -> tuple[int, int]:
        """(acknowledged, failed) for ``records`` of (partition, key, value). Nothing is retried."""
        from confluent_kafka import Producer

        producer = Producer(self._config(**{"message.timeout.ms": timeout_ms}), logger=_quiet())
        outcome = {"ok": 0, "failed": 0}

        def report(error, _message):
            outcome["failed" if error is not None else "ok"] += 1

        for partition, key, value in records:
            producer.produce(topic, key=key, value=value, partition=partition, on_delivery=report)
            producer.poll(0)
        producer.flush(timeout_ms / 1000 + 10)
        outcome["failed"] += len(records) - outcome["ok"] - outcome["failed"]
        return outcome["ok"], outcome["failed"]

    def read(self, topic: str, partition: int, start: int) -> list[tuple]:
        """(offset, key, value, headers) of a partition from ``start`` to its end at the time of the call."""
        from confluent_kafka import TopicPartition

        _, high = self._watermarks(topic)[partition]
        found = []
        if start >= high:
            return found
        consumer = self._probe("kafka-lab-drill-reader")
        try:
            consumer.assign([TopicPartition(topic, partition, start)])
            while len(found) < high - start:
                message = consumer.poll(10)
                if message is None:
                    raise TimeoutError(f"no record from {topic} partition {partition}")
                if message.error() is None:
                    found.append((message.offset(), message.key(), message.value(), message.headers() or []))
        finally:
            consumer.close()
        return found


_LOG_PREFIX = re.compile(r"^\S+ \S+ (?:INFO|ERROR|WARNING) ")


class ConsumerProc:
    """A practice consumer as a subprocess; its log file is read from where it was when the process started."""

    def __init__(self, client_id: str, args: tuple, env: dict):
        self.client_id = client_id
        self.log_path = lib.TMP_DIR / f"consumer-{client_id}.log"
        self._start = self.log_path.stat().st_size if self.log_path.exists() else 0
        self._process = subprocess.Popen(
            [sys.executable, str(CONSUMER), "--client-id", client_id, *args], env=env, cwd=str(REPO),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def lines(self) -> list[str]:
        if not self.log_path.exists():
            return []
        with open(self.log_path, "rb") as handle:
            handle.seek(self._start)
            text = handle.read().decode("utf-8", "replace")
        return [_LOG_PREFIX.sub("", line) for line in text.splitlines()]

    def find(self, pattern: str) -> str | None:
        for line in self.lines():
            if re.search(pattern, line):
                return line
        return None

    def wait_exit(self, timeout: float) -> int:
        try:
            return self._process.wait(timeout)
        except subprocess.TimeoutExpired:
            self.stop()
            raise

    def stop(self) -> None:
        if self._process.poll() is None:
            self._process.send_signal(signal.SIGTERM)
            try:
                self._process.wait(30)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()


# --- the drill context ---------------------------------------------------------------------------------------------

@dataclasses.dataclass
class DrillSpec:
    step: Callable
    leaves: str


class Lab:
    """What a drill step uses: services, cluster, consumers and the transcript."""

    def __init__(self, settings, services, cluster, spawn, sleep=time.sleep, wait=False, ask=input):
        self.settings = settings
        self.services = services
        self.cluster = cluster
        self._spawn = spawn
        self.sleep = sleep
        self.wait = wait
        self._ask = ask
        self.transcript: list[str] = []
        self.stopped: list[str] = []
        self.procs: list = []
        self._counter = 0

    def say(self, line: str) -> None:
        self.transcript.append(line)

    def spawn(self, client_id: str, *args: str):
        proc = self._spawn(client_id, args)
        self.track(proc)
        return proc

    def track(self, proc) -> None:
        self.procs.append(proc)

    def stop_service(self, name: str) -> None:
        self.services.stop(name)
        self.stopped.append(name)

    def start_service(self, name: str) -> None:
        self.services.start(name)
        if name in self.stopped:
            self.stopped.remove(name)

    def restore(self) -> None:
        for proc in reversed(self.procs):
            try:
                proc.stop()
            except Exception:
                pass
        for name in list(self.stopped):
            try:
                self.start_service(name)
            except Exception as error:
                print(f"could not start {name} again: {error}. Run: {UP_COMMAND}", file=sys.stderr)

    def wait_until(self, predicate, timeout: int, what: str) -> None:
        for _ in range(timeout):
            if predicate():
                return
            self.sleep(1)
        raise TimeoutError(f"timed out waiting for {what}")

    def pause_before_fix(self) -> None:
        if self.wait:
            self._ask("Look at the logs and the dashboard, then press Enter to apply the fix... ")

    def basket(self, tag: str) -> str:
        self._counter += 1
        return f"{lib.LAB_BASKET_PREFIX}{tag}-{int(time.time())}-{self._counter:04d}"

    def lag(self) -> dict[int, int]:
        ends = self.cluster.end_offsets(lib.SOURCE_TOPIC)
        committed = self.cluster.committed(lib.GROUP, lib.SOURCE_TOPIC)
        return {p: ends[p] - (committed[p] or 0) for p in ends}

    def say_lag(self) -> None:
        for partition, value in sorted(self.lag().items()):
            self.say(f"lag partition={partition} value={value}")

    def log_line(self, component: str, text: str) -> None:
        self.say(f"log {component}: {text}")


# --- preconditions (research R4) -----------------------------------------------------------------------------------

def check_preconditions(lab: Lab) -> None:
    for name in SERVICES:
        if not lab.services.healthy(name):
            raise Precondition(f"{name} is not healthy. Start the stack: {UP_COMMAND}")
    if lab.cluster.members(lib.GROUP):
        raise Precondition(
            f"the group {lib.GROUP} has an active member. Stop the consumer that uses it, then run the drill again")
    first = lab.cluster.end_offsets(lib.SOURCE_TOPIC)
    lab.sleep(3)
    if lab.cluster.end_offsets(lib.SOURCE_TOPIC) != first:
        raise Precondition(
            f"another producer is publishing to {lib.SOURCE_TOPIC}. Stop it (for example the adapter), then run the drill again")
    ends = lab.cluster.end_offsets(lib.SOURCE_TOPIC)
    low = lab.cluster.low_offsets(lib.SOURCE_TOPIC)
    committed = lab.cluster.committed(lib.GROUP, lib.SOURCE_TOPIC)
    if all(value is None for value in committed.values()):
        lab.cluster.commit_offsets(lib.GROUP, lib.SOURCE_TOPIC, ends)
        return
    to_commit = {}
    for partition, end in sorted(ends.items()):
        value = committed.get(partition)
        if value is not None and value < end:
            raise Precondition(
                f"the group {lib.GROUP} has lag on partition {partition} ({end - value} records). Consume it with "
                f"`{GROUP_NOTE_FIX}` or reset it, then run the drill again")
        if value is None:
            if end - low[partition] > 0:
                raise Precondition(
                    f"the group {lib.GROUP} never committed on partition {partition}, which holds records. Consume them with "
                    f"`{GROUP_NOTE_FIX}` or reset the group, then run the drill again")
            to_commit[partition] = end
    if to_commit:
        lab.cluster.commit_offsets(lib.GROUP, lib.SOURCE_TOPIC, to_commit)


# --- the four drills (contracts/drills.md) -------------------------------------------------------------------------

def _good_records(lab: Lab, tag: str, partitions) -> list[tuple]:
    return [(p, (key := lab.basket(tag).encode()), lab.cluster.encode_good(key.decode())) for p in partitions]


def _broker_line(lab: Lab, pattern: str) -> str | None:
    found = [line for line in lab.services.logs("kafka").splitlines() if re.search(pattern, line)]
    if not found:
        return None
    line = re.sub(r"^\[[^\]]*\]\s*", "", found[-1])
    return line.split(" (__consumer_offsets", 1)[0]


def _expect(lab: Lab, condition: bool, what: str) -> None:
    if not condition:
        raise RuntimeError(f"unexpected state: {what}")


def stuck_consumer(lab: Lab) -> None:
    every = list(range(lib.PARTITIONS))
    first = lab.spawn("lab-a")
    lab.wait_until(lambda: lab.cluster.members(lib.GROUP).get("lab-a") == every, 90, "lab-a to get every partition")
    lab.say("member lab-a partitions=0,1,2,3,4,5")
    second = lab.spawn("lab-b")
    lab.wait_until(lambda: lab.cluster.members(lib.GROUP) == {"lab-a": [0, 1, 2], "lab-b": [3, 4, 5]}, 90, "the rebalance")
    lab.say("rebalance lab-a=0,1,2 lab-b=3,4,5")
    line = _broker_line(lab, r"Preparing to rebalance group retail-practice .*Adding new member lab-b")
    if line:
        lab.log_line("broker", line)
    second.stop()
    lab.wait_until(lambda: lab.cluster.members(lib.GROUP).get("lab-a") == every, 90, "lab-a to get every partition again")
    lab.say("rebalance lab-a=0,1,2,3,4,5")
    first.stop()
    lab.wait_until(lambda: not lab.cluster.members(lib.GROUP), 60, "the group to be empty")
    stuck = lab.spawn("lab-a", "--pause-after", "0")
    lab.wait_until(lambda: stuck.find(r"^paused ") is not None, 90, "the consumer to pause")
    lab.say("member lab-a paused, still in the group")
    lab.log_line("consumer", stuck.find(r"^paused ") or "")
    ok, failed = lab.cluster.publish(lib.SOURCE_TOPIC, [rec for _ in range(5) for rec in _good_records(lab, "stuck", every)])
    _expect(lab, (ok, failed) == (30, 0), "30 records acknowledged")
    lab.say("published acknowledged=30")
    lab.say_lag()
    lab.say(f"group members={len(lab.cluster.members(lib.GROUP))} lag total={sum(lab.lag().values())}")
    lab.pause_before_fix()
    stuck.stop()
    lab.wait_until(lambda: not lab.cluster.members(lib.GROUP), 60, "the group to be empty")
    healthy = lab.spawn("lab-a")
    lab.wait_until(lambda: not any(lab.lag().values()), 90, "lag 0")
    lab.say_lag()
    lab.say("fixed: lag 0")
    healthy.stop()


def _consume(lab: Lab, *flags: str):
    proc = lab.spawn("lab-a", *flags, "--idle-exit", "10")
    return proc, proc.wait_exit(120)


def poison_message(lab: Lab) -> None:
    ends_before = lab.cluster.end_offsets(lib.SOURCE_TOPIC)[2]
    good = _good_records(lab, "poison", [2] * 5)
    bad_value = good[0][2][:12]
    bad_key = lab.basket("poison").encode()
    records = good[:3] + [(2, bad_key, bad_value)] + good[3:]
    ok, failed = lab.cluster.publish(lib.SOURCE_TOPIC, records)
    _expect(lab, (ok, failed) == (6, 0), "6 records acknowledged")
    bad_offset = ends_before + 3
    lab.say("published partition=2 good=3 bad=1 good=2")
    for attempt in ("first", "second"):
        proc, code = _consume(lab)
        lab.say(f"consumer without dead-letter ({attempt} run) exit={code}")
        lab.log_line("consumer", proc.find(r"^stopping: cannot decode") or "no stopping line")
        if attempt == "second":
            lab.say_lag()
    lab.pause_before_fix()
    dlq_before = lab.cluster.end_offsets(lib.DLQ_TOPIC)[0]
    proc, code = _consume(lab, "--fail-on-decode")
    lab.say(f"consumer with dead-letter exit={code}")
    lab.log_line("consumer", proc.find(r"^dead-letter written") or "no dead-letter line")
    copies = lab.cluster.read(lib.DLQ_TOPIC, 0, dlq_before)
    _expect(lab, len(copies) == 1, "one dead-letter record")
    _, key, value, headers = copies[0]
    header = {name: lib.decode_header_value(raw) for name, raw in headers}
    lab.say(f'dead-letter reason="{header["dlq.error"]}" original partition={header["dlq.original.partition"]}')
    lab.say(f"dead-letter bytes identical={'yes' if (key, value) == (bad_key, bad_value) else 'no'}")
    lab.say_lag()
    result = subprocess.run(
        [sys.executable, str(REPLAY), "--partition", "2", "--from-offset", str(bad_offset), "--to-offset", str(bad_offset)],
        env=child_env(os.environ), capture_output=True, text=True, cwd=str(REPO),
    )
    _expect(lab, result.returncode == 0, "replay exit 0")
    lab.say(f"replay {result.stdout.strip()}")
    source_end = lab.cluster.end_offsets(lib.SOURCE_TOPIC)[2]
    replayed = lab.cluster.read(lib.SOURCE_TOPIC, 2, source_end - 1)[0]
    marker = {name: lib.decode_header_value(raw) for name, raw in replayed[3]}.get("dlq.replay.of", "missing")
    lab.say(f"source copy bytes identical={'yes' if (replayed[1], replayed[2]) == (bad_key, bad_value) else 'no'} "
            f"dlq.replay.of={marker.split(':')[0]}:<offset>")
    proc, code = _consume(lab, "--fail-on-decode")
    lab.say(f"consumer with dead-letter after replay exit={code}")
    lab.log_line("consumer", proc.find(r"^dead-letter written") or "no dead-letter line")
    added = lab.cluster.end_offsets(lib.DLQ_TOPIC)[0] - dlq_before
    lab.say(f"dead-letter records added={added}")
    lab.say_lag()


def registry_down(lab: Lab) -> None:
    records = _good_records(lab, "registry", [2] * 6)
    dlq_before = lab.cluster.end_offsets(lib.DLQ_TOPIC)[0]
    lab.stop_service("schema-registry")
    lab.say("schema registry stopped")
    proc = lab.spawn("lab-a", "--fail-on-decode")
    lab.wait_until(lambda: proc.find(r"^assigned ") is not None, 90, "the consumer to get its partitions")
    ok, failed = lab.cluster.publish(lib.SOURCE_TOPIC, records)
    _expect(lab, (ok, failed) == (6, 0), "6 records acknowledged")
    lab.say("published acknowledged=6")
    code = proc.wait_exit(90)
    lab.say(f"consumer exit={code}")
    lab.log_line("consumer", proc.find(r"^stopping: schema registry unavailable") or "no stopping line")
    lab.say(f"dead-letter records added={lab.cluster.end_offsets(lib.DLQ_TOPIC)[0] - dlq_before}")
    lab.say(f"unread records={sum(lab.lag().values())}")
    lab.pause_before_fix()
    lab.start_service("schema-registry")
    lab.say("schema registry started")
    _, code = _consume(lab, "--fail-on-decode")
    lab.say(f"consumer exit={code}")
    lab.say_lag()
    lab.say(f"dead-letter records added={lab.cluster.end_offsets(lib.DLQ_TOPIC)[0] - dlq_before}")


def broker_restart(lab: Lab) -> None:
    every = list(range(lib.PARTITIONS))
    baseline = sum(value or 0 for value in lab.cluster.committed(lib.GROUP, lib.SOURCE_TOPIC).values())
    proc = lab.spawn("lab-a")
    lab.wait_until(lambda: lab.cluster.members(lib.GROUP).get("lab-a") == every, 90, "the consumer to get its partitions")
    batch = [rec for _ in range(5) for rec in _good_records(lab, "broker", every)]
    ok, failed = lab.cluster.publish(lib.SOURCE_TOPIC, batch)
    _expect(lab, (ok, failed) == (30, 0), "30 records acknowledged")
    lab.wait_until(lambda: not any(lab.lag().values()), 90, "lag 0")
    lab.say("published acknowledged=30 consumed=30")
    lab.stop_service("kafka")
    lab.say("broker stopped")
    outage = [rec for _ in range(5) for rec in _good_records(lab, "broker", every)]
    ok, failed = lab.cluster.publish(lib.SOURCE_TOPIC, outage, timeout_ms=5000)
    lab.say(f"publish during the outage attempted=30 acknowledged={ok} failed={failed}")
    lab.wait_until(lambda: proc.find(r"broker error: _ALL_BROKERS_DOWN") is not None, 60, "the consumer to log the outage")
    lab.log_line("consumer", proc.find(r"broker error: _ALL_BROKERS_DOWN") or "")
    lab.pause_before_fix()
    lab.start_service("kafka")
    lab.say("broker started")
    line = _broker_line(lab, r"Kafka Server started|Transitioning from STARTING to STARTED")
    if line:
        lab.log_line("broker", line)
    lab.wait_until(lambda: lab.cluster.members(lib.GROUP).get("lab-a") == every, 120, "the consumer to rejoin")
    ok, failed = lab.cluster.publish(lib.SOURCE_TOPIC, [rec for _ in range(5) for rec in _good_records(lab, "broker", every)])
    _expect(lab, (ok, failed) == (30, 0), "30 records acknowledged after the restart")
    lab.say("published acknowledged=30")
    lab.wait_until(lambda: not any(lab.lag().values()), 120, "lag 0")
    consumed = sum(value or 0 for value in lab.cluster.committed(lib.GROUP, lib.SOURCE_TOPIC).values()) - baseline
    lab.say(f"consumer committed total={consumed} acknowledged total=60")
    lab.say_lag()
    proc.stop()


DRILLS = {
    "stuck-consumer": DrillSpec(stuck_consumer, "30 valid records on the source topic."),
    "poison-message": DrillSpec(
        poison_message, "5 good and 2 bad records on the source topic and 2 on the dead-letter topic (plus any earlier run)."),
    "registry-down": DrillSpec(registry_down, "6 valid records on the source topic."),
    "broker-restart": DrillSpec(broker_restart, "60 valid records on the source topic."),
}
CLEAN_STATE = (f"Clean state (deletes ALL local topics): docker compose -f docker-compose.kafka.yml down -v; {UP_COMMAND}; "
               "then make f12-reset if F12 has run.")


def run_drill(name: str, lab: Lab, drills=None, expected_dir: Path = EXPECTED_DIR, actual_dir: Path | None = None,
              wait: bool = False) -> int:
    drills = drills or DRILLS
    actual_dir = actual_dir or lib.TMP_DIR
    lab.wait = wait or lab.wait
    try:
        check_preconditions(lab)
    except Precondition as error:
        print(f"precondition: {error}", file=sys.stderr)
        return 2
    try:
        drills[name].step(lab)
    except Exception as error:
        print(f"drill {name} failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    finally:
        lab.restore()
    actual = lib.normalize_output("\n".join(lab.transcript)) + "\n" if lab.transcript else ""
    actual_dir.mkdir(parents=True, exist_ok=True)
    (actual_dir / f"{name}.actual.txt").write_text(actual)
    print(actual, end="")
    expected_file = expected_dir / f"{name}.expected.txt"
    code = 0
    if not expected_file.exists():
        actual_file = actual_dir / f"{name}.actual.txt"
        print(f"no expected file {expected_file}; review {actual_file} and commit it there", file=sys.stderr)
        code = 1
    elif expected_file.read_text() != actual:
        diff = difflib.unified_diff(
            expected_file.read_text().splitlines(), actual.splitlines(), "expected", "actual", lineterm="")
        print("output differs from the expected file:")
        print("\n".join(diff))
        code = 1
    else:
        print(f"output matches {expected_file.name}")
    print(f"Leaves behind: {drills[name].leaves}")
    print(CLEAN_STATE)
    return code


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run a Kafka troubleshooting drill on the local F11 stack.")
    parser.add_argument("name")
    parser.add_argument("--wait", action="store_true", help="pause for Enter before the fix")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.name not in DRILLS:
        print(f"unknown drill {args.name}; choose one of: {', '.join(DRILLS)}", file=sys.stderr)
        return 2
    try:
        settings = settings_from(os.environ)
    except lib.ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2
    env = child_env(os.environ)

    def on_sigterm(*_):
        raise KeyboardInterrupt  # runs the `finally` of run_drill, which restores a stopped broker or Registry

    signal.signal(signal.SIGTERM, on_sigterm)
    lab = Lab(settings, Services(os.environ), Cluster(settings), lambda client_id, flags: ConsumerProc(client_id, flags, env),
              wait=args.wait)
    return run_drill(args.name, lab, wait=args.wait)


if __name__ == "__main__":
    sys.exit(main())
