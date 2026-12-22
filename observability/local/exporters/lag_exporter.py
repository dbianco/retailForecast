"""F13 lag exporter: F12's ingest lag as Prometheus metrics on ``:9108/metrics`` (contracts/metrics.md).

A background thread measures; a scrape only reads the last good result, so it never waits for the broker or a
warehouse. A value that is unknown is absent, never zero, and a result that is not renewed in time expires. The offset
age is computed at scrape time from the newest broker timestamp. F12's code is called, not changed (research R5).

Exit codes: 0 stopped, 2 configuration or credentials.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import logging
import os
import re
import signal
import sys
import threading
import time
from collections.abc import Mapping

from prometheus_client import CollectorRegistry, start_http_server
from prometheus_client.core import GaugeMetricFamily

import stream_ingest_lib as ingest
import stream_lag_lib as lag

PORT = 9108
CLOUD_KEYS = ("KAFKA_BOOTSTRAP_SERVERS", "KAFKA_API_KEY", "KAFKA_API_SECRET", "SCHEMA_REGISTRY_URL",
              "SCHEMA_REGISTRY_API_KEY", "SCHEMA_REGISTRY_API_SECRET")
SECRET_KEYS = ("DATABRICKS_CLIENT_SECRET", "DATABRICKS_TOKEN", "KAFKA_API_KEY", "KAFKA_API_SECRET",
               "SCHEMA_REGISTRY_API_KEY", "SCHEMA_REGISTRY_API_SECRET")
_OBSERVER_KEYS = ("DATABRICKS_HOST", "DATABRICKS_CLIENT_ID", "DATABRICKS_CLIENT_SECRET", "WAREHOUSE_ID")
LOCAL_MINIMUM_TTL_S = 30

log = logging.getLogger("lag_exporter")


@dataclasses.dataclass(frozen=True)
class Config:
    source: str
    lag_interval: float
    reconciliation_interval: float
    kafka_docker_port: int
    stream_dir: str
    warehouse_id: str | None = None
    host: str | None = None
    client_id: str | None = None
    client_secret: str | None = dataclasses.field(default=None, repr=False)
    catalog: str = "workspace"
    schema: str = "retail_demo"

    @property
    def reconciliation_enabled(self) -> bool:
        return all((self.host, self.client_id, self.client_secret, self.warehouse_id))


def load_config(env: Mapping[str, str]) -> Config:
    def get(name: str) -> str | None:
        return (env.get(name) or "").strip() or None

    def number(name: str, default: int) -> int:
        value = get(name)
        if value is None:
            return default
        if not re.fullmatch(r"[0-9]+", value) or int(value) <= 0:
            raise ingest.ConfigurationError(f"{name} must be a positive whole number")
        return int(value)

    source = get("LAG_SOURCE") or "local"
    if source not in ("local", "workspace"):
        raise ingest.ConfigurationError("LAG_SOURCE is local or workspace")
    host = get("DATABRICKS_HOST")
    if host and host.lower().startswith("http://"):
        raise ingest.ConfigurationError("DATABRICKS_HOST must use https")
    if source == "workspace":
        missing = [name for name in _OBSERVER_KEYS if not get(name)]
        if missing:
            raise ingest.ConfigurationError(f"LAG_SOURCE=workspace needs {', '.join(missing)}")
        if get("DATABRICKS_TOKEN"):
            raise ingest.ConfigurationError(
                "DATABRICKS_TOKEN is not accepted: unset it, the exporter uses the observer principal's OAuth credentials")
    IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

    def identifier(name: str, default: str) -> str:
        value = get(name) or default
        if not IDENT.fullmatch(value):
            raise ingest.ConfigurationError(
                f"{name} must be a Unity Catalog identifier (letters, digits, underscore; first char not a digit)")
        return value

    return Config(
        source=source,
        lag_interval=number("LAG_INTERVAL_SECONDS", 5 if source == "local" else 60),
        reconciliation_interval=number("RECONCILIATION_INTERVAL_SECONDS", 900),
        kafka_docker_port=number("KAFKA_DOCKER_PORT", 9094),
        stream_dir=get("STREAM_DIR") or ingest.DEFAULT_STREAM_DIR,
        warehouse_id=get("WAREHOUSE_ID"),
        host=host,
        client_id=get("DATABRICKS_CLIENT_ID"),
        client_secret=get("DATABRICKS_CLIENT_SECRET"),
        catalog=identifier("RECONCILIATION_CATALOG", "workspace"),
        schema=identifier("RECONCILIATION_SCHEMA", "retail_demo"),
    )


def statements_for(config: Config):
    """The statement API as the observer principal; ``auth_type`` keeps the SDK from using any other credential."""
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(host=config.host, client_id=config.client_id, client_secret=config.client_secret,
                           auth_type="oauth-m2m").statement_execution


def container_offsets(port: int, read=lag.broker_offsets):
    """F12's offset reader, pointed at the broker listener that a container can reach."""
    def offsets(settings: ingest.Settings):
        return read(dataclasses.replace(settings, bootstrap_servers=f"host.docker.internal:{port}"))

    return offsets


