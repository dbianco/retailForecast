"""F13b: the lag gauges of the local stream, from F12's lag function to Datadog (research R8). NOT RUN against Datadog.

It runs in the lag exporter's image next to ``lag_exporter.py`` and reuses its ``collect_lag`` with the local source.
Every 15 s it posts ``retail.stream.offset_age_seconds`` and ``retail.stream.records_waiting``. An unknown value is not
sent, never sent as zero. A failure is logged when the state changes, not per sample.

Exit codes: 0 stopped, 2 configuration.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import signal
import sys
import threading
import time
from collections.abc import Mapping

import lag_exporter
from datadog_site import check_site, https_json

INTERVAL_S = 15
TIMEOUT_S = 10
GAUGE = 3  # the series type of the v2 metrics API
TAGS = ["source:local"]

log = logging.getLogger("dd_publisher")


class ConfigurationError(Exception):
    pass


def series(sample: Mapping, now: dt.datetime, unix_time: int) -> list:
    values = {}
    newest = sample.get("newest_broker_timestamp")
    if newest:
        values["retail.stream.offset_age_seconds"] = round((now - dt.datetime.fromisoformat(newest)).total_seconds(), 3)
    if sample.get("records_waiting") is not None:
        values["retail.stream.records_waiting"] = sample["records_waiting"]
    return [{"metric": metric, "type": GAUGE, "points": [{"timestamp": unix_time, "value": value}], "tags": TAGS}
            for metric, value in values.items()]


class Publisher:
    def __init__(self, env: Mapping[str, str], *, measure=None, offsets=None, send=https_json,
                 now=lambda: dt.datetime.now(dt.timezone.utc), clock=time.time):
        api_key = (env.get("DD_API_KEY") or "").strip()
        if not api_key:
            raise ConfigurationError("DD_API_KEY is not set")
        try:
            self.site = check_site(env.get("DD_SITE"))
            self.config = lag_exporter.load_config({**env, "LAG_SOURCE": "local"})
        except Exception as error:
            raise ConfigurationError(str(error)) from None
        self.env, self.send, self.now, self.clock = dict(env), send, now, clock
        self.api_key = api_key
        self.collect_options = {key: value for key, value in (("measure", measure), ("offsets", offsets)) if value}
        self._states: dict = {}

    def once(self) -> None:
        try:
            sample = lag_exporter.collect_lag(self.config, self.env, **self.collect_options)
            body = series(sample, self.now(), int(self.clock()))
        except Exception as error:
            self._state("measure", False, "lag cannot be measured", error)
            return
        self._state("measure", True, "lag is measured")
        if not body:
            return
        try:
            self.send("POST", self.site, "/api/v2/series", {"DD-API-KEY": self.api_key}, {"series": body},
                      timeout=TIMEOUT_S)
        except Exception as error:
            self._state("send", False, "lag cannot be sent", error)
            return
        self._state("send", True, "lag is sent")

    def _state(self, name: str, works: bool, message: str, error: Exception | None = None) -> None:
        if self._states.get(name) is works:
            return
        self._states[name] = works
        if works:
            log.info(message)
            return
        detail = f"{type(error).__name__}: {str(error).split(chr(10))[0]}".replace(self.api_key, "***")
        log.warning("%s: %s", message, detail[:300])


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    try:
        publisher = Publisher(dict(os.environ))
    except ConfigurationError as error:
        log.error("%s", error)
        return 2
    stop = threading.Event()
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: stop.set())
    log.info("sending the local lag to %s every %ss", publisher.site, INTERVAL_S)
    while not stop.is_set():
        publisher.once()
        stop.wait(INTERVAL_S)
    return 0


if __name__ == "__main__":
    sys.exit(main())
