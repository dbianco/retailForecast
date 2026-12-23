"""The workspace export with fake readers and sender (F13b, FR-014, FR-015). Gates W1 and W2 are not run."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import metrics_export_lib as export_lib

ROOT = Path(__file__).resolve().parents[2]
NOW = dt.datetime(2026, 12, 23, 12, 0, 0, tzinfo=dt.timezone.utc)


class Sender:
    def __init__(self, error=None):
        self.calls, self.error = [], error

    def __call__(self, method, site, path, headers, body=None, timeout=None):
        if self.error:
            raise self.error
        self.calls.append((method, site, path, headers, body, timeout))


def export(send, *, site="datadoghq.eu", key="api-secret", daily=lambda: (True, 812.5),
           newest=lambda: NOW - dt.timedelta(seconds=90), messages=None):
    return export_lib.export(site, key, daily, newest, send=send, now=NOW,
                             echo=(messages.append if messages is not None else lambda _: None))


def values(send) -> dict:
    return {s["metric"]: (s["points"][0]["value"], s["tags"]) for s in send.calls[0][4]["series"]}


def test_sends_the_heartbeat_the_daily_job_and_the_offset_age():
    send = Sender()

    assert export(send) == 4

    assert send.calls[0][:3] == ("POST", "datadoghq.eu", "/api/v2/series")
    assert send.calls[0][5] == 30
    assert values(send) == {
        "retail.jobs.export_heartbeat": (1, ["job:retail_metrics_export"]),
        "retail.jobs.last_run_success": (1, ["job:retail_daily"]),
        "retail.jobs.last_run_duration_seconds": (812.5, ["job:retail_daily"]),
        "retail.jobs.stream_offset_age_seconds": (90.0, ["job:retail_stream"]),
    }


def test_a_failed_run_is_zero():
    send = Sender()

    export(send, daily=lambda: (False, 10.0))

    assert values(send)["retail.jobs.last_run_success"][0] == 0


def unreadable():
    raise PermissionError("cannot read with api-secret")


@pytest.mark.parametrize("reader", [lambda: None, unreadable])
def test_an_unknown_value_is_not_sent_and_the_heartbeat_always_is(reader, caplog):
    send = Sender()

    assert export(send, daily=reader, newest=reader) == 1

    assert list(values(send)) == ["retail.jobs.export_heartbeat"]
    assert "api-secret" not in caplog.text


@pytest.mark.parametrize("key", [None, ""])
def test_without_a_key_it_says_not_configured_and_sends_nothing(key):
    send, messages = Sender(), []

    assert export(send, key=key, messages=messages) == 0

    assert send.calls == []
    assert "not configured" in messages[0]


def test_an_unknown_site_fails_before_sending():
    send = Sender()

    with pytest.raises(ValueError, match="DD_SITE"):
        export(send, site="datadoghq.example")
    assert send.calls == []


def test_a_failed_send_raises_without_the_key():
    with pytest.raises(RuntimeError) as raised:
        export(Sender(OSError("refused api-secret")))

    assert "api-secret" not in str(raised.value) and "***" in str(raised.value)


def test_the_job_is_paused_on_its_own_and_the_daily_job_does_not_depend_on_it():
    jobs = yaml.safe_load((ROOT / "databricks.yml").read_text())["resources"]["jobs"]
    job = jobs["retail_metrics_export"]

    assert job["schedule"]["pause_status"] == "PAUSED"
    (task,) = job["tasks"]
    assert task["notebook_task"]["notebook_path"] == "./src/11_metrics_export.py"
    assert task["notebook_task"]["base_parameters"]["daily_job_id"] == "${resources.jobs.retail_daily.id}"
    assert "new_cluster" not in task and "existing_cluster_id" not in task
    assert "metrics_export" not in str(jobs["retail_daily"])


def run_of(state, start=1_000_000, end=1_812_500):
    result = None if state is None else SimpleNamespace(value=state)
    return SimpleNamespace(state=SimpleNamespace(result_state=result), start_time=start, end_time=end)


@pytest.mark.parametrize("state, succeeded", [("SUCCESS", True), ("FAILED", False), ("CANCELED", False), (None, False)])
def test_the_last_run_gives_success_and_seconds(state, succeeded):
    assert export_lib.last_run([run_of(state), run_of("SUCCESS", end=2_000_000)]) == (succeeded, 812.5)


@pytest.mark.parametrize("start, end", [(1_000_000, 0), (1_000_000, None), (None, 2_000_000)])
def test_a_run_without_both_times_has_no_duration(start, end):
    assert export_lib.last_run([run_of("SUCCESS", start, end)]) == (True, None)


def test_a_job_that_never_ran_has_no_state():
    assert export_lib.last_run([]) is None


class Spark:
    def __init__(self, exists=True, newest=None):
        self.catalog = SimpleNamespace(tableExists=lambda name: exists)
        self.exists, self.newest, self.statements = exists, newest, []

    def sql(self, statement):
        assert self.exists, "a missing view must not be queried"
        self.statements.append(statement)
        return SimpleNamespace(first=lambda: {"newest": self.newest})


@pytest.mark.parametrize("spark", [Spark(exists=False), Spark(newest=None)], ids=["missing", "empty"])
def test_a_missing_or_empty_status_view_has_no_newest_record(spark):
    assert export_lib.newest_record(spark, "c.s.status") is None


def test_the_newest_record_is_read_in_utc():
    spark = Spark(newest=int(NOW.timestamp() * 1000) + 250)

    assert export_lib.newest_record(spark, "c.s.status") == NOW + dt.timedelta(milliseconds=250)
    assert spark.statements == ["SELECT unix_millis(max(newest_broker_timestamp)) AS newest FROM c.s.status"]


def test_the_notebook_reads_through_the_library():
    notebook = (ROOT / "src" / "11_metrics_export.py").read_text()

    assert "export_lib.last_run(" in notebook and "export_lib.newest_record(spark, " in notebook