def collect_lag(config: Config, env: Mapping[str, str], *, measure=lag.measure_lag, offsets=lag.broker_offsets,
                statements=None) -> dict:
    """One lag object of F12. A local collection sees none of the cloud settings; ``env`` itself is not changed."""
    values = {**env, "STREAM_DIR": config.stream_dir}
    if config.source == "local":
        for name in CLOUD_KEYS:
            values.pop(name, None)
        return measure("local", values, offsets=container_offsets(config.kafka_docker_port, offsets))
    return measure("workspace", values, warehouse_id=config.warehouse_id, statements=statements)


class Collection:
    """The last good result of a repeated measurement, which expires when it is not renewed in time."""

    def __init__(self, name: str, collect, interval: float, ttl: float, *, monotonic=time.monotonic,
                 now=lambda: dt.datetime.now(dt.timezone.utc), secrets: tuple = ()):
        self.name, self.collect, self.interval, self.ttl = name, collect, interval, ttl
        self.monotonic, self.now, self.secrets = monotonic, now, secrets
        self._lock = threading.Lock()
        self._sample = self._taken_at = self._succeeded = self._last_success = self._started = None

    def collect_once(self) -> None:
        with self._lock:
            if self._started is None:
                self._started = self.monotonic()
        try:
            sample = self.collect()
        except Exception as error:
            message = f"{type(error).__name__}: {str(error).split(chr(10))[0]}"
            for secret in self.secrets:
                message = message.replace(secret, "***")
            with self._lock:
                changed, self._succeeded = self._succeeded is not False, False
            if changed:
                log.warning("%s collection failed: %s", self.name, message[:500])
            return
        with self._lock:
            changed, self._succeeded = self._succeeded is not True, True
            self._sample, self._taken_at, self._last_success = sample, self.monotonic(), self.now()
        if changed:
            log.info("%s collection works", self.name)

    def state(self) -> tuple:
        """``(sample or None, succeeded or None before the first attempt ended, time of the last success)``."""
        with self._lock:
            if self._succeeded is None:
                # A first attempt that hangs (the SDK retries for minutes) must not stay invisible.
                hung = self._started is not None and self.monotonic() - self._started > self.ttl
                return None, (False if hung else None), None
            fresh = self._taken_at is not None and self.monotonic() - self._taken_at <= self.ttl
            return (self._sample if fresh else None), self._succeeded and fresh, self._last_success

    def run(self, stop: threading.Event) -> None:
        while not stop.is_set():
            self.collect_once()
            stop.wait(self.interval)


def _gauge(name: str, documentation: str, value, source: str | None = None):
    family = GaugeMetricFamily(name, documentation, labels=["source"] if source else [])
    family.add_metric([source] if source else [], value)
    return family


class LagCollection(Collection):
    def __init__(self, collect, source: str, interval: float, **keywords):
        ttl = max(2 * interval, LOCAL_MINIMUM_TTL_S) if source == "local" else 2 * interval
        super().__init__("lag", collect, interval, ttl, **keywords)
        self.source = source

    def families(self):
        sample, succeeded, last_success = self.state()
        if succeeded is None:
            return
        yield _gauge("retail_lag_collect_success", "1 if the last lag measurement worked", int(succeeded), self.source)
        if last_success is not None:
            yield _gauge("retail_lag_last_success_timestamp_seconds", "Time of the last good lag measurement",
                         last_success.timestamp(), self.source)
        if sample is None:
            return
        newest = sample.get("newest_broker_timestamp")
        if newest:
            yield _gauge("retail_stream_newest_record_age_seconds", "Age of the newest record the ingest stored",
                         round((self.now() - dt.datetime.fromisoformat(newest)).total_seconds(), 3), self.source)
        if sample.get("records_waiting") is not None:
            yield _gauge("retail_stream_records_waiting", "Broker end offsets minus stored offsets",
                         sample["records_waiting"], self.source)


