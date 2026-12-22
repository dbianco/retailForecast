"""F13 demo driver behind ``make f13-backfill``, ``f13-restart-exporter`` and ``f13-alert-demo``.

It watches the running stack only through Prometheus and the receiver's log, and its stimulus is always the consumer,
never the producer (FR-014). ``LAG_SOURCE`` picks the side. The workspace side has not been run.

Exit codes: 0 done, 1 failure or precondition, 2 configuration.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import stream_ingest_lib as ingest  # noqa: E402

CLOUD_KEYS = ("KAFKA_BOOTSTRAP_SERVERS", "KAFKA_API_KEY", "KAFKA_API_SECRET", "SCHEMA_REGISTRY_URL",
              "SCHEMA_REGISTRY_API_KEY", "SCHEMA_REGISTRY_API_SECRET")
ALERT = "retail_stream_lag_exceeds_5m"
CONSUMER = "src/01b_stream_ingest.py"
AGE = "retail_stream_newest_record_age_seconds"
WAITING = "retail_stream_records_waiting"
STOPPED_WAIT_S = 360
FRESH_AGE_S = 120  # well under the 300 s threshold
BACKFILL_DEFAULTS = {
    "ADAPTER_RATE_EVENTS_PER_SEC": "100",
    "ADAPTER_METRICS_LINGER_SECONDS": "15",
    "ADAPTER_FROM_DATE": "2026-11-30",
    "ADAPTER_TO_DATE": "2026-11-30",
}


class DemoError(Exception):
    """A precondition or a step failed. The message never holds a setting's value."""


class Machine:
    """The side effects of the demo, so that the tests can replace them."""

    root = ROOT
    local = ROOT / "observability" / "local"
    env = os.environ

    def run(self, command, env=None) -> int:
        return subprocess.run(command, cwd=self.root, env=env).returncode

    def output(self, command) -> tuple[int, str]:
        done = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=120)
        return done.returncode, done.stdout

    def spawn(self, command, log: Path, env):
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("ab") as stream:
            return subprocess.Popen(command, cwd=self.root, env=env, stdout=stream, stderr=stream, start_new_session=True)

    def fetch(self, url: str) -> dict:
        with urllib.request.urlopen(url, timeout=10) as response:
            return json.load(response)

    sleep = staticmethod(time.sleep)
    monotonic = staticmethod(time.monotonic)

    def timestamp(self) -> str:
        return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def echo(self, message: str) -> None:
        print(f"[f13 {dt.datetime.now():%H:%M:%S}] {message}", flush=True)


