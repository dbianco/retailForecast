"""F13b workspace export: job state and stream lag as Datadog gauges (data-model.md "Job sample"). NOT RUN in a workspace.

Pure logic: the notebook ``11_metrics_export.py`` gives it readers for the daily job and the stream status view, and a
sender. A value that is unknown is not sent, never sent as zero. The key never appears in a message.
"""
from __future__ import annotations

import datetime as dt
import logging

from datadog_site import check_site, https_json

TIMEOUT_S = 30
GAUGE = 3
EXPORT_JOB = "retail_metrics_export"
DAILY_JOB = "retail_daily"
STREAM = "retail_stream"

log = logging.getLogger("metrics_export")


def _series(metric: str, value, job: str, unix_time: int) -> dict:
    return {"metric": f"retail.jobs.{metric}", "type": GAUGE, "points": [{"timestamp": unix_time, "value": value}],
            "tags": [f"job:{job}"]}


def _read(name: str, reader):
    try:
        return reader()
    except Exception as error:  # an unreadable value is unknown; the others are still sent
        log.warning("%s is unknown: %s", name, type(error).__name__)
        return None


def last_run(runs):
    """``(succeeded, duration_seconds)`` of the first of the job's ended runs, newest first, or None without one.

    The duration is None when the run lacks a start or an end time.
    """
    run = next(iter(runs), None)
    if run is None:
        return None
    succeeded = run.state.result_state is not None and run.state.result_state.value == "SUCCESS"
    duration = (run.end_time - run.start_time) / 1000 if run.end_time and run.start_time else None
    return succeeded, duration


def newest_record(spark, view: str):
    """The newest broker timestamp (UTC) of the stream status view; None when the view is missing or empty."""
    if not spark.catalog.tableExists(view):
        return None
    millis = spark.sql(f"SELECT unix_millis(max(newest_broker_timestamp)) AS newest FROM {view}").first()["newest"]
    return None if millis is None else dt.datetime.fromtimestamp(millis / 1000, tz=dt.timezone.utc)


def build_series(daily_run, newest_record, now: dt.datetime) -> list:
    """``daily_run()`` gives ``(succeeded, duration_seconds)`` of the last ended run of the daily job, or None.

    ``newest_record()`` gives the newest broker timestamp (timezone aware) of the stream status view, or None.
    """
    unix_time = int(now.timestamp())
    series = [_series("export_heartbeat", 1, EXPORT_JOB, unix_time)]
    run = _read("the daily job", daily_run)
    if run is not None:
        succeeded, duration = run
        series.append(_series("last_run_success", int(succeeded), DAILY_JOB, unix_time))
        if duration is not None:
            series.append(_series("last_run_duration_seconds", duration, DAILY_JOB, unix_time))
    newest = _read("the stream offset age", newest_record)
    if newest is not None:
        age = round((now - newest).total_seconds(), 3)
        series.append(_series("stream_offset_age_seconds", age, STREAM, unix_time))
    return series


def export(dd_site: str, api_key: str | None, daily_run, newest_record, *, send=https_json, now=None, echo=print) -> int:
    """Sends the series and returns how many. An unknown site fails before anything is read or sent."""
    site = check_site(dd_site)
    if not api_key:
        echo("Datadog export not configured: no key in the secret scope; nothing sent")
        return 0
    series = build_series(daily_run, newest_record, now or dt.datetime.now(dt.timezone.utc))
    try:
        send("POST", site, "/api/v2/series", {"DD-API-KEY": api_key}, {"series": series}, timeout=TIMEOUT_S)
    except Exception as error:
        detail = str(error).split("\n")[0].replace(api_key, "***")
        raise RuntimeError(f"sending to Datadog failed: {type(error).__name__}: {detail}") from None
    echo(f"sent {len(series)} series to {site}")
    return len(series)
