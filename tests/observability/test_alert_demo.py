"""The F13 demo script with a fake machine: no process, no HTTP, no real waiting (FR-013, FR-014)."""
from __future__ import annotations

import json
import os
import urllib.parse

import pytest

import alert_demo

CLOUD = {
    "KAFKA_BOOTSTRAP_SERVERS": "broker.example:9092", "KAFKA_API_KEY": "k", "KAFKA_API_SECRET": "ks",
    "SCHEMA_REGISTRY_URL": "https://registry.example", "SCHEMA_REGISTRY_API_KEY": "r", "SCHEMA_REGISTRY_API_SECRET": "rs",
}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in list(os.environ):
        if name.startswith(("KAFKA_", "SCHEMA_REGISTRY_", "ADAPTER_", "BUNDLE_VAR_")) or name in ("STREAM_DIR", "LAG_SOURCE",
                                                                                        "PROMETHEUS_PORT", "STREAM_DIR_HOST"):
            monkeypatch.delenv(name)


class FakeMachine:
    """Records every command; Prometheus answers follow from what was done to the consumer and the clock."""

    def __init__(self, root, source="local"):
        self.root, self.local = root, root / "observability" / "local"
        self.local.mkdir(parents=True)
        (self.local / ".env").write_text("WEBHOOK_PASSWORD=x\n")
        self.source = source
        self.commands, self.environments, self.messages = [], [], []
        self.env = {}
        self.time = 0.0
        self.consumer_running = True
        self.stopped_at = self.restarted_at = self.published_at = None
        self.fires = True
        self.success = "1"
        self.failing = {}
        self.no_samples = 0

    # --- what alert_demo calls ---
    def run(self, command, env=None) -> int:
        self.commands.append(" ".join(command))
        self.environments.append(dict(env or {}))
        for text, code in self.failing.items():
            if text in self.commands[-1]:
                return code
        line = self.commands[-1]
        if line.startswith("pkill") or "f12-stop-stream" in line:
            self.consumer_running, self.stopped_at = False, self.time
        elif "f12-start-stream" in line:
            self.consumer_running, self.restarted_at = True, self.time
        elif line.startswith("pgrep"):
            return 0 if self.consumer_running else 1
        elif "bootRun" in line or "run_adapter_local" in line:
            self.published_at = self.time
            self.time += 60
        return 0

    def output(self, command) -> tuple[int, str]:
        if command[0] == "databricks":
            return self.failing.get("databricks", 0), ""
        lines = []
        for status, since in (("firing", self.stopped_at), ("resolved", self.restarted_at)):
            if since is not None and self.fires:
                lines.append(json.dumps({"alertname": alert_demo.ALERT, "status": status}))
        return 0, "\n".join(lines)

    def spawn(self, command, log, env):
        self.commands.append("spawn " + " ".join(command))
        self.environments.append(dict(env))
        self.consumer_running, self.restarted_at = True, self.time
        machine = self

        class Child:
            def poll(self):
                return None if machine.consumer_running else 1

        return Child()

    def fetch(self, url) -> dict:
        if self.source is None:
            raise OSError("connection refused")
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["query"][0]
        unread = not self.consumer_running and self.published_at is not None and self.published_at >= self.stopped_at
        values = {
            "retail_lag_collect_success": self.success,
            "retail_stream_newest_record_age_seconds": "20" if self.consumer_running else "400",
            "retail_stream_records_waiting": "9" if unread else "0",
        }
        if query.startswith("ALERTS"):
            firing = self.fires and not self.consumer_running and self.time - self.stopped_at > 300
            values[query] = "1" if firing else None
        if query == "retail_lag_collect_success" and self.no_samples:
            self.no_samples -= 1
            values[query] = None
        value = values[query]
        result = [] if value is None else [{"metric": {"source": self.source}, "value": [self.time, value]}]
        return {"status": "success", "data": {"result": result}}

    def sleep(self, seconds):
        self.time += seconds

    def monotonic(self):
        return self.time

    def timestamp(self):
        return "2026-12-22T12:00:00Z"

    def echo(self, message):
        self.messages.append(message)


def demo(tmp_path, source="local", running=None):
    machine = FakeMachine(tmp_path, running or source)
    return alert_demo.Demo(source, machine), machine