def _reconciliation_query(catalog: str, schema: str) -> str:
    """Build the reconciliation query from the configured catalog/schema so a redeploy under a non-default
    catalog or schema still works. The two identifiers are validated by `settings_from_env` to match
    `^[A-Za-z_][A-Za-z0-9_]*$` before this function is reached, so backtick quoting is safe."""
    return (
        "SELECT count(*), sum(bad_row_count), sum(total_units_delta), sum(total_net_revenue_delta), "
        f"sum(missing_in_stream_count) FROM `{catalog}`.`{schema}`.v_stream_reconciliation_health"
    )
RECONCILIATION_SERIES = (
    ("retail_reconciliation_days", "Business dates compared"),
    ("retail_reconciliation_bad_rows", "Rows that differ between stream and batch"),
    ("retail_reconciliation_units_delta", "Sum of absolute unit differences"),
    ("retail_reconciliation_net_revenue_delta", "Sum of absolute net revenue differences"),
    ("retail_reconciliation_missing_in_stream_rows", "Batch rows with no stream units"),
)


def collect_reconciliation(statements, warehouse_id: str, catalog: str, schema: str) -> dict:
    """The sums over all dates, by series name; empty when no date has stream events."""
    # The SQL API returns every value as text; cast to the numeric types callers expect.
    row = lag._query(statements, warehouse_id, _reconciliation_query(catalog, schema))[0]
    if int(row[0]) == 0:
        return {}
    return {name: float(value) for (name, _), value in zip(RECONCILIATION_SERIES, row)}


class ReconciliationCollection(Collection):
    def __init__(self, collect, interval: float, **keywords):
        super().__init__("reconciliation", collect, interval, 2 * interval, **keywords)

    def families(self):
        sample, succeeded, _ = self.state()
        if succeeded is None:
            return
        yield _gauge("retail_reconciliation_collect_success", "1 if the last reconciliation query worked", int(succeeded))
        for name, documentation in RECONCILIATION_SERIES:
            if sample and name in sample:
                yield _gauge(name, documentation, sample[name])


class _Collector:
    def __init__(self, collections):
        self.collections = collections

    def collect(self):
        for collection in self.collections:
            yield from collection.families()


def build_registry(collections) -> CollectorRegistry:
    registry = CollectorRegistry(auto_describe=False)
    registry.register(_Collector(list(collections)))
    return registry


def build_collections(config: Config, env: Mapping[str, str]) -> list[Collection]:
    secrets = tuple(env[name] for name in SECRET_KEYS if env.get(name))
    client: list = []

    def statements():
        if not client:  # built on first use, so that a workspace that cannot be reached is a failed collection
            client.append(statements_for(config))
        return client[0]

    def measure_once() -> dict:
        return collect_lag(config, env, statements=statements() if config.source == "workspace" else None)

    collections: list[Collection] = [LagCollection(measure_once, config.source, config.lag_interval, secrets=secrets)]
    if config.reconciliation_enabled:
        collections.append(ReconciliationCollection(
            lambda: collect_reconciliation(statements(), config.warehouse_id, config.catalog, config.schema),
            config.reconciliation_interval,
            secrets=secrets))
    return collections


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    logging.getLogger("databricks").setLevel(logging.CRITICAL)  # its messages could carry request details
    env = dict(os.environ)
    try:
        config = load_config(env)
    except ingest.ConfigurationError as error:
        log.error("%s", error)
        return 2
    collections = build_collections(config, env)
    stop = threading.Event()
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: stop.set())
    start_http_server(PORT, registry=build_registry(collections))
    log.info("serving :%d, lag source %s every %ss, reconciliation %s", PORT, config.source, config.lag_interval,
             "on" if config.reconciliation_enabled else "off (no observer credentials)")
    for collection in collections:
        threading.Thread(target=collection.run, args=(stop,), name=collection.name, daemon=True).start()
    stop.wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