class Demo:
    def __init__(self, source: str, machine: Machine):
        if source not in ("local", "workspace"):
            raise ingest.ConfigurationError("LAG_SOURCE is local or workspace")
        self.source, self.machine = source, machine
        # As compose reads them: the stack's .env, with a non-empty environment variable winning.
        self.stack = ingest.load_env(machine.local / ".env")

    # --- Prometheus ---

    def query(self, expression: str) -> list[dict]:
        base = f"http://127.0.0.1:{self.stack.get('PROMETHEUS_PORT') or 9090}"
        try:
            answer = self.machine.fetch(f"{base}/api/v1/query?{urllib.parse.urlencode({'query': expression})}")
            return answer["data"]["result"]
        except (OSError, ValueError, KeyError):
            raise DemoError(f"Prometheus is not reachable at {base}; start the stack: "
                            "docker compose -f observability/local/compose.yml up -d") from None

    def value(self, metric: str) -> float | None:
        result = self.query(metric)
        return float(result[0]["value"][1]) if result else None

    def check_source(self) -> None:
        """The running exporter must read the side that is asked for; its metric carries the label."""
        result = self.query("retail_lag_collect_success")
        if not result:
            self.machine.sleep(7)  # one scrape interval and a little
            result = self.query("retail_lag_collect_success")
        if not result:
            raise DemoError("exporter has not produced a sample yet; check `docker logs retail-lag-exporter`")
        running = {sample["metric"].get("source") for sample in result}
        if running != {self.source}:
            raise DemoError(f"the running exporter reads the {'/'.join(sorted(map(str, running)))} source, not {self.source}; "
                            f"run: make f13-restart-exporter LAG_SOURCE={self.source}")

    # --- publishing ---

    def require_cloud_settings(self) -> None:
        missing = [name for name in CLOUD_KEYS if not self.stack.get(name)]
        if missing:
            raise DemoError(f"set {', '.join(missing)} in the shell or observability/local/.env")

    def backfill(self) -> None:
        """One paced day against the broker of the chosen side."""
        env = dict(os.environ)
        for name, default in BACKFILL_DEFAULTS.items():
            env[name] = env.get(name) or default
        if self.stack.get("ADAPTER_METRICS_PORT"):
            env["ADAPTER_METRICS_PORT"] = self.stack["ADAPTER_METRICS_PORT"]
        if self.source == "local":
            command = ["scripts/run_adapter_local.sh"]
        else:
            self.require_cloud_settings()
            env.update({name: self.stack[name] for name in CLOUD_KEYS})
            command = ["./gradlew", ":pos-adapter:bootRun"]
        if self.machine.run(command, env=env) != 0:
            raise DemoError("the backfill failed; see the adapter output above")

    # --- alert demo (FR-013): the consumer is stopped, never the producer ---

    def run_demo(self) -> None:
        if self.source == "local":
            self.check_source()
            self.run_local_demo()
        else:
            self.run_workspace_demo()

    def wait_until(self, condition, seconds: int, failure: str) -> None:
        start = self.machine.monotonic()
        while not condition():
            if self.machine.monotonic() - start >= seconds:
                raise DemoError(failure)
            self.machine.sleep(5)

    def is_read(self) -> bool:
        age = self.value(AGE)
        if age is None or age >= FRESH_AGE_S:
            return False
        waiting = self.value(WAITING)
        return waiting == 0 or (waiting is None and self.source == "workspace")

    def notified(self, status: str, since: str) -> bool:
        compose = str(self.machine.local / "compose.yml")
        _, log = self.machine.output(["docker", "compose", "-f", compose, "logs", "--no-log-prefix", "--since", since, "webhook"])
        for line in log.splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get("alertname") == ALERT and entry.get("status") == status:
                return True
        return False

    def firing(self) -> bool:
        return bool(self.query(f'ALERTS{{alertname="{ALERT}",alertstate="firing"}}'))

    def stop_and_wait(self, stopped_since: str) -> bool:
        """Publish events that nobody reads, wait six minutes, and say whether the alert fired and was delivered."""
        self.machine.echo("publishing one day that stays unread")
        self.backfill()
        if self.source == "local":
            self.wait_until(lambda: (self.value(WAITING) or 0) > 0, 60, "no unread events on the topic")
        self.machine.echo(f"waiting {STOPPED_WAIT_S // 60} minutes with the consumer stopped")
        start, fired = self.machine.monotonic(), False
        while self.machine.monotonic() - start < STOPPED_WAIT_S:
            if not fired and self.firing() and self.notified("firing", stopped_since):
                fired = True
                self.machine.echo(f"alert {ALERT} is firing and the receiver logged it (offset age {self.value(AGE)} s)")
            self.machine.sleep(10)
        if not fired:
            self.machine.echo(f"alert {ALERT} did NOT fire or reach the receiver; restarting the consumer anyway")
        return fired

    def wait_resolved(self, restarted_since: str, seconds: int, alive=lambda: True) -> None:
        def resolved() -> bool:
            if not alive():
                raise DemoError("the restarted consumer ended")
            return not self.firing() and self.notified("resolved", restarted_since)

        self.wait_until(resolved, seconds, "the alert did not resolve after the restart")
        self.machine.echo(f"alert resolved (offset age {self.value(AGE)} s)")

    def preflight_local(self) -> Path:
        """Refuse before anything is stopped; returns the stream directory that the consumer and the exporter share.

        Checks the **effective** settings the restarted Python consumer will see — shell env takes
        precedence over root .env (F12 `load_env` only reads truthy env vars), so a shell-provided
        `KAFKA_BOOTSTRAP_SERVERS` or `KAFKA_API_KEY` bypasses a clean root .env and reaches the
        consumer. We check both sources together: a key is "set" if it is truthy in either shell env
        or root .env.
        """
        root_env = ingest.load_env(self.machine.root / ".env")

        def effective(name: str) -> str:
            # Shell env wins when truthy (matches F12's load_env precedence rule), otherwise the file value.
            return (self.machine.env.get(name) or root_env.get(name) or "").strip()

        cloud = [name for name in ("KAFKA_API_KEY", "KAFKA_API_SECRET", "SCHEMA_REGISTRY_API_KEY",
                                   "SCHEMA_REGISTRY_API_SECRET") if effective(name)]
        servers = effective("KAFKA_BOOTSTRAP_SERVERS")
        local = all(s.strip().rsplit(":", 1)[0].lower() in ("localhost", "127.0.0.1", "[::1]") for s in servers.split(",") if s)
        if cloud or not local:
            raise DemoError("effective settings (shell env + root .env) hold Confluent Cloud values; "
                            "LAG_SOURCE=local is not safe here. Unset those shell env vars and clear the "
                            "cloud keys from root .env (keep them in observability/local/.env), or run "
                            "make f13-alert-demo LAG_SOURCE=workspace")
        consumer_dir = Path(root_env.get("STREAM_DIR") or ingest.DEFAULT_STREAM_DIR)
        consumer_dir = (self.machine.root / consumer_dir).resolve()
        exporter_dir = (self.machine.local / (self.stack.get("STREAM_DIR_HOST") or "../../tmp/stream")).resolve()
        if consumer_dir != exporter_dir:
            raise DemoError(f"the consumer writes to {consumer_dir} but the exporter reads {exporter_dir}: "
                            "make STREAM_DIR_HOST in observability/local/.env match STREAM_DIR")
        return consumer_dir

    def consumer_running(self) -> bool:
        return self.machine.run(["pgrep", "-f", CONSUMER]) == 0

    def consumer_env(self, stream_dir: Path) -> dict:
        env = {**os.environ, "STREAM_DIR": str(stream_dir)}
        root_env = ingest.load_env(self.machine.root / ".env")
        # The same busy-port overrides as the adapter wrapper, unless the address is set itself.
        for port, name, address in (("KAFKA_PORT", "KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:{}"),
                                    ("SCHEMA_REGISTRY_PORT", "SCHEMA_REGISTRY_URL", "http://127.0.0.1:{}")):
            if env.get(port) and not root_env.get(name):
                env[name] = address.format(env[port])
        return env

    def run_local_demo(self) -> None:
        stream_dir = self.preflight_local()
        if not self.consumer_running():
            raise DemoError("the local consumer is not running; start it with: make f12-local")
        self.machine.echo("publishing one day and waiting until the consumer has read it")
        self.backfill()
        self.wait_until(self.is_read, 300, "the consumer did not read the published events")

        restarted = False
        stopped_since = self.machine.timestamp()
        try:
            self.machine.echo("stopping the consumer (it is restarted in the background afterwards)")
            self.machine.run(["pkill", "-f", CONSUMER])
            self.wait_until(lambda: not self.consumer_running(), 120, "the consumer did not stop")
            fired = self.stop_and_wait(stopped_since)
            self.machine.echo("publishing fresh events, then restarting the consumer")
            self.backfill()
            restarted_since = self.machine.timestamp()
            log = self.machine.root / "tmp" / "f13-consumer.log"
            child = self.machine.spawn([sys.executable, CONSUMER], log, self.consumer_env(stream_dir))
            restarted = True
            self.machine.echo(f"consumer restarted, log in {log}")
            if fired:  # without a firing alert there is nothing to resolve
                self.wait_resolved(restarted_since, 300, alive=lambda: child.poll() is None)
        except BaseException:
            if not restarted:
                self.machine.echo("the consumer is stopped; restart it with: make f12-local")
            raise
        if not fired:
            raise DemoError("the alert did not fire while the consumer was stopped")
        self.machine.echo("done: the alert fired, reached the receiver and resolved; the consumer is running")

    def preflight_workspace(self) -> None:
        """Everything the demo needs, checked before anything is stopped: the last step is a publish that must arrive."""
        try:
            self.check_source()
            self.require_cloud_settings()
            if not os.environ.get("BUNDLE_VAR_stream_service_principal"):
                raise DemoError("BUNDLE_VAR_stream_service_principal is not set (make f12-stop-stream needs it)")
            if self.machine.output(["databricks", "current-user", "me"])[0] != 0:
                raise DemoError("the Databricks CLI is not logged in")
            if self.value("retail_lag_collect_success") != 1:
                raise DemoError("the exporter cannot measure the workspace lag; check `docker logs retail-lag-exporter`")
            self.machine.echo("publishing one day and waiting until the pipeline has read it")
            self.backfill()
            self.wait_until(self.is_read, 600,
                            "the pipeline did not read the published events: is retail_stream_pipeline running?")
        except DemoError as error:
            raise DemoError(f"workspace path not available in this environment: {error}") from None

    def run_workspace_demo(self) -> None:
        """Not run against a workspace yet (specs/013-observability-core/gates.md)."""
        self.preflight_workspace()
        restarted = False
        stopped_since = self.machine.timestamp()
        try:
            self.machine.echo("stopping the workspace stream")
            if self.machine.run(["make", "f12-stop-stream"]) != 0:
                raise DemoError("make f12-stop-stream failed")
            fired = self.stop_and_wait(stopped_since)
            self.machine.echo("publishing fresh events, then starting the stream")
            self.backfill()
            restarted_since = self.machine.timestamp()
            if self.machine.run(["make", "f12-start-stream"]) != 0:
                raise DemoError("make f12-start-stream failed")
            restarted = True
            if fired:
                self.wait_resolved(restarted_since, 900)
        except BaseException:
            if not restarted:
                self.machine.echo("the stream may be stopped; start it with: make f12-start-stream")
            raise
        if not fired:
            raise DemoError("the alert did not fire while the stream was stopped")
        self.machine.echo("done: the alert fired, reached the receiver and resolved; the stream is running")

    # --- exporter ---

    def set_source(self) -> None:
        """Rewrite only the LAG_SOURCE line of the stack's .env (compose reads it when the container is recreated)."""
        path = self.machine.local / ".env"
        if not path.is_file():
            raise DemoError("observability/local/.env does not exist; copy .env.example first")
        text = path.read_text()
        line = f"LAG_SOURCE={self.source}"
        text, found = re.subn(r"^LAG_SOURCE=.*$", line, text, flags=re.M)
        if not found:
            text = f"{text}{'' if not text or text.endswith(chr(10)) else chr(10)}{line}\n"
        path.write_text(text)


def _interrupt(signum, frame):
    raise KeyboardInterrupt


def main(argv: list[str] | None = None, machine: Machine | None = None) -> int:
    parser = argparse.ArgumentParser(description="F13 observability demo")
    parser.add_argument("command", choices=("check-source", "backfill", "set-source", "demo"))
    parser.add_argument("--source", default=os.environ.get("LAG_SOURCE") or "local", help="local or workspace")
    args = parser.parse_args(argv)
    machine = machine or Machine()
    signal.signal(signal.SIGTERM, _interrupt)
    try:
        demo = Demo(args.source, machine)
        if args.command == "set-source":
            demo.set_source()
        elif args.command == "demo":
            demo.run_demo()
        else:
            demo.check_source()
            if args.command == "backfill":
                demo.backfill()
    except ingest.ConfigurationError as error:
        machine.echo(str(error))
        return 2
    except DemoError as error:
        machine.echo(str(error))
        return 1
    except KeyboardInterrupt:
        machine.echo("interrupted")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