def test_check_source_accepts_the_matching_exporter(tmp_path):
    subject, machine = demo(tmp_path)

    subject.check_source()

    assert machine.time == 0


def test_check_source_names_the_restart_command_on_a_mismatch(tmp_path):
    subject, _ = demo(tmp_path, "workspace", running="local")

    with pytest.raises(alert_demo.DemoError, match="make f13-restart-exporter LAG_SOURCE=workspace"):
        subject.check_source()


def test_check_source_waits_once_for_the_first_sample(tmp_path):
    subject, machine = demo(tmp_path)
    machine.no_samples = 1

    subject.check_source()

    assert machine.time == 7


def test_check_source_fails_without_a_sample_or_a_stack(tmp_path):
    subject, machine = demo(tmp_path)
    machine.no_samples = 2
    with pytest.raises(alert_demo.DemoError, match="has not produced a sample"):
        subject.check_source()

    machine.source = None
    with pytest.raises(alert_demo.DemoError, match="Prometheus is not reachable"):
        subject.check_source()


def test_the_backfill_is_one_paced_day_with_a_linger_unless_set(tmp_path, monkeypatch):
    subject, machine = demo(tmp_path)
    subject.backfill()

    assert machine.commands == ["scripts/run_adapter_local.sh"]
    env = machine.environments[0]
    assert [env[n] for n in ("ADAPTER_RATE_EVENTS_PER_SEC", "ADAPTER_METRICS_LINGER_SECONDS", "ADAPTER_FROM_DATE",
                             "ADAPTER_TO_DATE")] == ["100", "15", "2026-11-30", "2026-11-30"]

    monkeypatch.setenv("ADAPTER_FROM_DATE", "2026-11-29")
    (machine.local / ".env").write_text("ADAPTER_METRICS_PORT=9500\n")
    subject = alert_demo.Demo("local", machine)
    subject.backfill()
    assert machine.environments[-1]["ADAPTER_FROM_DATE"] == "2026-11-29"
    assert machine.environments[-1]["ADAPTER_METRICS_PORT"] == "9500"


def test_a_workspace_backfill_hands_the_cloud_settings_of_the_stack_env_to_the_adapter(tmp_path):
    machine = FakeMachine(tmp_path, "workspace")
    (machine.local / ".env").write_text("".join(f"{k}={v}\n" for k, v in CLOUD.items()))

    alert_demo.Demo("workspace", machine).backfill()

    assert machine.commands == ["./gradlew :pos-adapter:bootRun"]
    assert {k: machine.environments[0][k] for k in CLOUD} == CLOUD


def test_a_workspace_backfill_needs_all_six_cloud_settings(tmp_path):
    subject, machine = demo(tmp_path, "workspace")

    with pytest.raises(alert_demo.DemoError, match="KAFKA_API_SECRET"):
        subject.backfill()
    assert machine.commands == []


def test_set_source_rewrites_only_its_line(tmp_path):
    subject, machine = demo(tmp_path, "workspace")
    env_file = machine.local / ".env"
    env_file.write_text("KAFKA_API_SECRET=keep\nLAG_SOURCE=local\n# LAG_SOURCE=comment\n")

    subject.set_source()

    assert env_file.read_text() == "KAFKA_API_SECRET=keep\nLAG_SOURCE=workspace\n# LAG_SOURCE=comment\n"
    env_file.write_text("A=1")
    subject.set_source()
    assert env_file.read_text() == "A=1\nLAG_SOURCE=workspace\n"


# --- the alert demo, local source (US2) ---

def steps(machine) -> list[str]:
    """The commands without the consumer checks, named by what they do."""
    names = {"scripts/run_adapter_local.sh": "publish", "pkill -f src/01b_stream_ingest.py": "stop"}
    out = []
    for command in machine.commands:
        if command.startswith("pgrep"):
            continue
        out.append(names.get(command, "restart" if command.startswith("spawn") else command))
    return out


def test_the_local_demo_runs_the_steps_in_order_and_waits_six_minutes(tmp_path):
    subject, machine = demo(tmp_path)

    subject.run_demo()

    assert steps(machine) == ["publish", "stop", "publish", "publish", "restart"]
    assert machine.restarted_at - machine.stopped_at >= 360 + 2 * 60
    assert machine.commands[-1].endswith("src/01b_stream_ingest.py")
    assert machine.environments[-1]["STREAM_DIR"] == str(tmp_path / "tmp" / "stream")
    assert any("firing" in m for m in machine.messages) and any("resolved" in m for m in machine.messages)


def test_the_demo_publishes_one_day_each_time(tmp_path):
    subject, machine = demo(tmp_path)

    subject.run_demo()

    dates = {(e["ADAPTER_FROM_DATE"], e["ADAPTER_TO_DATE"])
             for c, e in zip(machine.commands, machine.environments) if "run_adapter_local" in c}
    assert dates == {("2026-11-30", "2026-11-30")}


def test_the_stimulus_is_never_the_producer(tmp_path):
    subject, machine = demo(tmp_path)

    subject.run_demo()

    assert [c for c in machine.commands if c.startswith(("pkill", "kill"))] == ["pkill -f src/01b_stream_ingest.py"]


def test_it_fails_at_once_without_a_consumer_or_a_stack(tmp_path):
    subject, machine = demo(tmp_path)
    machine.consumer_running = False
    with pytest.raises(alert_demo.DemoError, match="make f12-local"):
        subject.run_demo()
    assert steps(machine) == [] and machine.time == 0

    machine.source = None
    with pytest.raises(alert_demo.DemoError, match="Prometheus"):
        subject.run_demo()
    assert steps(machine) == [] and machine.time == 0


@pytest.mark.parametrize(("line", "refused"), [
    ("KAFKA_API_KEY=abc", True), ("KAFKA_API_SECRET=abc", True), ("SCHEMA_REGISTRY_API_KEY=abc", True),
    ("SCHEMA_REGISTRY_API_SECRET=abc", True), ("KAFKA_BOOTSTRAP_SERVERS=broker.example:9092", True),
    ("KAFKA_BOOTSTRAP_SERVERS=localhost:19092", False), ("KAFKA_API_KEY=", False),
])
def test_cloud_settings_in_the_root_env_are_refused_before_anything_stops(tmp_path, line, refused):
    subject, machine = demo(tmp_path)
    (tmp_path / ".env").write_text(line + "\n")

    if refused:
        with pytest.raises(alert_demo.DemoError, match="Confluent Cloud") as error:
            subject.run_demo()
        assert "abc" not in str(error.value) and machine.commands == []
    else:
        subject.run_demo()


@pytest.mark.parametrize(("env_var", "value", "refused"), [
    # Shell env wins over file (F12 load_env precedence): a shell-provided cloud key must also be refused.
    ("KAFKA_API_KEY", "shell-secret", True),
    ("KAFKA_API_SECRET", "shell-secret", True),
    ("SCHEMA_REGISTRY_API_KEY", "shell-secret", True),
    ("SCHEMA_REGISTRY_API_SECRET", "shell-secret", True),
    ("KAFKA_BOOTSTRAP_SERVERS", "broker.cloud.example:9092", True),
    ("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:19092", False),
    # Empty shell overrides are not treated as "set".
    ("KAFKA_API_KEY", "", False),
])
def test_cloud_settings_in_the_shell_env_are_refused_before_anything_stops(tmp_path, env_var, value, refused):
    subject, machine = demo(tmp_path)
    machine.env[env_var] = value
    # root .env is clean to prove the shell is the only source being checked.
    (tmp_path / ".env").write_text("")

    if refused:
        with pytest.raises(alert_demo.DemoError, match="Confluent Cloud") as error:
            subject.run_demo()
        assert "shell-secret" not in str(error.value) and machine.commands == []
    else:
        subject.run_demo()


def test_a_different_stream_directory_is_refused(tmp_path):
    subject, machine = demo(tmp_path)
    (tmp_path / ".env").write_text("STREAM_DIR=elsewhere\n")

    with pytest.raises(alert_demo.DemoError, match="STREAM_DIR_HOST"):
        subject.run_demo()
    assert machine.commands == []


def test_a_matching_custom_stream_directory_is_accepted(tmp_path):
    machine = FakeMachine(tmp_path)
    (tmp_path / ".env").write_text("STREAM_DIR=tmp/other\n")
    (machine.local / ".env").write_text("STREAM_DIR_HOST=../../tmp/other\n")

    alert_demo.Demo("local", machine).run_demo()

    assert machine.environments[-1]["STREAM_DIR"] == str(tmp_path / "tmp" / "other")


def test_the_restarted_consumer_uses_the_busy_port_overrides(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHEMA_REGISTRY_PORT", "18081")
    subject, machine = demo(tmp_path)

    subject.run_demo()

    assert machine.environments[-1]["SCHEMA_REGISTRY_URL"] == "http://127.0.0.1:18081"


@pytest.mark.parametrize("interruption", [KeyboardInterrupt, alert_demo.DemoError("boom")])
def test_an_interruption_after_the_stop_prints_the_restart_command(tmp_path, interruption):
    subject, machine = demo(tmp_path)
    sleep = machine.sleep

    def interrupted(seconds):
        if machine.stopped_at is not None:
            raise interruption
        sleep(seconds)

    machine.sleep = interrupted
    with pytest.raises((KeyboardInterrupt, alert_demo.DemoError)):
        subject.run_demo()

    assert any("make f12-local" in message for message in machine.messages)


def test_an_alert_that_does_not_fire_still_restarts_the_consumer_and_fails(tmp_path):
    subject, machine = demo(tmp_path)
    machine.fires = False

    with pytest.raises(alert_demo.DemoError, match="did not fire"):
        subject.run_demo()

    assert steps(machine)[-1] == "restart" and machine.consumer_running


def test_main_runs_the_demo_and_maps_failures_to_exit_codes(tmp_path):
    _, machine = demo(tmp_path)
    assert alert_demo.main(["demo", "--source", "local"], machine) == 0

    machine.consumer_running = False
    assert alert_demo.main(["demo", "--source", "local"], machine) == 1
    assert alert_demo.main(["demo", "--source", "other"], machine) == 2


# --- the alert demo, workspace source (US2, not run live) ---

UNAVAILABLE = "workspace path not available in this environment"


def workspace(tmp_path, monkeypatch, cloud=CLOUD):
    monkeypatch.setenv("BUNDLE_VAR_stream_service_principal", "app-id")
    machine = FakeMachine(tmp_path, "workspace")
    (machine.local / ".env").write_text("".join(f"{k}={v}\n" for k, v in cloud.items()))
    return alert_demo.Demo("workspace", machine), machine


def stops(machine) -> list[str]:
    return [c for c in machine.commands if "stop" in c or c.startswith("pkill")]


def test_the_workspace_demo_stops_and_starts_the_stream_in_order(tmp_path, monkeypatch):
    subject, machine = workspace(tmp_path, monkeypatch)

    subject.run_demo()

    publish = "./gradlew :pos-adapter:bootRun"
    assert machine.commands == [publish, "make f12-stop-stream", publish, publish, "make f12-start-stream"]
    assert machine.restarted_at - machine.stopped_at >= 360 + 2 * 60


@pytest.mark.parametrize("break_it", [
    lambda m, mp: (m.local / ".env").write_text("KAFKA_API_KEY=k\n"),
    lambda m, mp: mp.delenv("BUNDLE_VAR_stream_service_principal"),
    lambda m, mp: m.failing.update(databricks=1),
    lambda m, mp: m.failing.update(bootRun=1),
    lambda m, mp: setattr(m, "success", "0"),
    lambda m, mp: setattr(m, "source", None),
], ids=["cloud settings", "bundle variable", "databricks login", "broker", "workspace lag", "stack"])
def test_an_unavailable_workspace_stops_nothing(tmp_path, monkeypatch, break_it):
    _, machine = workspace(tmp_path, monkeypatch)
    break_it(machine, monkeypatch)
    subject = alert_demo.Demo("workspace", machine)

    with pytest.raises(alert_demo.DemoError, match=UNAVAILABLE):
        subject.run_demo()

    assert stops(machine) == []
    assert alert_demo.main(["demo", "--source", "workspace"], machine) == 1


def test_an_interrupted_workspace_demo_prints_how_to_start_the_stream(tmp_path, monkeypatch):
    subject, machine = workspace(tmp_path, monkeypatch)
    sleep = machine.sleep

    def interrupted(seconds):
        if machine.stopped_at is not None:
            raise KeyboardInterrupt
        sleep(seconds)

    machine.sleep = interrupted
    with pytest.raises(KeyboardInterrupt):
        subject.run_demo()

    assert any("make f12-start-stream" in message for message in machine.messages)
